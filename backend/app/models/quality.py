"""Module 03 — Quality Assurance, Quality Control, Quarantine, NCR, CAPA & Product Recalls."""

from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON, Uuid

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class InspectionStatus(StrEnum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    PASSED = "PASSED"
    FAILED = "FAILED"


class ApprovalDecision(StrEnum):
    RELEASED = "RELEASED"
    REJECTED = "REJECTED"
    QUARANTINE_EXTENDED = "QUARANTINE_EXTENDED"


class RecallStatus(StrEnum):
    INITIATED = "INITIATED"
    ACTIVE = "ACTIVE"
    RECONCILED = "RECONCILED"
    CLOSED = "CLOSED"


class QualityInspection(UUIDPrimaryKeyMixin, Base):
    """Immutable QA/QC inspection record for incoming material or manufactured batch."""

    __tablename__ = "quality_inspections"
    __table_args__ = (
        UniqueConstraint("company_id", "inspection_number", name="uq_qi_company_number"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    warehouse_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="SET NULL"), nullable=True
    )
    inspection_number: Mapped[str] = mapped_column(String(40), nullable=False)
    inspection_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=InspectionStatus.PENDING)
    inspector_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    summary_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    test_results: Mapped[list["QualityTestResult"]] = relationship(
        back_populates="inspection", cascade="all, delete-orphan"
    )
    approvals: Mapped[list["QualityApproval"]] = relationship(back_populates="inspection")


class QualityTestResult(UUIDPrimaryKeyMixin, Base):
    """Immutable laboratory analytical test result attached to an inspection."""

    __tablename__ = "quality_test_results"

    inspection_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quality_inspections.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    test_name: Mapped[str] = mapped_column(String(120), nullable=False)
    specification_min: Mapped[str | None] = mapped_column(String(64), nullable=True)
    specification_max: Mapped[str | None] = mapped_column(String(64), nullable=True)
    observed_value: Mapped[str] = mapped_column(String(120), nullable=False)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    recorded_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    inspection: Mapped["QualityInspection"] = relationship(back_populates="test_results")


class QualityApproval(UUIDPrimaryKeyMixin, Base):
    """Immutable authorized QA release/rejection sign-off record."""

    __tablename__ = "quality_approvals"

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    inspection_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quality_inspections.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    approver_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    inspection: Mapped["QualityInspection"] = relationship(back_populates="approvals")


class QuarantineRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Formal quarantine tracking for batches under hold."""

    __tablename__ = "quarantines"

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    warehouse_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="SET NULL"), nullable=True
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE")
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NonConformance(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Non-Conformance Report (NCR) documenting quality deviations."""

    __tablename__ = "non_conformances"
    __table_args__ = (
        UniqueConstraint("company_id", "ncr_number", name="uq_ncr_company_number"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("batches.id", ondelete="SET NULL"), nullable=True
    )
    inspection_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("quality_inspections.id", ondelete="SET NULL"), nullable=True
    )
    ncr_number: Mapped[str] = mapped_column(String(40), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, default="MAJOR")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN")
    reported_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CapaRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Corrective and Preventive Action (CAPA) linked to an NCR."""

    __tablename__ = "capa_records"
    __table_args__ = (
        UniqueConstraint("company_id", "capa_number", name="uq_capa_company_number"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    non_conformance_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("non_conformances.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    capa_number: Mapped[str] = mapped_column(String(40), nullable=False)
    action_type: Mapped[str] = mapped_column(String(24), nullable=False, default="CORRECTIVE")
    action_plan: Mapped[str] = mapped_column(Text, nullable=False)
    owner_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN")
    verified_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ProductRecall(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Workflow E: Enterprise pharmaceutical product recall across all locations."""

    __tablename__ = "product_recalls"
    __table_args__ = (
        UniqueConstraint("company_id", "recall_number", name="uq_recalls_company_number"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    recall_number: Mapped[str] = mapped_column(String(40), nullable=False)
    severity_class: Mapped[str] = mapped_column(String(24), nullable=False, default="CLASS_II")
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=RecallStatus.ACTIVE)
    initiated_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    initiated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    closed_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reconciliation_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    batch_items: Mapped[list["RecallBatchItem"]] = relationship(
        back_populates="recall", cascade="all, delete-orphan"
    )


class RecallBatchItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Per-batch recall blocking, traceability, and reconciliation record."""

    __tablename__ = "recall_batch_items"
    __table_args__ = (
        UniqueConstraint("recall_id", "batch_id", name="uq_recall_batch_item"),
    )

    recall_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_recalls.id", ondelete="CASCADE"), nullable=False, index=True
    )
    batch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quantity_blocked: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    quantity_returned: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    quantity_reconciled: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    affected_locations_json: Mapped[list | None] = mapped_column(JSON, nullable=True)

    recall: Mapped["ProductRecall"] = relationship(back_populates="batch_items")
