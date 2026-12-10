"""Medicine, raw material, packaging product catalog, categories, and units of measure."""

from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON, Uuid

from app.core.database import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class UomType(StrEnum):
    COUNT = "COUNT"
    WEIGHT = "WEIGHT"
    VOLUME = "VOLUME"
    PACKAGING = "PACKAGING"


class ProductType(StrEnum):
    FINISHED_MEDICINE = "FINISHED_MEDICINE"
    RAW_MATERIAL = "RAW_MATERIAL"
    PACKAGING_MATERIAL = "PACKAGING_MATERIAL"
    CONSUMABLE = "CONSUMABLE"


class StorageCondition(StrEnum):
    AMBIENT_15_25C = "AMBIENT_15_25C"
    COLD_CHAIN_2_8C = "COLD_CHAIN_2_8C"
    FROZEN_MINUS_20C = "FROZEN_MINUS_20C"
    CONTROLLED_DRY = "CONTROLLED_DRY"
    LIGHT_PROTECTED = "LIGHT_PROTECTED"


class ProductStatus(StrEnum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    DISCONTINUED = "DISCONTINUED"
    RECALLED_HOLD = "RECALLED_HOLD"


class ProductCategory(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    """Hierarchical product and therapeutic/material classification."""

    __tablename__ = "product_categories"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_product_categories_company_code"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    parent_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_categories.id", ondelete="SET NULL"), nullable=True
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class UnitOfMeasure(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    """Standardized units of measure (tablet, capsule, vial, kg, ml, box, roll)."""

    __tablename__ = "units_of_measure"
    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_units_of_measure_company_code"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(24), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    uom_type: Mapped[str] = mapped_column(String(24), nullable=False, default=UomType.COUNT)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Product(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    """Master catalog for finished medicines, APIs/raw materials, and packaging.

    Note: Stores factual product specifications and storage requirements only;
    never generates or stores autonomous clinical treatment or dosage advice.
    """

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("company_id", "product_code", name="uq_products_company_code"),
        UniqueConstraint("company_id", "sku", name="uq_products_company_sku"),
        UniqueConstraint("company_id", "barcode", name="uq_products_company_barcode"),
        CheckConstraint("reorder_level >= 0", name="products_reorder_non_negative"),
        CheckConstraint("standard_cost >= 0", name="products_standard_cost_non_negative"),
        CheckConstraint("unit_sell_price >= 0", name="products_sell_price_non_negative"),
        Index("ix_products_company_type_status", "company_id", "product_type", "status"),
        Index("ix_products_company_category", "company_id", "category_id"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    category_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_categories.id", ondelete="RESTRICT"), nullable=False
    )
    base_uom_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("units_of_measure.id", ondelete="RESTRICT"), nullable=False
    )
    product_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ProductType.FINISHED_MEDICINE
    )
    product_code: Mapped[str] = mapped_column(String(40), nullable=False)
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    barcode: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    generic_name: Mapped[str] = mapped_column(String(200), nullable=False)
    brand_name: Mapped[str] = mapped_column(String(200), nullable=False)
    dosage_form: Mapped[str | None] = mapped_column(String(64), nullable=True)
    strength_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    manufacturer_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    storage_condition: Mapped[str] = mapped_column(
        String(32), nullable=False, default=StorageCondition.AMBIENT_15_25C
    )
    min_storage_temp_c: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    max_storage_temp_c: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    requires_prescription: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_controlled_substance: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_batch_tracked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    reorder_level: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    standard_cost: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    unit_sell_price: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    specifications_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ProductStatus.ACTIVE
    )

    category: Mapped["ProductCategory"] = relationship()
    base_uom: Mapped["UnitOfMeasure"] = relationship()
    product_units: Mapped[list["ProductUnit"]] = relationship(
        back_populates="product", cascade="all, delete-orphan"
    )


class ProductUnit(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Secondary packaging/selling UoM conversions relative to a product's base_uom."""

    __tablename__ = "product_units"
    __table_args__ = (
        UniqueConstraint("product_id", "uom_id", name="uq_product_units_product_uom"),
        UniqueConstraint("company_id", "barcode", name="uq_product_units_company_barcode"),
        CheckConstraint("conversion_factor > 0", name="product_units_conversion_positive"),
    )

    company_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    uom_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("units_of_measure.id", ondelete="RESTRICT"), nullable=False
    )
    conversion_factor: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    barcode: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    is_purchase_unit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_sales_unit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    product: Mapped["Product"] = relationship(back_populates="product_units")
    uom: Mapped["UnitOfMeasure"] = relationship()
