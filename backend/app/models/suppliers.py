"""Supplier master profiles and immutable compliance verification records."""

from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.database import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class SupplierType(StrEnum):
    RAW_MATERIAL = "RAW_MATERIAL"
    PACKAGING = "PACKAGING"
    FINISHED_GOODS = "FINISHED_GOODS"
    LOGISTICS = "LOGISTICS"
    EQUIPMENT = "EQUIPMENT"


class SupplierVerificationStatus(StrEnum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    SUSPENDED = "SUSPENDED"
    REJECTED = "REJECTED"


class VerificationType(StrEnum):
    GMP_CERTIFICATE = "GMP_CERTIFICATE"
    WHOLESALE_LICENSE = "WHOLESALE_LICENSE"
    QUALITY_AUDIT = "QUALITY_AUDIT"
    ISO_CERTIFICATION = "ISO_CERTIFICATION"
    FINANCIAL_REVIEW = "FINANCIAL_REVIEW"


class VerificationOutcome(StrEnum):
    PASSED = "PASSED"
    CONDITIONAL = "CONDITIONAL"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


class Supplier(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    """Approved or candidate vendor supplying raw materials, packaging, or medicines."""

    __tablename__ = "suppliers"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_suppliers_company_code"),
        CheckConstraint("payment_terms_days >= 0", name="suppliers_payment_terms_non_negative"),
        CheckConstraint(
            "rating_score IS NULL OR (rating_score >= 0 AND rating_score <= 5)",
            name="suppliers_rating_range",
        ),
        Index("ix_suppliers_company_status", "company_id", "verification_status"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    legal_name: Mapped[str] = mapped_column(String(250), nullable=False)
    supplier_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default=SupplierType.RAW_MATERIAL
    )
    tax_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    license_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    contact_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True)
    payment_terms_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=SupplierVerificationStatus.PENDING
    )
    rating_score: Mapped[Decimal | None] = mapped_column(Numeric(4, 2), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    verifications: Mapped[list["SupplierVerification"]] = relationship(
        back_populates="supplier",
        order_by="SupplierVerification.created_at.desc()",
    )


class SupplierVerification(UUIDPrimaryKeyMixin, Base):
    """Immutable compliance verification record for a supplier (GMP, license, QA audit)."""

    __tablename__ = "supplier_verifications"
    __table_args__ = (
        Index("ix_supplier_verifications_supplier", "supplier_id", "created_at"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    supplier_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False
    )
    verification_type: Mapped[str] = mapped_column(String(40), nullable=False)
    certificate_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    issuing_authority: Mapped[str | None] = mapped_column(String(200), nullable=True)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)
    verified_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    expires_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    document_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    findings: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    supplier: Mapped["Supplier"] = relationship(back_populates="verifications")
