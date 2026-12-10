"""Module 09, 10 & 11 — Prescriptions, Dispensing, Pharmacy POS Sales, Payments, Returns & Shifts."""

from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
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


class PrescriptionStatus(StrEnum):
    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    DISPENSED = "DISPENSED"


class SaleStatus(StrEnum):
    COMPLETED = "COMPLETED"
    PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED"
    REFUNDED = "REFUNDED"


class Prescription(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Prescription record under licensed pharmacist review (fictional/non-PHI demo references only)."""

    __tablename__ = "prescriptions"
    __table_args__ = (
        UniqueConstraint("company_id", "prescription_number", name="uq_rx_company_number"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    branch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    prescription_number: Mapped[str] = mapped_column(String(40), nullable=False)
    patient_reference_code: Mapped[str] = mapped_column(String(64), nullable=False)
    prescriber_name: Mapped[str] = mapped_column(String(150), nullable=False)
    prescriber_license: Mapped[str] = mapped_column(String(80), nullable=False)
    document_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=PrescriptionStatus.PENDING_REVIEW
    )
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    items: Mapped[list["PrescriptionItem"]] = relationship(
        back_populates="prescription", cascade="all, delete-orphan"
    )


class PrescriptionItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Individual prescribed product quantity verified by a licensed pharmacist."""

    __tablename__ = "prescription_items"

    prescription_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("prescriptions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    quantity_prescribed: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    quantity_dispensed: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )

    prescription: Mapped["Prescription"] = relationship(back_populates="items")


class DispensingRecord(UUIDPrimaryKeyMixin, Base):
    """Immutable dispensing record capturing pharmacist authorization and batch traceability."""

    __tablename__ = "dispensing_records"

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    branch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    prescription_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("prescriptions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    sale_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sales.id", ondelete="SET NULL"), nullable=True
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False
    )
    quantity_dispensed: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    pharmacist_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    dispensed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class CashierShift(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Branch POS cashier shift with opening float and closing reconciliation."""

    __tablename__ = "cashier_shifts"

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    branch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    cashier_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    opening_cash: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=Decimal("0.0000"))
    expected_cash: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=Decimal("0.0000"))
    counted_cash: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN")
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Sale(UUIDPrimaryKeyMixin, Base):
    """Immutable pharmacy POS sales invoice (Workflow D)."""

    __tablename__ = "sales"
    __table_args__ = (
        UniqueConstraint("company_id", "invoice_number", name="uq_sales_company_invoice"),
        Index("ix_sales_branch_created", "branch_id", "created_at"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    branch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    cashier_shift_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cashier_shifts.id", ondelete="SET NULL"), nullable=True
    )
    prescription_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("prescriptions.id", ondelete="SET NULL"), nullable=True
    )
    invoice_number: Mapped[str] = mapped_column(String(40), nullable=False)
    subtotal_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=SaleStatus.COMPLETED)
    cashier_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    items: Mapped[list["SaleItem"]] = relationship(back_populates="sale", cascade="all, delete-orphan")
    payments: Mapped[list["Payment"]] = relationship(back_populates="sale", cascade="all, delete-orphan")


class SaleItem(UUIDPrimaryKeyMixin, Base):
    """Batch-traceable POS line item allocated via FEFO."""

    __tablename__ = "sale_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="sale_items_qty_positive"),
    )

    sale_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sales.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)

    sale: Mapped["Sale"] = relationship(back_populates="items")


class Payment(UUIDPrimaryKeyMixin, Base):
    """Immutable payment transaction attached to a POS sale."""

    __tablename__ = "payments"

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    sale_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sales.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    reference_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    paid_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    sale: Mapped["Sale"] = relationship(back_populates="payments")


class SalesReturn(UUIDPrimaryKeyMixin, Base):
    """Controlled pharmacy sales return and refund record."""

    __tablename__ = "sales_returns"

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    branch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False
    )
    sale_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sales.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    return_number: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    refund_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    authorized_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    items: Mapped[list["SalesReturnItem"]] = relationship(
        back_populates="sales_return", cascade="all, delete-orphan"
    )


class SalesReturnItem(UUIDPrimaryKeyMixin, Base):
    """Returned batch line item (returned items enter quarantine/on-hand per policy)."""

    __tablename__ = "sales_return_items"

    sales_return_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sales_returns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    refund_line_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)

    sales_return: Mapped["SalesReturn"] = relationship(back_populates="items")
