"""Module 05 — Inventory Management, Batches, Ledger, FEFO & Valuation API (/api/v1/inventory)."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db_session
from app.core.exceptions import ConflictError, DomainValidationError, NotFoundError
from app.core.pagination import PaginatedResponse
from app.models.inventory import (
    Batch,
    BatchStatus,
    InventoryBalance,
    LocationType,
    StockTransaction,
    StockTransactionType,
)
from app.models.products import Product
from app.modules.audit.service import record_audit
from app.modules.auth.dependencies import (
    CurrentUserContext,
    assert_branch_access,
    assert_warehouse_access,
    require_permissions,
)
from app.modules.inventory.service import allocate_fefo, post_stock_movement

router = APIRouter(prefix="/inventory", tags=["Inventory & Batch Management"])


class BatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    supplier_id: UUID | None
    batch_number: str
    source_type: str
    manufactured_date: date
    expiry_date: date
    unit_cost: Decimal
    initial_quantity: Decimal
    status: str
    released_at: datetime | None
    created_at: datetime


class InventoryBalanceOut(BaseModel):
    id: UUID
    product_id: UUID
    product_sku: str
    product_name: str
    batch_id: UUID
    batch_number: str
    batch_status: str
    expiry_date: date
    location_type: str
    location_id: UUID
    quantity_on_hand: Decimal
    quantity_reserved: Decimal
    quantity_available: Decimal
    quantity_quarantined: Decimal
    quantity_damaged: Decimal
    quantity_recalled: Decimal
    unit_cost: Decimal
    stock_value: Decimal


class StockTransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    batch_id: UUID
    location_type: str
    location_id: UUID
    transaction_type: str
    quantity_delta: Decimal
    bucket: str
    unit_cost: Decimal
    reference_type: str | None
    reference_id: str | None
    reason: str | None
    created_at: datetime


class StockAdjustmentCreate(BaseModel):
    product_id: UUID
    batch_id: UUID
    location_type: LocationType
    location_id: UUID
    adjustment_type: StockTransactionType
    quantity_delta: Decimal
    bucket: str = Field(default="ON_HAND")
    reason: str = Field(min_length=5, max_length=500)


class FefoPreviewRequest(BaseModel):
    product_id: UUID
    location_type: LocationType
    location_id: UUID
    quantity_needed: Decimal = Field(gt=Decimal("0"))


class FefoSliceOut(BaseModel):
    batch_id: UUID
    batch_number: str
    expiry_date: date
    quantity: Decimal
    unit_cost: Decimal


class InventoryValuationOut(BaseModel):
    total_on_hand_value: Decimal
    total_quarantine_value: Decimal
    total_damaged_value: Decimal
    total_recalled_value: Decimal
    expiring_within_90_days_batches: int
    below_reorder_products: int


def _assert_location_scope(ctx: CurrentUserContext, location_type: str, location_id: UUID) -> None:
    if location_type == LocationType.WAREHOUSE.value:
        assert_warehouse_access(ctx, location_id)
    elif location_type == LocationType.BRANCH.value:
        assert_branch_access(ctx, location_id)


@router.get("/batches", response_model=PaginatedResponse[BatchOut])
async def list_batches(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("inventory:stock:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    product_id: Annotated[UUID | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    expiring_within_days: Annotated[int | None, Query(ge=1, le=730)] = None,
) -> PaginatedResponse[BatchOut]:
    filters = [Batch.company_id == ctx.company_id]
    if product_id:
        filters.append(Batch.product_id == product_id)
    if status_filter:
        filters.append(Batch.status == status_filter.upper())
    if expiring_within_days is not None:
        cutoff = date.today() + timedelta(days=expiring_within_days)
        filters.append(Batch.expiry_date <= cutoff)

    total = int((await session.execute(select(func.count(Batch.id)).where(*filters))).scalar_one())
    rows = (
        await session.execute(
            select(Batch)
            .where(*filters)
            .order_by(Batch.expiry_date.asc(), Batch.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return PaginatedResponse[BatchOut].build(
        items=[BatchOut.model_validate(r) for r in rows],
        total_items=total,
        page=page,
        page_size=page_size,
    )


@router.get("/balances", response_model=list[InventoryBalanceOut])
async def list_inventory_balances(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("inventory:stock:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    location_type: Annotated[LocationType | None, Query()] = None,
    location_id: Annotated[UUID | None, Query()] = None,
    product_id: Annotated[UUID | None, Query()] = None,
) -> list[InventoryBalanceOut]:
    filters = [InventoryBalance.company_id == ctx.company_id]
    if location_type is not None:
        filters.append(InventoryBalance.location_type == location_type.value)
    if location_id is not None:
        if location_type is not None:
            _assert_location_scope(ctx, location_type.value, location_id)
        filters.append(InventoryBalance.location_id == location_id)
    elif not ctx.has_company_scope:
        # Enforce multi-location scope isolation when listing all balances
        allowed_ids = ctx.allowed_branch_ids | ctx.allowed_warehouse_ids
        if not allowed_ids:
            return []
        filters.append(InventoryBalance.location_id.in_(allowed_ids))
    if product_id is not None:
        filters.append(InventoryBalance.product_id == product_id)

    rows = (
        await session.execute(
            select(InventoryBalance)
            .where(*filters)
            .options(selectinload(InventoryBalance.batch), selectinload(InventoryBalance.product))
        )
    ).scalars().all()

    return [
        InventoryBalanceOut(
            id=b.id,
            product_id=b.product_id,
            product_sku=b.product.sku,
            product_name=b.product.brand_name,
            batch_id=b.batch_id,
            batch_number=b.batch.batch_number,
            batch_status=b.batch.status,
            expiry_date=b.batch.expiry_date,
            location_type=b.location_type,
            location_id=b.location_id,
            quantity_on_hand=b.quantity_on_hand,
            quantity_reserved=b.quantity_reserved,
            quantity_available=b.quantity_available,
            quantity_quarantined=b.quantity_quarantined,
            quantity_damaged=b.quantity_damaged,
            quantity_recalled=b.quantity_recalled,
            unit_cost=b.batch.unit_cost,
            stock_value=(b.quantity_on_hand * b.batch.unit_cost).quantize(Decimal("0.0001")),
        )
        for b in rows
    ]


@router.get("/ledger", response_model=PaginatedResponse[StockTransactionOut])
async def list_stock_ledger(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("inventory:stock:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    batch_id: Annotated[UUID | None, Query()] = None,
    product_id: Annotated[UUID | None, Query()] = None,
    transaction_type: Annotated[str | None, Query()] = None,
) -> PaginatedResponse[StockTransactionOut]:
    filters = [StockTransaction.company_id == ctx.company_id]
    if batch_id:
        filters.append(StockTransaction.batch_id == batch_id)
    if product_id:
        filters.append(StockTransaction.product_id == product_id)
    if transaction_type:
        filters.append(StockTransaction.transaction_type == transaction_type.upper())

    total = int(
        (await session.execute(select(func.count(StockTransaction.id)).where(*filters))).scalar_one()
    )
    rows = (
        await session.execute(
            select(StockTransaction)
            .where(*filters)
            .order_by(StockTransaction.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    return PaginatedResponse[StockTransactionOut].build(
        items=[StockTransactionOut.model_validate(r) for r in rows],
        total_items=total,
        page=page,
        page_size=page_size,
    )


@router.post("/adjustments", response_model=StockTransactionOut, status_code=status.HTTP_201_CREATED)
async def record_stock_adjustment(
    payload: StockAdjustmentCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("inventory:stock:adjust"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> StockTransactionOut:
    _assert_location_scope(ctx, payload.location_type.value, payload.location_id)
    allowed_types = {
        StockTransactionType.ADJUSTMENT_IN,
        StockTransactionType.ADJUSTMENT_OUT,
        StockTransactionType.DAMAGE_WRITE_OFF,
        StockTransactionType.QUARANTINE_HOLD,
    }
    if payload.adjustment_type not in allowed_types:
        raise DomainValidationError("Unsupported manual adjustment transaction type.")

    batch = (
        await session.execute(
            select(Batch).where(
                Batch.id == payload.batch_id,
                Batch.company_id == ctx.company_id,
                Batch.product_id == payload.product_id,
            )
        )
    ).scalar_one_or_none()
    if batch is None:
        raise NotFoundError("Batch not found for product.")
    if payload.bucket == "ON_HAND" and payload.quantity_delta > 0 and batch.status != BatchStatus.RELEASED.value:
        raise ConflictError(
            "Cannot adjust unreleased batch into ON_HAND saleable stock. QA release is mandatory.",
            error_code="BATCH_NOT_RELEASED",
        )

    if payload.adjustment_type == StockTransactionType.DAMAGE_WRITE_OFF:
        qty = abs(payload.quantity_delta)
        await post_stock_movement(
            session,
            company_id=ctx.company_id,
            product_id=payload.product_id,
            batch_id=payload.batch_id,
            location_type=payload.location_type,
            location_id=payload.location_id,
            transaction_type=StockTransactionType.DAMAGE_WRITE_OFF,
            quantity_delta=-qty,
            bucket="ON_HAND",
            unit_cost=batch.unit_cost,
            actor_user_id=ctx.user.id,
            reason=payload.reason,
        )
        _, tx = await post_stock_movement(
            session,
            company_id=ctx.company_id,
            product_id=payload.product_id,
            batch_id=payload.batch_id,
            location_type=payload.location_type,
            location_id=payload.location_id,
            transaction_type=StockTransactionType.DAMAGE_WRITE_OFF,
            quantity_delta=qty,
            bucket="DAMAGED",
            unit_cost=batch.unit_cost,
            actor_user_id=ctx.user.id,
            reason=payload.reason,
        )
    else:
        _, tx = await post_stock_movement(
            session,
            company_id=ctx.company_id,
            product_id=payload.product_id,
            batch_id=payload.batch_id,
            location_type=payload.location_type,
            location_id=payload.location_id,
            transaction_type=payload.adjustment_type,
            quantity_delta=payload.quantity_delta,
            bucket=payload.bucket,
            unit_cost=batch.unit_cost,
            actor_user_id=ctx.user.id,
            reason=payload.reason,
        )

    await record_audit(
        session,
        action="STOCK_ADJUSTMENT",
        entity_type="inventory_balance",
        entity_id=payload.batch_id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={
            "adjustment_type": payload.adjustment_type.value,
            "quantity_delta": str(payload.quantity_delta),
            "reason": payload.reason,
        },
        request=request,
    )
    await session.commit()
    await session.refresh(tx)
    return StockTransactionOut.model_validate(tx)


@router.post("/fefo-preview", response_model=list[FefoSliceOut])
async def preview_fefo_allocation(
    payload: FefoPreviewRequest,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("inventory:stock:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[FefoSliceOut]:
    _assert_location_scope(ctx, payload.location_type.value, payload.location_id)
    slices = await allocate_fefo(
        session,
        company_id=ctx.company_id,
        product_id=payload.product_id,
        location_type=payload.location_type,
        location_id=payload.location_id,
        quantity_needed=payload.quantity_needed,
    )
    return [
        FefoSliceOut(
            batch_id=s.batch_id,
            batch_number=s.batch_number,
            expiry_date=s.expiry_date,
            quantity=s.quantity,
            unit_cost=s.unit_cost,
        )
        for s in slices
    ]


@router.get("/valuation", response_model=InventoryValuationOut)
async def get_inventory_valuation(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("inventory:stock:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> InventoryValuationOut:
    rows = (
        await session.execute(
            select(InventoryBalance)
            .where(InventoryBalance.company_id == ctx.company_id)
            .options(selectinload(InventoryBalance.batch))
        )
    ).scalars().all()

    on_hand_val = Decimal("0.0000")
    quarantine_val = Decimal("0.0000")
    damaged_val = Decimal("0.0000")
    recalled_val = Decimal("0.0000")
    product_on_hand: dict[UUID, Decimal] = {}

    for bal in rows:
        cost = bal.batch.unit_cost
        on_hand_val += bal.quantity_on_hand * cost
        quarantine_val += bal.quantity_quarantined * cost
        damaged_val += bal.quantity_damaged * cost
        recalled_val += bal.quantity_recalled * cost
        product_on_hand[bal.product_id] = product_on_hand.get(bal.product_id, Decimal("0")) + bal.quantity_on_hand

    cutoff = date.today() + timedelta(days=90)
    expiring_batches = int(
        (
            await session.execute(
                select(func.count(Batch.id)).where(
                    Batch.company_id == ctx.company_id,
                    Batch.status == BatchStatus.RELEASED.value,
                    Batch.expiry_date <= cutoff,
                )
            )
        ).scalar_one()
    )

    products = (
        await session.execute(
            select(Product).where(
                Product.company_id == ctx.company_id,
                Product.deleted_at.is_(None),
                Product.reorder_level > 0,
            )
        )
    ).scalars().all()
    below_reorder = sum(
        1 for p in products if product_on_hand.get(p.id, Decimal("0")) < p.reorder_level
    )

    return InventoryValuationOut(
        total_on_hand_value=on_hand_val.quantize(Decimal("0.0001")),
        total_quarantine_value=quarantine_val.quantize(Decimal("0.0001")),
        total_damaged_value=damaged_val.quantize(Decimal("0.0001")),
        total_recalled_value=recalled_val.quantize(Decimal("0.0001")),
        expiring_within_90_days_batches=expiring_batches,
        below_reorder_products=below_reorder,
    )
