"""Transactional Inventory Ledger, Row-Locked Balance Updates, Reservations & FEFO Allocation Engine."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, DomainValidationError
from app.models.inventory import (
    Batch,
    BatchStatus,
    InventoryBalance,
    LocationType,
    ReservationStatus,
    StockReservation,
    StockTransaction,
    StockTransactionType,
)


@dataclass
class FefoAllocationSlice:
    balance_id: UUID
    batch_id: UUID
    batch_number: str
    expiry_date: date
    quantity: Decimal
    unit_cost: Decimal


async def get_or_create_balance_locked(
    session: AsyncSession,
    *,
    company_id: UUID,
    product_id: UUID,
    batch_id: UUID,
    location_type: LocationType | str,
    location_id: UUID,
) -> InventoryBalance:
    """Fetch (with FOR UPDATE row lock on PostgreSQL) or create an InventoryBalance row."""
    loc_type = location_type.value if isinstance(location_type, LocationType) else location_type
    stmt = (
        select(InventoryBalance)
        .where(
            InventoryBalance.company_id == company_id,
            InventoryBalance.batch_id == batch_id,
            InventoryBalance.location_type == loc_type,
            InventoryBalance.location_id == location_id,
        )
        .with_for_update()
    )
    balance = (await session.execute(stmt)).scalar_one_or_none()
    if balance is None:
        balance = InventoryBalance(
            company_id=company_id,
            product_id=product_id,
            batch_id=batch_id,
            location_type=loc_type,
            location_id=location_id,
        )
        session.add(balance)
        await session.flush()
    return balance


async def post_stock_movement(
    session: AsyncSession,
    *,
    company_id: UUID,
    product_id: UUID,
    batch_id: UUID,
    location_type: LocationType | str,
    location_id: UUID,
    transaction_type: StockTransactionType,
    quantity_delta: Decimal,
    bucket: str = "ON_HAND",
    unit_cost: Decimal = Decimal("0.0000"),
    reference_type: str | None = None,
    reference_id: str | UUID | None = None,
    actor_user_id: UUID | None = None,
    reason: str | None = None,
) -> tuple[InventoryBalance, StockTransaction]:
    """Atomically update locked InventoryBalance and append immutable StockTransaction."""
    if quantity_delta == Decimal("0"):
        raise DomainValidationError("Stock movement quantity_delta cannot be zero.")

    balance = await get_or_create_balance_locked(
        session,
        company_id=company_id,
        product_id=product_id,
        batch_id=batch_id,
        location_type=location_type,
        location_id=location_id,
    )

    bucket_map = {
        "ON_HAND": "quantity_on_hand",
        "QUARANTINE": "quantity_quarantined",
        "DAMAGED": "quantity_damaged",
        "RECALLED": "quantity_recalled",
    }
    attr = bucket_map.get(bucket)
    if attr is None:
        raise DomainValidationError(f"Unsupported inventory bucket '{bucket}'.")

    current_val: Decimal = getattr(balance, attr)
    new_val = current_val + quantity_delta
    if new_val < Decimal("0"):
        raise ConflictError(
            f"Insufficient stock in {bucket} bucket (available: {current_val}, delta: {quantity_delta}).",
            error_code="INSUFFICIENT_STOCK",
        )
    if bucket == "ON_HAND" and new_val < balance.quantity_reserved:
        raise ConflictError(
            f"Cannot reduce on-hand stock below reserved quantity ({balance.quantity_reserved}).",
            error_code="INSUFFICIENT_UNRESERVED_STOCK",
        )

    setattr(balance, attr, new_val)

    loc_type = location_type.value if isinstance(location_type, LocationType) else location_type
    tx = StockTransaction(
        company_id=company_id,
        product_id=product_id,
        batch_id=batch_id,
        location_type=loc_type,
        location_id=location_id,
        transaction_type=transaction_type.value,
        quantity_delta=quantity_delta,
        bucket=bucket,
        unit_cost=unit_cost,
        reference_type=reference_type,
        reference_id=str(reference_id) if reference_id is not None else None,
        actor_user_id=actor_user_id,
        reason=reason,
    )
    session.add(tx)
    await session.flush()
    return balance, tx


async def allocate_fefo(
    session: AsyncSession,
    *,
    company_id: UUID,
    product_id: UUID,
    location_type: LocationType | str,
    location_id: UUID,
    quantity_needed: Decimal,
    as_of_date: date | None = None,
) -> list[FefoAllocationSlice]:
    """Compute locked FEFO allocation across RELEASED, non-expired batches at a location."""
    if quantity_needed <= Decimal("0"):
        raise DomainValidationError("Allocation quantity must be positive.")

    today = as_of_date or date.today()
    loc_type = location_type.value if isinstance(location_type, LocationType) else location_type

    stmt = (
        select(InventoryBalance, Batch)
        .join(Batch, Batch.id == InventoryBalance.batch_id)
        .where(
            InventoryBalance.company_id == company_id,
            InventoryBalance.product_id == product_id,
            InventoryBalance.location_type == loc_type,
            InventoryBalance.location_id == location_id,
            InventoryBalance.quantity_on_hand > InventoryBalance.quantity_reserved,
            Batch.status == BatchStatus.RELEASED.value,
            Batch.expiry_date > today,
        )
        .order_by(Batch.expiry_date.asc(), Batch.created_at.asc())
        .with_for_update()
    )
    rows = (await session.execute(stmt)).all()

    remaining = quantity_needed
    slices: list[FefoAllocationSlice] = []
    for balance, batch in rows:
        avail = balance.quantity_on_hand - balance.quantity_reserved
        if avail <= Decimal("0"):
            continue
        take = min(avail, remaining)
        slices.append(
            FefoAllocationSlice(
                balance_id=balance.id,
                batch_id=batch.id,
                batch_number=batch.batch_number,
                expiry_date=batch.expiry_date,
                quantity=take,
                unit_cost=batch.unit_cost,
            )
        )
        remaining -= take
        if remaining <= Decimal("0"):
            break

    if remaining > Decimal("0"):
        raise ConflictError(
            f"Insufficient eligible FEFO stock for product {product_id}: short by {remaining}.",
            error_code="INSUFFICIENT_FEFO_STOCK",
        )
    return slices


async def reserve_fefo_stock(
    session: AsyncSession,
    *,
    company_id: UUID,
    product_id: UUID,
    location_type: LocationType | str,
    location_id: UUID,
    quantity: Decimal,
    reference_type: str,
    reference_id: str | UUID,
    actor_user_id: UUID | None = None,
) -> list[StockReservation]:
    """Reserve FEFO-ordered stock slices to prevent concurrent overselling."""
    slices = await allocate_fefo(
        session,
        company_id=company_id,
        product_id=product_id,
        location_type=location_type,
        location_id=location_id,
        quantity_needed=quantity,
    )
    loc_type = location_type.value if isinstance(location_type, LocationType) else location_type
    reservations: list[StockReservation] = []
    for sl in slices:
        bal = (
            await session.execute(
                select(InventoryBalance)
                .where(InventoryBalance.id == sl.balance_id)
                .with_for_update()
            )
        ).scalar_one()
        bal.quantity_reserved += sl.quantity
        res = StockReservation(
            company_id=company_id,
            inventory_balance_id=bal.id,
            batch_id=sl.batch_id,
            product_id=product_id,
            location_type=loc_type,
            location_id=location_id,
            quantity=sl.quantity,
            reference_type=reference_type,
            reference_id=str(reference_id),
            status=ReservationStatus.ACTIVE.value,
            created_by_user_id=actor_user_id,
        )
        session.add(res)
        reservations.append(res)
    await session.flush()
    return reservations


async def consume_reservations(
    session: AsyncSession,
    *,
    company_id: UUID,
    reference_type: str,
    reference_id: str | UUID,
    transaction_type: StockTransactionType,
    actor_user_id: UUID | None = None,
    reason: str | None = None,
) -> list[StockTransaction]:
    """Consume active reservations for a reference and post outbound stock ledger entries."""
    reservations = (
        await session.execute(
            select(StockReservation)
            .where(
                StockReservation.company_id == company_id,
                StockReservation.reference_type == reference_type,
                StockReservation.reference_id == str(reference_id),
                StockReservation.status == ReservationStatus.ACTIVE.value,
            )
            .with_for_update()
        )
    ).scalars().all()

    transactions: list[StockTransaction] = []
    for res in reservations:
        bal = (
            await session.execute(
                select(InventoryBalance)
                .where(InventoryBalance.id == res.inventory_balance_id)
                .with_for_update()
            )
        ).scalar_one()
        batch = (
            await session.execute(select(Batch).where(Batch.id == res.batch_id))
        ).scalar_one()

        bal.quantity_reserved -= res.quantity
        res.status = ReservationStatus.CONSUMED.value
        _, tx = await post_stock_movement(
            session,
            company_id=company_id,
            product_id=res.product_id,
            batch_id=res.batch_id,
            location_type=res.location_type,
            location_id=res.location_id,
            transaction_type=transaction_type,
            quantity_delta=-res.quantity,
            bucket="ON_HAND",
            unit_cost=batch.unit_cost,
            reference_type=reference_type,
            reference_id=reference_id,
            actor_user_id=actor_user_id,
            reason=reason,
        )
        transactions.append(tx)
    return transactions


async def release_reservations(
    session: AsyncSession,
    *,
    company_id: UUID,
    reference_type: str,
    reference_id: str | UUID,
) -> int:
    """Release active reservations when an order/transfer is cancelled."""
    reservations = (
        await session.execute(
            select(StockReservation)
            .where(
                StockReservation.company_id == company_id,
                StockReservation.reference_type == reference_type,
                StockReservation.reference_id == str(reference_id),
                StockReservation.status == ReservationStatus.ACTIVE.value,
            )
            .with_for_update()
        )
    ).scalars().all()
    for res in reservations:
        bal = (
            await session.execute(
                select(InventoryBalance)
                .where(InventoryBalance.id == res.inventory_balance_id)
                .with_for_update()
            )
        ).scalar_one()
        bal.quantity_reserved = max(Decimal("0"), bal.quantity_reserved - res.quantity)
        res.status = ReservationStatus.RELEASED.value
    await session.flush()
    return len(reservations)
