"""Module 02 — Manufacturing & Production API (/api/v1/manufacturing) implementing Workflow A."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db_session
from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    NotFoundError,
    StateTransitionError,
)
from app.models.inventory import Batch, BatchStatus, LocationType, StockTransactionType
from app.models.manufacturing import (
    BatchOperation,
    BillOfMaterial,
    Formulation,
    ProductionBatch,
    ProductionOrder,
    ProductionOrderMaterial,
    ProductionOrderStatus,
)
from app.modules.audit.service import record_audit
from app.modules.auth.dependencies import (
    CurrentUserContext,
    assert_branch_access,
    require_permissions,
)
from app.modules.inventory.service import (
    consume_reservations,
    post_stock_movement,
    release_reservations,
    reserve_fefo_stock,
)

router = APIRouter(prefix="/manufacturing", tags=["Manufacturing & Production"])


class BomItemIn(BaseModel):
    material_product_id: UUID
    quantity_required: Decimal = Field(gt=Decimal("0"))
    scrap_factor_pct: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("50"))


class BomItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    material_product_id: UUID
    quantity_required: Decimal
    scrap_factor_pct: Decimal


class FormulationCreate(BaseModel):
    product_id: UUID
    code: str = Field(min_length=2, max_length=40)
    version: str = Field(default="1.0", max_length=16)
    name: str = Field(min_length=2, max_length=200)
    batch_size_qty: Decimal = Field(gt=Decimal("0"))
    overhead_cost_per_batch: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    shelf_life_days: int = Field(default=730, ge=30, le=3650)
    instructions: str | None = None
    bom_items: list[BomItemIn] = Field(min_length=1)


class FormulationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    code: str
    version: str
    name: str
    batch_size_qty: Decimal
    overhead_cost_per_batch: Decimal
    shelf_life_days: int
    is_active: bool
    bom_items: list[BomItemOut]


class ProductionOrderCreate(BaseModel):
    branch_id: UUID
    source_warehouse_id: UUID
    target_warehouse_id: UUID
    formulation_id: UUID
    order_number: str = Field(min_length=3, max_length=40)
    planned_quantity: Decimal = Field(gt=Decimal("0"))
    planned_start_date: date
    notes: str | None = None


class ProductionOrderMaterialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    material_product_id: UUID
    required_quantity: Decimal
    issued_quantity: Decimal
    total_issued_cost: Decimal


class ProductionBatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    batch_id: UUID
    produced_quantity: Decimal
    yield_percentage: Decimal
    manufacturing_cost_per_unit: Decimal
    recorded_at: datetime


class ProductionOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    branch_id: UUID
    source_warehouse_id: UUID
    target_warehouse_id: UUID
    formulation_id: UUID
    product_id: UUID
    order_number: str
    planned_quantity: Decimal
    actual_quantity: Decimal | None
    material_cost: Decimal
    overhead_cost: Decimal
    total_cost: Decimal
    status: str
    planned_start_date: date
    started_at: datetime | None
    completed_at: datetime | None
    materials: list[ProductionOrderMaterialOut]
    production_batches: list[ProductionBatchOut]


class BatchOperationCreate(BaseModel):
    step_number: int = Field(ge=1)
    operation_name: str = Field(min_length=2, max_length=120)
    notes: str | None = None


class CompleteProductionRequest(BaseModel):
    batch_number: str = Field(min_length=3, max_length=64)
    actual_quantity: Decimal = Field(gt=Decimal("0"))
    manufactured_date: date | None = None
    expiry_date: date | None = None


@router.get("/formulations", response_model=list[FormulationOut])
async def list_formulations(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("manufacturing:formulation:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[FormulationOut]:
    rows = (
        await session.execute(
            select(Formulation)
            .where(Formulation.company_id == ctx.company_id)
            .options(selectinload(Formulation.bom_items))
            .order_by(Formulation.code.asc())
        )
    ).scalars().all()
    return [FormulationOut.model_validate(r) for r in rows]


@router.post("/formulations", response_model=FormulationOut, status_code=status.HTTP_201_CREATED)
async def create_formulation(
    payload: FormulationCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("manufacturing:formulation:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> FormulationOut:
    code = payload.code.strip().upper()
    dup = (
        await session.execute(
            select(Formulation.id).where(
                Formulation.company_id == ctx.company_id,
                Formulation.code == code,
                Formulation.version == payload.version,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"Formulation '{code}' v{payload.version} already exists.")

    form = Formulation(
        company_id=ctx.company_id,
        product_id=payload.product_id,
        code=code,
        version=payload.version,
        name=payload.name.strip(),
        batch_size_qty=payload.batch_size_qty,
        overhead_cost_per_batch=payload.overhead_cost_per_batch,
        shelf_life_days=payload.shelf_life_days,
        instructions=payload.instructions,
    )
    session.add(form)
    await session.flush()

    for bom in payload.bom_items:
        session.add(
            BillOfMaterial(
                formulation_id=form.id,
                material_product_id=bom.material_product_id,
                quantity_required=bom.quantity_required,
                scrap_factor_pct=bom.scrap_factor_pct,
            )
        )

    await record_audit(
        session,
        action="CREATE",
        entity_type="formulation",
        entity_id=form.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"code": form.code, "version": form.version},
        request=request,
    )
    await session.commit()
    reloaded = (
        await session.execute(
            select(Formulation)
            .where(Formulation.id == form.id)
            .options(selectinload(Formulation.bom_items))
        )
    ).scalar_one()
    return FormulationOut.model_validate(reloaded)


@router.get("/orders", response_model=list[ProductionOrderOut])
async def list_production_orders(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("manufacturing:order:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[ProductionOrderOut]:
    filters = [ProductionOrder.company_id == ctx.company_id]
    if not ctx.has_company_scope and ctx.allowed_branch_ids:
        filters.append(ProductionOrder.branch_id.in_(ctx.allowed_branch_ids))
    rows = (
        await session.execute(
            select(ProductionOrder)
            .where(*filters)
            .options(
                selectinload(ProductionOrder.materials),
                selectinload(ProductionOrder.production_batches),
            )
            .order_by(ProductionOrder.created_at.desc())
        )
    ).scalars().all()
    return [ProductionOrderOut.model_validate(r) for r in rows]


@router.post("/orders", response_model=ProductionOrderOut, status_code=status.HTTP_201_CREATED)
async def create_production_order(
    payload: ProductionOrderCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("manufacturing:order:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProductionOrderOut:
    assert_branch_access(ctx, payload.branch_id)
    formulation = (
        await session.execute(
            select(Formulation)
            .where(
                Formulation.id == payload.formulation_id,
                Formulation.company_id == ctx.company_id,
            )
            .options(selectinload(Formulation.bom_items))
        )
    ).scalar_one_or_none()
    if formulation is None:
        raise NotFoundError("Formulation not found.")

    order_num = payload.order_number.strip().upper()
    dup = (
        await session.execute(
            select(ProductionOrder.id).where(
                ProductionOrder.company_id == ctx.company_id,
                ProductionOrder.order_number == order_num,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"Production order '{order_num}' already exists.")

    scale = payload.planned_quantity / formulation.batch_size_qty
    overhead = (formulation.overhead_cost_per_batch * scale).quantize(Decimal("0.0001"))

    order = ProductionOrder(
        company_id=ctx.company_id,
        branch_id=payload.branch_id,
        source_warehouse_id=payload.source_warehouse_id,
        target_warehouse_id=payload.target_warehouse_id,
        formulation_id=formulation.id,
        product_id=formulation.product_id,
        order_number=order_num,
        planned_quantity=payload.planned_quantity,
        overhead_cost=overhead,
        status=ProductionOrderStatus.PLANNED.value,
        planned_start_date=payload.planned_start_date,
        created_by_user_id=ctx.user.id,
        notes=payload.notes,
    )
    session.add(order)
    await session.flush()

    for bom in formulation.bom_items:
        scrap_mult = Decimal("1") + (bom.scrap_factor_pct / Decimal("100"))
        req_qty = (bom.quantity_required * scale * scrap_mult).quantize(Decimal("0.0001"))
        session.add(
            ProductionOrderMaterial(
                production_order_id=order.id,
                material_product_id=bom.material_product_id,
                required_quantity=req_qty,
            )
        )

    await record_audit(
        session,
        action="CREATE",
        entity_type="production_order",
        entity_id=order.id,
        company_id=ctx.company_id,
        branch_id=order.branch_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"order_number": order.order_number, "planned_quantity": str(order.planned_quantity)},
        request=request,
    )
    await session.commit()
    reloaded = (
        await session.execute(
            select(ProductionOrder)
            .where(ProductionOrder.id == order.id)
            .options(
                selectinload(ProductionOrder.materials),
                selectinload(ProductionOrder.production_batches),
            )
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return ProductionOrderOut.model_validate(reloaded)


@router.post("/orders/{order_id}/reserve-materials", response_model=ProductionOrderOut)
async def reserve_order_materials(
    order_id: UUID,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("manufacturing:order:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProductionOrderOut:
    order = (
        await session.execute(
            select(ProductionOrder)
            .where(ProductionOrder.id == order_id, ProductionOrder.company_id == ctx.company_id)
            .options(
                selectinload(ProductionOrder.materials),
                selectinload(ProductionOrder.production_batches),
            )
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Production order not found.")
    assert_branch_access(ctx, order.branch_id)
    if order.status != ProductionOrderStatus.PLANNED.value:
        raise StateTransitionError(f"Cannot reserve materials in state '{order.status}'.")

    for mat in order.materials:
        await reserve_fefo_stock(
            session,
            company_id=ctx.company_id,
            product_id=mat.material_product_id,
            location_type=LocationType.WAREHOUSE,
            location_id=order.source_warehouse_id,
            quantity=mat.required_quantity,
            reference_type="production_order",
            reference_id=order.id,
            actor_user_id=ctx.user.id,
        )

    order.status = ProductionOrderStatus.MATERIALS_RESERVED.value
    await record_audit(
        session,
        action="RESERVE_MATERIALS",
        entity_type="production_order",
        entity_id=order.id,
        company_id=ctx.company_id,
        branch_id=order.branch_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"status": order.status},
        request=request,
    )
    await session.commit()
    await session.refresh(order)
    return ProductionOrderOut.model_validate(order)


@router.post("/orders/{order_id}/start", response_model=ProductionOrderOut)
async def start_production_order(
    order_id: UUID,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("manufacturing:order:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProductionOrderOut:
    order = (
        await session.execute(
            select(ProductionOrder)
            .where(ProductionOrder.id == order_id, ProductionOrder.company_id == ctx.company_id)
            .options(
                selectinload(ProductionOrder.materials),
                selectinload(ProductionOrder.production_batches),
            )
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Production order not found.")
    assert_branch_access(ctx, order.branch_id)
    if order.status != ProductionOrderStatus.MATERIALS_RESERVED.value:
        raise StateTransitionError(
            f"Materials must be reserved before starting production (current: '{order.status}')."
        )

    txs = await consume_reservations(
        session,
        company_id=ctx.company_id,
        reference_type="production_order",
        reference_id=order.id,
        transaction_type=StockTransactionType.PRODUCTION_ISSUE,
        actor_user_id=ctx.user.id,
        reason=f"Issued to production order {order.order_number}",
    )

    cost_by_product: dict[UUID, tuple[Decimal, Decimal]] = {}
    total_mat_cost = Decimal("0.0000")
    for tx in txs:
        qty = abs(tx.quantity_delta)
        cost = (qty * tx.unit_cost).quantize(Decimal("0.0001"))
        prev_q, prev_c = cost_by_product.get(tx.product_id, (Decimal("0"), Decimal("0")))
        cost_by_product[tx.product_id] = (prev_q + qty, prev_c + cost)
        total_mat_cost += cost

    for mat in order.materials:
        iq, ic = cost_by_product.get(mat.material_product_id, (Decimal("0"), Decimal("0")))
        mat.issued_quantity = iq
        mat.total_issued_cost = ic

    order.material_cost = total_mat_cost
    order.total_cost = (total_mat_cost + order.overhead_cost).quantize(Decimal("0.0001"))
    order.status = ProductionOrderStatus.IN_PROGRESS.value
    order.started_at = datetime.now(UTC)

    await record_audit(
        session,
        action="START_PRODUCTION",
        entity_type="production_order",
        entity_id=order.id,
        company_id=ctx.company_id,
        branch_id=order.branch_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"status": order.status, "material_cost": str(order.material_cost)},
        request=request,
    )
    await session.commit()
    await session.refresh(order)
    return ProductionOrderOut.model_validate(order)


@router.post("/orders/{order_id}/operations", status_code=status.HTTP_201_CREATED)
async def record_batch_operation(
    order_id: UUID,
    payload: BatchOperationCreate,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("manufacturing:order:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict:
    order = (
        await session.execute(
            select(ProductionOrder).where(
                ProductionOrder.id == order_id, ProductionOrder.company_id == ctx.company_id
            )
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Production order not found.")
    assert_branch_access(ctx, order.branch_id)
    now = datetime.now(UTC)
    op_rec = BatchOperation(
        production_order_id=order.id,
        step_number=payload.step_number,
        operation_name=payload.operation_name,
        status="COMPLETED",
        operator_user_id=ctx.user.id,
        started_at=now,
        completed_at=now,
        notes=payload.notes,
    )
    session.add(op_rec)
    await session.commit()
    return {"id": str(op_rec.id), "step_number": op_rec.step_number, "operation_name": op_rec.operation_name}


@router.post("/orders/{order_id}/complete", response_model=ProductionOrderOut)
async def complete_production_order(
    order_id: UUID,
    payload: CompleteProductionRequest,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("manufacturing:order:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProductionOrderOut:
    order = (
        await session.execute(
            select(ProductionOrder)
            .where(ProductionOrder.id == order_id, ProductionOrder.company_id == ctx.company_id)
            .options(
                selectinload(ProductionOrder.materials),
                selectinload(ProductionOrder.production_batches),
            )
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Production order not found.")
    assert_branch_access(ctx, order.branch_id)
    if order.status != ProductionOrderStatus.IN_PROGRESS.value:
        raise StateTransitionError(f"Only IN_PROGRESS orders can be completed (current: '{order.status}').")

    formulation = (
        await session.execute(select(Formulation).where(Formulation.id == order.formulation_id))
    ).scalar_one()

    mfg_date = payload.manufactured_date or date.today()
    exp_date = payload.expiry_date or (mfg_date + timedelta(days=formulation.shelf_life_days))
    if exp_date <= mfg_date:
        raise DomainValidationError("expiry_date must be after manufactured_date.")

    unit_cost = (order.total_cost / payload.actual_quantity).quantize(Decimal("0.0001"))
    yield_pct = ((payload.actual_quantity / order.planned_quantity) * Decimal("100")).quantize(
        Decimal("0.01")
    )

    # Create newly manufactured Batch in PENDING_QC status — NEVER auto-saleable!
    batch = Batch(
        company_id=ctx.company_id,
        product_id=order.product_id,
        batch_number=payload.batch_number.strip().upper(),
        source_type="MANUFACTURING",
        manufactured_date=mfg_date,
        expiry_date=exp_date,
        unit_cost=unit_cost,
        initial_quantity=payload.actual_quantity,
        status=BatchStatus.PENDING_QC.value,
    )
    session.add(batch)
    await session.flush()

    pb = ProductionBatch(
        company_id=ctx.company_id,
        production_order_id=order.id,
        batch_id=batch.id,
        produced_quantity=payload.actual_quantity,
        yield_percentage=yield_pct,
        manufacturing_cost_per_unit=unit_cost,
    )
    session.add(pb)

    # Manufactured output enters QUARANTINE bucket pending authorized QA release
    await post_stock_movement(
        session,
        company_id=ctx.company_id,
        product_id=order.product_id,
        batch_id=batch.id,
        location_type=LocationType.WAREHOUSE,
        location_id=order.target_warehouse_id,
        transaction_type=StockTransactionType.PRODUCTION_OUTPUT,
        quantity_delta=payload.actual_quantity,
        bucket="QUARANTINE",
        unit_cost=unit_cost,
        reference_type="production_order",
        reference_id=order.id,
        actor_user_id=ctx.user.id,
        reason=f"Manufactured batch {batch.batch_number} placed in QA quarantine",
    )

    order.actual_quantity = payload.actual_quantity
    order.status = ProductionOrderStatus.COMPLETED.value
    order.completed_at = datetime.now(UTC)

    await record_audit(
        session,
        action="COMPLETE_PRODUCTION",
        entity_type="production_order",
        entity_id=order.id,
        company_id=ctx.company_id,
        branch_id=order.branch_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={
            "batch_number": batch.batch_number,
            "actual_quantity": str(payload.actual_quantity),
            "unit_cost": str(unit_cost),
            "batch_status": batch.status,
        },
        request=request,
    )
    await session.commit()

    reloaded = (
        await session.execute(
            select(ProductionOrder)
            .where(ProductionOrder.id == order.id)
            .options(
                selectinload(ProductionOrder.materials),
                selectinload(ProductionOrder.production_batches),
            )
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return ProductionOrderOut.model_validate(reloaded)


@router.post("/orders/{order_id}/cancel", response_model=ProductionOrderOut)
async def cancel_production_order(
    order_id: UUID,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("manufacturing:order:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProductionOrderOut:
    order = (
        await session.execute(
            select(ProductionOrder)
            .where(ProductionOrder.id == order_id, ProductionOrder.company_id == ctx.company_id)
            .options(
                selectinload(ProductionOrder.materials),
                selectinload(ProductionOrder.production_batches),
            )
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Production order not found.")
    assert_branch_access(ctx, order.branch_id)
    if order.status not in {
        ProductionOrderStatus.PLANNED.value,
        ProductionOrderStatus.MATERIALS_RESERVED.value,
    }:
        raise StateTransitionError(f"Cannot cancel order in state '{order.status}'.")

    if order.status == ProductionOrderStatus.MATERIALS_RESERVED.value:
        await release_reservations(
            session,
            company_id=ctx.company_id,
            reference_type="production_order",
            reference_id=order.id,
        )
    order.status = ProductionOrderStatus.CANCELLED.value
    await record_audit(
        session,
        action="CANCEL",
        entity_type="production_order",
        entity_id=order.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        request=request,
    )
    await session.commit()
    await session.refresh(order)
    return ProductionOrderOut.model_validate(order)
