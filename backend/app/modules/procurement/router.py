"""Module 06 — Procurement Workflow API (Requisitions, Approvals, Purchase Orders & GRNs)."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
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
from app.models.organization import Warehouse
from app.models.procurement import (
    GoodsReceipt,
    GoodsReceiptItem,
    GoodsReceiptStatus,
    PurchaseOrder,
    PurchaseOrderItem,
    PurchaseOrderStatus,
    PurchaseRequisition,
    RequisitionStatus,
)
from app.models.suppliers import Supplier, SupplierVerificationStatus
from app.modules.audit.service import record_audit
from app.modules.auth.dependencies import (
    CurrentUserContext,
    assert_warehouse_access,
    require_permissions,
)
from app.modules.inventory.service import post_stock_movement

router = APIRouter(prefix="/procurement", tags=["Procurement & Goods Receiving"])


# --- Schemas ---
class RequisitionCreate(BaseModel):
    warehouse_id: UUID
    product_id: UUID
    requisition_number: str = Field(min_length=3, max_length=40)
    quantity_requested: Decimal = Field(gt=Decimal("0"))
    needed_by_date: date | None = None
    justification: str | None = None


class RequisitionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    warehouse_id: UUID
    product_id: UUID
    requisition_number: str
    quantity_requested: Decimal
    needed_by_date: date | None
    justification: str | None
    status: str
    approved_at: datetime | None
    created_at: datetime


class POItemIn(BaseModel):
    product_id: UUID
    quantity_ordered: Decimal = Field(gt=Decimal("0"))
    unit_price: Decimal = Field(ge=Decimal("0"))


class POItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    quantity_ordered: Decimal
    quantity_received: Decimal
    unit_price: Decimal
    line_total: Decimal


class PurchaseOrderCreate(BaseModel):
    supplier_id: UUID
    destination_warehouse_id: UUID
    requisition_id: UUID | None = None
    po_number: str = Field(min_length=3, max_length=40)
    order_date: date
    expected_delivery_date: date | None = None
    currency_code: str = Field(default="USD", min_length=3, max_length=3)
    notes: str | None = None
    items: list[POItemIn] = Field(min_length=1)


class PurchaseOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    supplier_id: UUID
    destination_warehouse_id: UUID
    requisition_id: UUID | None
    po_number: str
    order_date: date
    expected_delivery_date: date | None
    currency_code: str
    total_amount: Decimal
    status: str
    approved_at: datetime | None
    items: list[POItemOut]
    created_at: datetime


class GRNItemIn(BaseModel):
    purchase_order_item_id: UUID
    batch_number: str = Field(min_length=2, max_length=64)
    manufactured_date: date
    expiry_date: date
    quantity_received: Decimal = Field(gt=Decimal("0"))


class GoodsReceiptCreate(BaseModel):
    purchase_order_id: UUID
    grn_number: str = Field(min_length=3, max_length=40)
    received_date: date
    supplier_delivery_note: str | None = Field(default=None, max_length=120)
    notes: str | None = None
    items: list[GRNItemIn] = Field(min_length=1)


class GoodsReceiptItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    purchase_order_item_id: UUID
    product_id: UUID
    batch_id: UUID
    quantity_received: Decimal
    unit_cost: Decimal


class GoodsReceiptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    purchase_order_id: UUID
    warehouse_id: UUID
    grn_number: str
    received_date: date
    supplier_delivery_note: str | None
    status: str
    items: list[GoodsReceiptItemOut]
    created_at: datetime


# =============================================================================
# PURCHASE REQUISITIONS
# =============================================================================
@router.get("/requisitions", response_model=list[RequisitionOut])
async def list_requisitions(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("procurement:order:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[RequisitionOut]:
    rows = (
        await session.execute(
            select(PurchaseRequisition)
            .where(PurchaseRequisition.company_id == ctx.company_id)
            .order_by(PurchaseRequisition.created_at.desc())
        )
    ).scalars().all()
    return [RequisitionOut.model_validate(r) for r in rows]


@router.post("/requisitions", response_model=RequisitionOut, status_code=status.HTTP_201_CREATED)
async def create_requisition(
    payload: RequisitionCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("procurement:order:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> RequisitionOut:
    assert_warehouse_access(ctx, payload.warehouse_id)
    pr_num = payload.requisition_number.strip().upper()
    dup = (
        await session.execute(
            select(PurchaseRequisition.id).where(
                PurchaseRequisition.company_id == ctx.company_id,
                PurchaseRequisition.requisition_number == pr_num,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"Requisition '{pr_num}' already exists.")

    pr = PurchaseRequisition(
        company_id=ctx.company_id,
        warehouse_id=payload.warehouse_id,
        product_id=payload.product_id,
        requisition_number=pr_num,
        quantity_requested=payload.quantity_requested,
        needed_by_date=payload.needed_by_date,
        justification=payload.justification,
        status=RequisitionStatus.SUBMITTED.value,
        requested_by_user_id=ctx.user.id,
    )
    session.add(pr)
    await session.flush()

    await record_audit(
        session,
        action="CREATE",
        entity_type="purchase_requisition",
        entity_id=pr.id,
        company_id=ctx.company_id,
        warehouse_id=pr.warehouse_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"requisition_number": pr.requisition_number, "status": pr.status},
        request=request,
    )
    await session.commit()
    await session.refresh(pr)
    return RequisitionOut.model_validate(pr)


@router.post("/requisitions/{requisition_id}/approve", response_model=RequisitionOut)
async def approve_requisition(
    requisition_id: UUID,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("procurement:order:approve"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> RequisitionOut:
    pr = (
        await session.execute(
            select(PurchaseRequisition).where(
                PurchaseRequisition.id == requisition_id,
                PurchaseRequisition.company_id == ctx.company_id,
            )
        )
    ).scalar_one_or_none()
    if pr is None:
        raise NotFoundError("Purchase requisition not found.")
    if pr.status != RequisitionStatus.SUBMITTED.value:
        raise StateTransitionError(f"Cannot approve requisition in state '{pr.status}'.")

    pr.status = RequisitionStatus.APPROVED.value
    pr.approved_by_user_id = ctx.user.id
    pr.approved_at = datetime.now(UTC)

    await record_audit(
        session,
        action="APPROVE",
        entity_type="purchase_requisition",
        entity_id=pr.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data={"status": RequisitionStatus.SUBMITTED.value},
        after_data={"status": pr.status},
        request=request,
    )
    await session.commit()
    await session.refresh(pr)
    return RequisitionOut.model_validate(pr)


# =============================================================================
# PURCHASE ORDERS (Strict Approval Workflow + Verified Supplier Gate)
# =============================================================================
@router.get("/purchase-orders", response_model=list[PurchaseOrderOut])
async def list_purchase_orders(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("procurement:order:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> list[PurchaseOrderOut]:
    filters = [PurchaseOrder.company_id == ctx.company_id]
    if status_filter:
        filters.append(PurchaseOrder.status == status_filter.upper())
    rows = (
        await session.execute(
            select(PurchaseOrder)
            .where(*filters)
            .options(selectinload(PurchaseOrder.items))
            .order_by(PurchaseOrder.created_at.desc())
        )
    ).scalars().all()
    return [PurchaseOrderOut.model_validate(r) for r in rows]


@router.post("/purchase-orders", response_model=PurchaseOrderOut, status_code=status.HTTP_201_CREATED)
async def create_purchase_order(
    payload: PurchaseOrderCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("procurement:order:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PurchaseOrderOut:
    # Enforce verified supplier gate
    supplier = (
        await session.execute(
            select(Supplier).where(
                Supplier.id == payload.supplier_id,
                Supplier.company_id == ctx.company_id,
                Supplier.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if supplier is None:
        raise NotFoundError("Supplier not found.")
    if supplier.verification_status != SupplierVerificationStatus.VERIFIED.value:
        raise ConflictError(
            f"Supplier '{supplier.code}' is '{supplier.verification_status}'. Only VERIFIED suppliers can receive purchase orders.",
            error_code="SUPPLIER_NOT_VERIFIED",
        )

    wh = (
        await session.execute(
            select(Warehouse.id).where(
                Warehouse.id == payload.destination_warehouse_id,
                Warehouse.company_id == ctx.company_id,
                Warehouse.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if wh is None:
        raise DomainValidationError("Destination warehouse not found.")

    po_num = payload.po_number.strip().upper()
    dup = (
        await session.execute(
            select(PurchaseOrder.id).where(
                PurchaseOrder.company_id == ctx.company_id, PurchaseOrder.po_number == po_num
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"Purchase order '{po_num}' already exists.")

    total = Decimal("0.0000")
    po = PurchaseOrder(
        company_id=ctx.company_id,
        supplier_id=supplier.id,
        destination_warehouse_id=payload.destination_warehouse_id,
        requisition_id=payload.requisition_id,
        po_number=po_num,
        order_date=payload.order_date,
        expected_delivery_date=payload.expected_delivery_date,
        currency_code=payload.currency_code.upper(),
        status=PurchaseOrderStatus.PENDING_APPROVAL.value,
        notes=payload.notes,
        created_by_user_id=ctx.user.id,
    )
    session.add(po)
    await session.flush()

    for item in payload.items:
        line_total = (item.quantity_ordered * item.unit_price).quantize(Decimal("0.0001"))
        total += line_total
        session.add(
            PurchaseOrderItem(
                purchase_order_id=po.id,
                product_id=item.product_id,
                quantity_ordered=item.quantity_ordered,
                unit_price=item.unit_price,
                line_total=line_total,
            )
        )
    po.total_amount = total

    if payload.requisition_id is not None:
        pr = (
            await session.execute(
                select(PurchaseRequisition).where(
                    PurchaseRequisition.id == payload.requisition_id,
                    PurchaseRequisition.company_id == ctx.company_id,
                )
            )
        ).scalar_one_or_none()
        if pr is not None:
            if pr.status != RequisitionStatus.APPROVED.value:
                raise StateTransitionError("Requisition must be APPROVED before converting to PO.")
            pr.status = RequisitionStatus.CONVERTED_TO_PO.value

    await record_audit(
        session,
        action="CREATE",
        entity_type="purchase_order",
        entity_id=po.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"po_number": po.po_number, "total_amount": str(po.total_amount), "status": po.status},
        request=request,
    )
    await session.commit()

    reloaded = (
        await session.execute(
            select(PurchaseOrder)
            .where(PurchaseOrder.id == po.id)
            .options(selectinload(PurchaseOrder.items))
        )
    ).scalar_one()
    return PurchaseOrderOut.model_validate(reloaded)


@router.post("/purchase-orders/{po_id}/approve", response_model=PurchaseOrderOut)
async def approve_purchase_order(
    po_id: UUID,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("procurement:order:approve"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PurchaseOrderOut:
    po = (
        await session.execute(
            select(PurchaseOrder)
            .where(PurchaseOrder.id == po_id, PurchaseOrder.company_id == ctx.company_id)
            .options(selectinload(PurchaseOrder.items))
        )
    ).scalar_one_or_none()
    if po is None:
        raise NotFoundError("Purchase order not found.")
    if po.status not in {PurchaseOrderStatus.DRAFT.value, PurchaseOrderStatus.PENDING_APPROVAL.value}:
        raise StateTransitionError(f"Cannot approve purchase order in state '{po.status}'.")

    prev = po.status
    po.status = PurchaseOrderStatus.APPROVED.value
    po.approved_by_user_id = ctx.user.id
    po.approved_at = datetime.now(UTC)

    await record_audit(
        session,
        action="APPROVE",
        entity_type="purchase_order",
        entity_id=po.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data={"status": prev},
        after_data={"status": po.status},
        request=request,
    )
    await session.commit()
    await session.refresh(po)
    return PurchaseOrderOut.model_validate(po)


# =============================================================================
# GOODS RECEIPTS (GRN) -> AUTO-REGISTER BATCHES IN PENDING_QC + QUARANTINE LEDGER
# =============================================================================
@router.post("/goods-receipts", response_model=GoodsReceiptOut, status_code=status.HTTP_201_CREATED)
async def create_goods_receipt(
    payload: GoodsReceiptCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("procurement:order:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> GoodsReceiptOut:
    po = (
        await session.execute(
            select(PurchaseOrder)
            .where(PurchaseOrder.id == payload.purchase_order_id, PurchaseOrder.company_id == ctx.company_id)
            .options(selectinload(PurchaseOrder.items))
        )
    ).scalar_one_or_none()
    if po is None:
        raise NotFoundError("Purchase order not found.")

    assert_warehouse_access(ctx, po.destination_warehouse_id)
    if po.status not in {
        PurchaseOrderStatus.APPROVED.value,
        PurchaseOrderStatus.SENT.value,
        PurchaseOrderStatus.PARTIALLY_RECEIVED.value,
    }:
        raise StateTransitionError(
            f"Purchase order must be APPROVED before receiving goods (current: '{po.status}')."
        )

    grn_num = payload.grn_number.strip().upper()
    dup = (
        await session.execute(
            select(GoodsReceipt.id).where(
                GoodsReceipt.company_id == ctx.company_id, GoodsReceipt.grn_number == grn_num
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"GRN '{grn_num}' already exists.")

    po_items_by_id = {item.id: item for item in po.items}
    grn = GoodsReceipt(
        company_id=ctx.company_id,
        purchase_order_id=po.id,
        warehouse_id=po.destination_warehouse_id,
        grn_number=grn_num,
        received_date=payload.received_date,
        supplier_delivery_note=payload.supplier_delivery_note,
        status=GoodsReceiptStatus.RECEIVED_PENDING_QC.value,
        received_by_user_id=ctx.user.id,
        notes=payload.notes,
    )
    session.add(grn)
    await session.flush()

    for line in payload.items:
        po_item = po_items_by_id.get(line.purchase_order_item_id)
        if po_item is None:
            raise DomainValidationError("PO item does not belong to this purchase order.")
        if line.expiry_date <= line.manufactured_date:
            raise DomainValidationError("Batch expiry_date must be after manufactured_date.")
        if line.expiry_date <= date.today():
            raise DomainValidationError("Cannot receive an already-expired pharmaceutical batch.")
        if po_item.quantity_received + line.quantity_received > po_item.quantity_ordered:
            raise ConflictError("Received quantity exceeds ordered quantity on PO line.")

        batch_num = line.batch_number.strip().upper()
        batch = (
            await session.execute(
                select(Batch).where(
                    Batch.company_id == ctx.company_id,
                    Batch.product_id == po_item.product_id,
                    Batch.batch_number == batch_num,
                )
            )
        ).scalar_one_or_none()
        if batch is None:
            batch = Batch(
                company_id=ctx.company_id,
                product_id=po_item.product_id,
                supplier_id=po.supplier_id,
                batch_number=batch_num,
                source_type="PROCUREMENT",
                manufactured_date=line.manufactured_date,
                expiry_date=line.expiry_date,
                unit_cost=po_item.unit_price,
                initial_quantity=line.quantity_received,
                status=BatchStatus.PENDING_QC.value,  # NEVER auto-saleable!
            )
            session.add(batch)
            await session.flush()

        session.add(
            GoodsReceiptItem(
                goods_receipt_id=grn.id,
                purchase_order_item_id=po_item.id,
                product_id=po_item.product_id,
                batch_id=batch.id,
                quantity_received=line.quantity_received,
                unit_cost=po_item.unit_price,
            )
        )
        po_item.quantity_received += line.quantity_received

        # Incoming goods ALWAYS enter QUARANTINE bucket pending QA release
        await post_stock_movement(
            session,
            company_id=ctx.company_id,
            product_id=po_item.product_id,
            batch_id=batch.id,
            location_type=LocationType.WAREHOUSE,
            location_id=po.destination_warehouse_id,
            transaction_type=StockTransactionType.GOODS_RECEIPT,
            quantity_delta=line.quantity_received,
            bucket="QUARANTINE",
            unit_cost=po_item.unit_price,
            reference_type="goods_receipt",
            reference_id=grn.id,
            actor_user_id=ctx.user.id,
            reason=f"GRN {grn.grn_number} incoming quarantine receipt",
        )

    all_received = all(i.quantity_received >= i.quantity_ordered for i in po.items)
    po.status = (
        PurchaseOrderStatus.RECEIVED.value
        if all_received
        else PurchaseOrderStatus.PARTIALLY_RECEIVED.value
    )

    await record_audit(
        session,
        action="GOODS_RECEIPT",
        entity_type="goods_receipt",
        entity_id=grn.id,
        company_id=ctx.company_id,
        warehouse_id=po.destination_warehouse_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"grn_number": grn.grn_number, "po_status": po.status},
        request=request,
    )
    await session.commit()

    reloaded = (
        await session.execute(
            select(GoodsReceipt)
            .where(GoodsReceipt.id == grn.id)
            .options(selectinload(GoodsReceipt.items))
        )
    ).scalar_one()
    return GoodsReceiptOut.model_validate(reloaded)


@router.get("/goods-receipts", response_model=list[GoodsReceiptOut])
async def list_goods_receipts(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("procurement:order:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[GoodsReceiptOut]:
    rows = (
        await session.execute(
            select(GoodsReceipt)
            .where(GoodsReceipt.company_id == ctx.company_id)
            .options(selectinload(GoodsReceipt.items))
            .order_by(GoodsReceipt.created_at.desc())
        )
    ).scalars().all()
    return [GoodsReceiptOut.model_validate(r) for r in rows]
