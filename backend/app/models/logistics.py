"""Module 07 & 08 — Warehouse locations, inter-warehouse transfers, distribution orders & deliveries."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import Uuid

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class TransferStatus(StrEnum):
    REQUESTED = "REQUESTED"
    APPROVED = "APPROVED"
    DISPATCHED = "DISPATCHED"
    RECEIVED = "RECEIVED"
    CANCELLED = "CANCELLED"


class DistributionStatus(StrEnum):
    REQUESTED = "REQUESTED"
    APPROVED = "APPROVED"
    DISPATCHED = "DISPATCHED"
    DELIVERED = "DELIVERED"
    RETURNED = "RETURNED"


class WarehouseLocation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Physical bin/zone/cold-storage slot inside a warehouse."""

    __tablename__ = "warehouse_locations"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "code", name="uq_wh_loc_code"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    warehouse_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    zone: Mapped[str] = mapped_column(String(64), nullable=False)
    aisle: Mapped[str | None] = mapped_column(String(32), nullable=True)
    bin_type: Mapped[str] = mapped_column(String(32), nullable=False, default="STANDARD")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class WarehouseTransfer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Workflow C: Controlled inter-warehouse stock transfer with FEFO dispatch & receipt."""

    __tablename__ = "warehouse_transfers"
    __table_args__ = (
        UniqueConstraint("company_id", "transfer_number", name="uq_wh_transfer_number"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    source_warehouse_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    destination_warehouse_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    transfer_number: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default=TransferStatus.REQUESTED)
    requested_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    items: Mapped[list["WarehouseTransferItem"]] = relationship(
        back_populates="transfer", cascade="all, delete-orphan"
    )


class WarehouseTransferItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Product/batch line item on an inter-warehouse transfer."""

    __tablename__ = "warehouse_transfer_items"
    __table_args__ = (
        CheckConstraint("quantity_requested > 0", name="wh_transfer_qty_positive"),
    )

    transfer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouse_transfers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("batches.id", ondelete="RESTRICT"), nullable=True
    )
    quantity_requested: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    quantity_dispatched: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    quantity_received: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )

    transfer: Mapped["WarehouseTransfer"] = relationship(back_populates="items")


class DistributionOrder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Warehouse-to-Pharmacy branch replenishment order."""

    __tablename__ = "distribution_orders"
    __table_args__ = (
        UniqueConstraint("company_id", "order_number", name="uq_dist_order_number"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    source_warehouse_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    destination_branch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    order_number: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=DistributionStatus.REQUESTED
    )
    requested_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    items: Mapped[list["DistributionItem"]] = relationship(
        back_populates="distribution_order", cascade="all, delete-orphan"
    )
    shipments: Mapped[list["Shipment"]] = relationship(back_populates="distribution_order")


class DistributionItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Item requested and allocated for branch replenishment."""

    __tablename__ = "distribution_items"

    distribution_order_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("distribution_orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("batches.id", ondelete="RESTRICT"), nullable=True
    )
    quantity_requested: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    quantity_dispatched: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    quantity_delivered: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )

    distribution_order: Mapped["DistributionOrder"] = relationship(back_populates="items")


class Shipment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Tracked logistics shipment dispatching a distribution order to a branch."""

    __tablename__ = "shipments"
    __table_args__ = (
        UniqueConstraint("company_id", "tracking_number", name="uq_shipments_tracking_number"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    distribution_order_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("distribution_orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    tracking_number: Mapped[str] = mapped_column(String(64), nullable=False)
    carrier_name: Mapped[str] = mapped_column(String(120), nullable=False)
    driver_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    vehicle_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cold_chain_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="IN_TRANSIT")
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    distribution_order: Mapped["DistributionOrder"] = relationship(back_populates="shipments")
    delivery: Mapped["Delivery | None"] = relationship(back_populates="shipment", uselist=False)


class Delivery(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Proof of delivery (POD) confirmation for a logistics shipment."""

    __tablename__ = "deliveries"

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    shipment_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("shipments.id", ondelete="RESTRICT"), nullable=False, unique=True
    )
    received_by_name: Mapped[str] = mapped_column(String(150), nullable=False)
    received_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    pod_document_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    delivered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    condition_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    shipment: Mapped["Shipment"] = relationship(back_populates="delivery")
