"""Inventory management models: batches, balances, immutable stock ledger, and reservations."""

from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class BatchStatus(StrEnum):
    PENDING_QC = "PENDING_QC"
    QUARANTINE = "QUARANTINE"
    RELEASED = "RELEASED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    RECALLED = "RECALLED"


class LocationType(StrEnum):
    WAREHOUSE = "WAREHOUSE"
    BRANCH = "BRANCH"


class StockTransactionType(StrEnum):
    GOODS_RECEIPT = "GOODS_RECEIPT"
    PRODUCTION_ISSUE = "PRODUCTION_ISSUE"
    PRODUCTION_OUTPUT = "PRODUCTION_OUTPUT"
    QC_RELEASE = "QC_RELEASE"
    QC_REJECT = "QC_REJECT"
    QUARANTINE_HOLD = "QUARANTINE_HOLD"
    RECALL_BLOCK = "RECALL_BLOCK"
    TRANSFER_OUT = "TRANSFER_OUT"
    TRANSFER_IN = "TRANSFER_IN"
    DISTRIBUTION_DISPATCH = "DISTRIBUTION_DISPATCH"
    DISTRIBUTION_RECEIPT = "DISTRIBUTION_RECEIPT"
    POS_SALE = "POS_SALE"
    POS_RETURN = "POS_RETURN"
    ADJUSTMENT_IN = "ADJUSTMENT_IN"
    ADJUSTMENT_OUT = "ADJUSTMENT_OUT"
    DAMAGE_WRITE_OFF = "DAMAGE_WRITE_OFF"


class ReservationStatus(StrEnum):
    ACTIVE = "ACTIVE"
    CONSUMED = "CONSUMED"
    RELEASED = "RELEASED"
    EXPIRED = "EXPIRED"


class Batch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Pharmaceutical batch/lot record with strict expiry and quality release lifecycle.

    Newly created batches default to PENDING_QC and cannot become saleable automatically.
    """

    __tablename__ = "batches"
    __table_args__ = (
        UniqueConstraint("company_id", "product_id", "batch_number", name="uq_batches_company_product_lot"),
        Index("ix_batches_fefo", "company_id", "product_id", "status", "expiry_date"),
        Index("ix_batches_expiry", "company_id", "expiry_date"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    supplier_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True
    )
    batch_number: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="PROCUREMENT")
    manufactured_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=Decimal("0.0000"))
    initial_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=Decimal("0.0000"))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default=BatchStatus.PENDING_QC)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    released_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    product: Mapped["Product"] = relationship()  # type: ignore[name-defined]  # noqa: F821


class InventoryBalance(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Materialized batch-level stock balance per warehouse or branch location.

    Updated ONLY through transactional inventory service methods using row-level locking.
    """

    __tablename__ = "inventory_balances"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "batch_id",
            "location_type",
            "location_id",
            name="uq_inventory_balances_batch_location",
        ),
        CheckConstraint("quantity_on_hand >= 0", name="inv_bal_on_hand_non_negative"),
        CheckConstraint("quantity_reserved >= 0", name="inv_bal_reserved_non_negative"),
        CheckConstraint("quantity_quarantined >= 0", name="inv_bal_quarantined_non_negative"),
        CheckConstraint("quantity_damaged >= 0", name="inv_bal_damaged_non_negative"),
        CheckConstraint("quantity_recalled >= 0", name="inv_bal_recalled_non_negative"),
        Index("ix_inv_bal_company_loc_product", "company_id", "location_type", "location_id", "product_id"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    location_type: Mapped[str] = mapped_column(String(24), nullable=False)
    location_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    quantity_on_hand: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    quantity_reserved: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    quantity_quarantined: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    quantity_damaged: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    quantity_recalled: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )

    batch: Mapped["Batch"] = relationship()
    product: Mapped["Product"] = relationship()  # type: ignore[name-defined]  # noqa: F821

    @property
    def quantity_available(self) -> Decimal:
        """Saleable/allocatable quantity excluding reserved stock."""
        return self.quantity_on_hand - self.quantity_reserved


class StockTransaction(UUIDPrimaryKeyMixin, Base):
    """Immutable append-only stock ledger recording every quantity movement."""

    __tablename__ = "stock_transactions"
    __table_args__ = (
        Index("ix_stock_tx_company_created", "company_id", "created_at"),
        Index("ix_stock_tx_batch", "batch_id", "created_at"),
        Index("ix_stock_tx_location", "location_type", "location_id"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False
    )
    location_type: Mapped[str] = mapped_column(String(24), nullable=False)
    location_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    bucket: Mapped[str] = mapped_column(String(24), nullable=False, default="ON_HAND")
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=Decimal("0.0000"))
    reference_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reference_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class StockReservation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Active stock reservation preventing concurrent overselling across transfers, production & POS."""

    __tablename__ = "stock_reservations"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="stock_reservations_qty_positive"),
        Index("ix_stock_res_ref", "reference_type", "reference_id"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    inventory_balance_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory_balances.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    location_type: Mapped[str] = mapped_column(String(24), nullable=False)
    location_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    reference_type: Mapped[str] = mapped_column(String(64), nullable=False)
    reference_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=ReservationStatus.ACTIVE)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
