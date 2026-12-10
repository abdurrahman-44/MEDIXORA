"""Module 07 & 08 — Inter-Warehouse Transfers (Workflow C) & Distribution Logistics APIs."""

from datetime import UTC, datetime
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
from app.models.inventory import Batch, LocationType, StockTransactionType
from app.models.logistics import (
    Delivery,
    DistributionItem,
    DistributionOrder,
    DistributionStatus,
    Shipment,
    TransferStatus,
    WarehouseLocation,
    WarehouseTransfer,
    WarehouseTransferItem,
)
from app.modules.audit.service import record_audit
from app.modules.auth.dependencies import (
    CurrentUserContext,
    assert_branch_access,
    assert_warehouse_access,
    require_permissions,
)
from app.modules.inventory.service import allocate_fefo, post_stock_movement

transfers_router = APIRouter(prefix="/transfers", tags=["Warehouses & Transfers"])
distribution_router = APIRouter(prefix="/distribution", tags=["Distribution & Logistics"])


class LocationCreate(BaseModel):
    warehouse_id: UUID
    code: str = Field(min_length=2, max_length=32)
    zone: str = Field(min_length=2, max_length=64)
    aisle: str | None = None
    bin_type: str = Field(default="STANDARD")


class TransferItemIn(BaseModel):
    product_id: UUID
    quantity_requested: Decimal = Field(gt=Decimal("0"))


class TransferCreate(BaseModel):
    source_warehouse_id: UUID
    destination_warehouse_id: UUID
    transfer_number: str = Field(min_length=3, max_length=40)
    notes: str | None = None
    items: list[TransferItemIn] = Field(min_length=1)


class TransferItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    batch_id: UUID | None
    quantity_requested: Decimal
    quantity_dispatched: Decimal
    quantity_received: Decimal


class TransferOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source_warehouse_id: UUID
    destination_warehouse_id: UUID
    transfer_number: str
    status: str
    dispatched_at: datetime | None
    received_at: datetime | None
    items: list[TransferItemOut]


class DistributionCreate(BaseModel):
    source_warehouse_id: UUID
    destination_branch_id: UUID
    order_number: str = Field(min_length=3, max_length=40)
    notes: str | None = None
    items: list[TransferItemIn] = Field(min_length=1)


class ShipmentDispatchIn(BaseModel):
    tracking_number: str = Field(min_length=4, max_length=64)
    carrier_name: str = Field(min_length=2, max_length=120)
    driver_name: str | None = None
    vehicle_number: str | None = None
    cold_chain_verified: bool = False


class DeliveryConfirmIn(BaseModel):
    received_by_name: str = Field(min_length=2, max_length=150)
    pod_document_key: str | None = None
    condition_notes: str | None = None


class DistributionItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    batch_id: UUID | None
    quantity_requested: Decimal
    quantity_dispatched: Decimal
    quantity_delivered: Decimal


class ShipmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tracking_number: str
    carrier_name: str
    driver_name: str | None
    cold_chain_verified: bool
    status: str
    dispatched_at: datetime | None


class DistributionOrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source_warehouse_id: UUID
    destination_branch_id: UUID
    order_number: str
    status: str
    items: list[DistributionItemOut]
    shipments: list[ShipmentOut]


# =============================================================================
# WAREHOUSE LOCATIONS & INTER-WAREHOUSE TRANSFERS (WORKFLOW C)
# =============================================================================
@transfers_router.post("/locations", status_code=status.HTTP_201_CREATED)
async def create_warehouse_location(
    payload: LocationCreate,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("warehouse:transfer:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict:
    assert_warehouse_access(ctx, payload.warehouse_id)
    loc = WarehouseLocation(
        company_id=ctx.company_id,
        warehouse_id=payload.warehouse_id,
        code=payload.code.strip().upper(),
        zone=payload.zone.strip(),
        aisle=payload.aisle,
        bin_type=payload.bin_type.upper(),
    )
    session.add(loc)
    await session.commit()
    return {"id": str(loc.id), "code": loc.code, "zone": loc.zone}


@transfers_router.get("", response_model=list[TransferOut])
async def list_transfers(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("warehouse:transfer:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[TransferOut]:
    rows = (
        await session.execute(
            select(WarehouseTransfer)
            .where(WarehouseTransfer.company_id == ctx.company_id)
            .options(selectinload(WarehouseTransfer.items))
            .order_by(WarehouseTransfer.created_at.desc())
        )
    ).scalars().all()
    return [TransferOut.model_validate(r) for r in rows]


@transfers_router.post("", response_model=TransferOut, status_code=status.HTTP_201_CREATED)
async def create_transfer(
    payload: TransferCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("warehouse:transfer:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TransferOut:
    if payload.source_warehouse_id == payload.destination_warehouse_id:
        raise DomainValidationError("Source and destination warehouses must differ.")
    assert_warehouse_access(ctx, payload.source_warehouse_id)

    tr = WarehouseTransfer(
        company_id=ctx.company_id,
        source_warehouse_id=payload.source_warehouse_id,
        destination_warehouse_id=payload.destination_warehouse_id,
        transfer_number=payload.transfer_number.strip().upper(),
        status=TransferStatus.REQUESTED.value,
        requested_by_user_id=ctx.user.id,
        notes=payload.notes,
    )
    session.add(tr)
    await session.flush()

    for line in payload.items:
        session.add(
            WarehouseTransferItem(
                transfer_id=tr.id,
                product_id=line.product_id,
                quantity_requested=line.quantity_requested,
            )
        )
    await record_audit(
        session,
        action="CREATE",
        entity_type="warehouse_transfer",
        entity_id=tr.id,
        company_id=ctx.company_id,
        warehouse_id=tr.source_warehouse_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        request=request,
    )
    await session.commit()
    reloaded = (
        await session.execute(
            select(WarehouseTransfer)
            .where(WarehouseTransfer.id == tr.id)
            .options(selectinload(WarehouseTransfer.items))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return TransferOut.model_validate(reloaded)


@transfers_router.post("/{transfer_id}/approve", response_model=TransferOut)
async def approve_transfer(
    transfer_id: UUID,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("warehouse:transfer:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TransferOut:
    tr = (
        await session.execute(
            select(WarehouseTransfer)
            .where(WarehouseTransfer.id == transfer_id, WarehouseTransfer.company_id == ctx.company_id)
            .options(selectinload(WarehouseTransfer.items))
        )
    ).scalar_one_or_none()
    if tr is None:
        raise NotFoundError("Warehouse transfer not found.")
    if tr.status != TransferStatus.REQUESTED.value:
        raise StateTransitionError(f"Cannot approve transfer in state '{tr.status}'.")
    tr.status = TransferStatus.APPROVED.value
    tr.approved_by_user_id = ctx.user.id
    await session.commit()
    return TransferOut.model_validate(tr)


@transfers_router.post("/{transfer_id}/dispatch", response_model=TransferOut)
async def dispatch_transfer(
    transfer_id: UUID,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("warehouse:transfer:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TransferOut:
    """FEFO allocate & deduct stock from source warehouse on dispatch."""
    tr = (
        await session.execute(
            select(WarehouseTransfer)
            .where(WarehouseTransfer.id == transfer_id, WarehouseTransfer.company_id == ctx.company_id)
            .options(selectinload(WarehouseTransfer.items))
        )
    ).scalar_one_or_none()
    if tr is None:
        raise NotFoundError("Warehouse transfer not found.")
    assert_warehouse_access(ctx, tr.source_warehouse_id)
    if tr.status != TransferStatus.APPROVED.value:
        raise StateTransitionError("Transfer must be APPROVED before dispatch.")

    original_items = list(tr.items)
    tr.items.clear()
    await session.flush()

    for req_item in original_items:
        slices = await allocate_fefo(
            session,
            company_id=ctx.company_id,
            product_id=req_item.product_id,
            location_type=LocationType.WAREHOUSE,
            location_id=tr.source_warehouse_id,
            quantity_needed=req_item.quantity_requested,
        )
        for sl in slices:
            await post_stock_movement(
                session,
                company_id=ctx.company_id,
                product_id=req_item.product_id,
                batch_id=sl.batch_id,
                location_type=LocationType.WAREHOUSE,
                location_id=tr.source_warehouse_id,
                transaction_type=StockTransactionType.TRANSFER_OUT,
                quantity_delta=-sl.quantity,
                bucket="ON_HAND",
                unit_cost=sl.unit_cost,
                reference_type="warehouse_transfer",
                reference_id=tr.id,
                actor_user_id=ctx.user.id,
                reason=f"Transfer dispatch {tr.transfer_number}",
            )
            tr.items.append(
                WarehouseTransferItem(
                    transfer_id=tr.id,
                    product_id=req_item.product_id,
                    batch_id=sl.batch_id,
                    quantity_requested=sl.quantity,
                    quantity_dispatched=sl.quantity,
                )
            )

    tr.status = TransferStatus.DISPATCHED.value
    tr.dispatched_at = datetime.now(UTC)
    await record_audit(
        session,
        action="DISPATCH",
        entity_type="warehouse_transfer",
        entity_id=tr.id,
        company_id=ctx.company_id,
        warehouse_id=tr.source_warehouse_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        request=request,
    )
    await session.commit()
    reloaded = (
        await session.execute(
            select(WarehouseTransfer)
            .where(WarehouseTransfer.id == tr.id)
            .options(selectinload(WarehouseTransfer.items))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return TransferOut.model_validate(reloaded)


@transfers_router.post("/{transfer_id}/receive", response_model=TransferOut)
async def receive_transfer(
    transfer_id: UUID,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("warehouse:transfer:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TransferOut:
    """Confirm receipt at destination warehouse and reconcile ON_HAND balance."""
    tr = (
        await session.execute(
            select(WarehouseTransfer)
            .where(WarehouseTransfer.id == transfer_id, WarehouseTransfer.company_id == ctx.company_id)
            .options(selectinload(WarehouseTransfer.items))
        )
    ).scalar_one_or_none()
    if tr is None:
        raise NotFoundError("Warehouse transfer not found.")
    assert_warehouse_access(ctx, tr.destination_warehouse_id)
    if tr.status != TransferStatus.DISPATCHED.value:
        raise StateTransitionError("Transfer must be DISPATCHED before receiving.")

    for item in tr.items:
        assert item.batch_id is not None
        batch = (await session.execute(select(Batch).where(Batch.id == item.batch_id))).scalar_one()
        await post_stock_movement(
            session,
            company_id=ctx.company_id,
            product_id=item.product_id,
            batch_id=item.batch_id,
            location_type=LocationType.WAREHOUSE,
            location_id=tr.destination_warehouse_id,
            transaction_type=StockTransactionType.TRANSFER_IN,
            quantity_delta=item.quantity_dispatched,
            bucket="ON_HAND",
            unit_cost=batch.unit_cost,
            reference_type="warehouse_transfer",
            reference_id=tr.id,
            actor_user_id=ctx.user.id,
            reason=f"Transfer received {tr.transfer_number}",
        )
        item.quantity_received = item.quantity_dispatched

    tr.status = TransferStatus.RECEIVED.value
    tr.received_at = datetime.now(UTC)
    await record_audit(
        session,
        action="RECEIVE",
        entity_type="warehouse_transfer",
        entity_id=tr.id,
        company_id=ctx.company_id,
        warehouse_id=tr.destination_warehouse_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        request=request,
    )
    await session.commit()
    return TransferOut.model_validate(tr)


# =============================================================================
# DISTRIBUTION ORDERS, SHIPMENTS & PROOF OF DELIVERY (WAREHOUSE -> PHARMACY)
# =============================================================================
@distribution_router.get("/orders", response_model=list[DistributionOrderOut])
async def list_distribution_orders(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("distribution:shipment:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[DistributionOrderOut]:
    rows = (
        await session.execute(
            select(DistributionOrder)
            .where(DistributionOrder.company_id == ctx.company_id)
            .options(
                selectinload(DistributionOrder.items),
                selectinload(DistributionOrder.shipments),
            )
            .order_by(DistributionOrder.created_at.desc())
        )
    ).scalars().all()
    return [DistributionOrderOut.model_validate(r) for r in rows]


@distribution_router.post(
    "/orders",
    response_model=DistributionOrderOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_distribution_order(
    payload: DistributionCreate,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("distribution:shipment:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> DistributionOrderOut:
    order = DistributionOrder(
        company_id=ctx.company_id,
        source_warehouse_id=payload.source_warehouse_id,
        destination_branch_id=payload.destination_branch_id,
        order_number=payload.order_number.strip().upper(),
        status=DistributionStatus.APPROVED.value,
        requested_by_user_id=ctx.user.id,
        notes=payload.notes,
    )
    session.add(order)
    await session.flush()
    for line in payload.items:
        session.add(
            DistributionItem(
                distribution_order_id=order.id,
                product_id=line.product_id,
                quantity_requested=line.quantity_requested,
            )
        )
    await session.commit()
    reloaded = (
        await session.execute(
            select(DistributionOrder)
            .where(DistributionOrder.id == order.id)
            .options(
                selectinload(DistributionOrder.items),
                selectinload(DistributionOrder.shipments),
            )
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return DistributionOrderOut.model_validate(reloaded)


@distribution_router.post("/orders/{order_id}/dispatch", response_model=DistributionOrderOut)
async def dispatch_distribution_order(
    order_id: UUID,
    payload: ShipmentDispatchIn,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("distribution:shipment:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> DistributionOrderOut:
    """FEFO allocate from warehouse and create tracked shipment to pharmacy branch."""
    order = (
        await session.execute(
            select(DistributionOrder)
            .where(DistributionOrder.id == order_id, DistributionOrder.company_id == ctx.company_id)
            .options(
                selectinload(DistributionOrder.items),
                selectinload(DistributionOrder.shipments),
            )
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Distribution order not found.")
    assert_warehouse_access(ctx, order.source_warehouse_id)
    if order.status != DistributionStatus.APPROVED.value:
        raise StateTransitionError("Distribution order must be APPROVED before dispatch.")

    original_items = list(order.items)
    order.items.clear()
    await session.flush()

    for line in original_items:
        slices = await allocate_fefo(
            session,
            company_id=ctx.company_id,
            product_id=line.product_id,
            location_type=LocationType.WAREHOUSE,
            location_id=order.source_warehouse_id,
            quantity_needed=line.quantity_requested,
        )
        for sl in slices:
            await post_stock_movement(
                session,
                company_id=ctx.company_id,
                product_id=line.product_id,
                batch_id=sl.batch_id,
                location_type=LocationType.WAREHOUSE,
                location_id=order.source_warehouse_id,
                transaction_type=StockTransactionType.DISTRIBUTION_DISPATCH,
                quantity_delta=-sl.quantity,
                bucket="ON_HAND",
                unit_cost=sl.unit_cost,
                reference_type="distribution_order",
                reference_id=order.id,
                actor_user_id=ctx.user.id,
                reason=f"Dispatched {order.order_number}",
            )
            order.items.append(
                DistributionItem(
                    distribution_order_id=order.id,
                    product_id=line.product_id,
                    batch_id=sl.batch_id,
                    quantity_requested=sl.quantity,
                    quantity_dispatched=sl.quantity,
                )
            )

    shipment = Shipment(
        company_id=ctx.company_id,
        distribution_order_id=order.id,
        tracking_number=payload.tracking_number.strip().upper(),
        carrier_name=payload.carrier_name.strip(),
        driver_name=payload.driver_name,
        vehicle_number=payload.vehicle_number,
        cold_chain_verified=payload.cold_chain_verified,
        status="IN_TRANSIT",
        dispatched_at=datetime.now(UTC),
    )
    session.add(shipment)
    order.status = DistributionStatus.DISPATCHED.value
    await record_audit(
        session,
        action="DISPATCH_SHIPMENT",
        entity_type="distribution_order",
        entity_id=order.id,
        company_id=ctx.company_id,
        branch_id=order.destination_branch_id,
        warehouse_id=order.source_warehouse_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"tracking_number": shipment.tracking_number},
        request=request,
    )
    await session.commit()
    reloaded = (
        await session.execute(
            select(DistributionOrder)
            .where(DistributionOrder.id == order.id)
            .options(
                selectinload(DistributionOrder.items),
                selectinload(DistributionOrder.shipments),
            )
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return DistributionOrderOut.model_validate(reloaded)


@distribution_router.post("/orders/{order_id}/deliver", response_model=DistributionOrderOut)
async def confirm_branch_delivery(
    order_id: UUID,
    payload: DeliveryConfirmIn,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("distribution:shipment:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> DistributionOrderOut:
    """Record Proof of Delivery (POD) and credit stock into destination pharmacy branch inventory."""
    order = (
        await session.execute(
            select(DistributionOrder)
            .where(DistributionOrder.id == order_id, DistributionOrder.company_id == ctx.company_id)
            .options(
                selectinload(DistributionOrder.items),
                selectinload(DistributionOrder.shipments),
            )
        )
    ).scalar_one_or_none()
    if order is None:
        raise NotFoundError("Distribution order not found.")
    assert_branch_access(ctx, order.destination_branch_id)
    if order.status != DistributionStatus.DISPATCHED.value or not order.shipments:
        raise StateTransitionError("Order must be DISPATCHED before recording delivery.")

    shipment = order.shipments[0]
    now = datetime.now(UTC)
    shipment.status = "DELIVERED"
    session.add(
        Delivery(
            company_id=ctx.company_id,
            shipment_id=shipment.id,
            received_by_name=payload.received_by_name,
            received_by_user_id=ctx.user.id,
            pod_document_key=payload.pod_document_key,
            delivered_at=now,
            condition_notes=payload.condition_notes,
        )
    )

    for item in order.items:
        assert item.batch_id is not None
        batch = (await session.execute(select(Batch).where(Batch.id == item.batch_id))).scalar_one()
        if batch.status == "RECALLED":
            raise ConflictError("Cannot receive a recalled batch into pharmacy saleable stock.")
        await post_stock_movement(
            session,
            company_id=ctx.company_id,
            product_id=item.product_id,
            batch_id=item.batch_id,
            location_type=LocationType.BRANCH,
            location_id=order.destination_branch_id,
            transaction_type=StockTransactionType.DISTRIBUTION_RECEIPT,
            quantity_delta=item.quantity_dispatched,
            bucket="ON_HAND",
            unit_cost=batch.unit_cost,
            reference_type="distribution_order",
            reference_id=order.id,
            actor_user_id=ctx.user.id,
            reason=f"Branch delivery POD {order.order_number}",
        )
        item.quantity_delivered = item.quantity_dispatched

    order.status = DistributionStatus.DELIVERED.value
    await record_audit(
        session,
        action="DELIVERY_POD",
        entity_type="distribution_order",
        entity_id=order.id,
        company_id=ctx.company_id,
        branch_id=order.destination_branch_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"received_by": payload.received_by_name},
        request=request,
    )
    await session.commit()
    return DistributionOrderOut.model_validate(order)
