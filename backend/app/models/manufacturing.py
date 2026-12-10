"""Module 02 — Manufacturing models: formulations, BOM, production orders, batches, operations."""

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
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ProductionOrderStatus(StrEnum):
    PLANNED = "PLANNED"
    MATERIALS_RESERVED = "MATERIALS_RESERVED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class Formulation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Master pharmaceutical formulation recipe producing a finished medicine."""

    __tablename__ = "formulations"
    __table_args__ = (
        UniqueConstraint("company_id", "code", "version", name="uq_formulations_company_code_ver"),
        CheckConstraint("batch_size_qty > 0", name="formulations_batch_size_positive"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    version: Mapped[str] = mapped_column(String(16), nullable=False, default="1.0")
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    batch_size_qty: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    overhead_cost_per_batch: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    shelf_life_days: Mapped[int] = mapped_column(Integer, nullable=False, default=730)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    bom_items: Mapped[list["BillOfMaterial"]] = relationship(
        back_populates="formulation", cascade="all, delete-orphan"
    )


class BillOfMaterial(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Raw material and packaging components required per formulation batch."""

    __tablename__ = "bill_of_materials"
    __table_args__ = (
        UniqueConstraint("formulation_id", "material_product_id", name="uq_bom_formulation_material"),
        CheckConstraint("quantity_required > 0", name="bom_qty_positive"),
    )

    formulation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("formulations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    material_product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    quantity_required: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    scrap_factor_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00")
    )

    formulation: Mapped["Formulation"] = relationship(back_populates="bom_items")


class ProductionOrder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Manufacturing execution order implementing Workflow A."""

    __tablename__ = "production_orders"
    __table_args__ = (
        UniqueConstraint("company_id", "order_number", name="uq_prod_orders_company_number"),
        CheckConstraint("planned_quantity > 0", name="prod_orders_planned_qty_positive"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    branch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    source_warehouse_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    target_warehouse_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    formulation_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("formulations.id", ondelete="RESTRICT"), nullable=False
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    order_number: Mapped[str] = mapped_column(String(40), nullable=False)
    planned_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    actual_quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    material_cost: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    overhead_cost: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    total_cost: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ProductionOrderStatus.PLANNED
    )
    planned_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    materials: Mapped[list["ProductionOrderMaterial"]] = relationship(
        back_populates="production_order", cascade="all, delete-orphan"
    )
    operations: Mapped[list["BatchOperation"]] = relationship(
        back_populates="production_order", cascade="all, delete-orphan"
    )
    production_batches: Mapped[list["ProductionBatch"]] = relationship(
        back_populates="production_order"
    )


class ProductionOrderMaterial(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Material requirements and actual issued quantities for a production order."""

    __tablename__ = "production_order_materials"

    production_order_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("production_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    material_product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    required_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    issued_quantity: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    total_issued_cost: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )

    production_order: Mapped["ProductionOrder"] = relationship(back_populates="materials")


class ProductionBatch(UUIDPrimaryKeyMixin, Base):
    """Links a completed production order to its manufactured pharmaceutical Batch (PENDING_QC)."""

    __tablename__ = "production_batches"

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    production_order_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("production_orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    batch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("batches.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    produced_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    yield_percentage: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    manufacturing_cost_per_unit: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )

    production_order: Mapped["ProductionOrder"] = relationship(back_populates="production_batches")


class BatchOperation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Step-by-step manufacturing execution record (blending, granulation, compression, blister)."""

    __tablename__ = "batch_operations"

    production_order_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("production_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    step_number: Mapped[int] = mapped_column(Integer, nullable=False)
    operation_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="COMPLETED")
    operator_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    production_order: Mapped["ProductionOrder"] = relationship(back_populates="operations")
