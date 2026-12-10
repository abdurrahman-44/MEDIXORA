"""Pydantic schemas for Module 04 — Medicine & Product Management."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.products import ProductStatus, ProductType, StorageCondition, UomType


# --- Categories ---
class ProductCategoryCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=150)
    parent_id: UUID | None = None
    description: str | None = None


class ProductCategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    parent_id: UUID | None = None
    description: str | None = None
    is_active: bool | None = None


class ProductCategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    company_id: UUID
    parent_id: UUID | None
    code: str
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# --- Units of Measure ---
class UnitOfMeasureCreate(BaseModel):
    code: str = Field(min_length=1, max_length=24)
    name: str = Field(min_length=2, max_length=100)
    uom_type: UomType = UomType.COUNT


class UnitOfMeasureOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    company_id: UUID
    code: str
    name: str
    uom_type: str
    is_active: bool
    created_at: datetime


# --- Product Units (Secondary Conversions) ---
class ProductUnitCreate(BaseModel):
    uom_id: UUID
    conversion_factor: Decimal = Field(gt=Decimal("0"))
    barcode: str | None = Field(default=None, max_length=64)
    is_purchase_unit: bool = False
    is_sales_unit: bool = True


class ProductUnitOut(BaseModel):
    id: UUID
    product_id: UUID
    uom_id: UUID
    uom_code: str
    uom_name: str
    conversion_factor: Decimal
    barcode: str | None
    is_purchase_unit: bool
    is_sales_unit: bool


# --- Products ---
class ProductCreate(BaseModel):
    category_id: UUID
    base_uom_id: UUID
    product_type: ProductType = ProductType.FINISHED_MEDICINE
    product_code: str = Field(min_length=2, max_length=40)
    sku: str = Field(min_length=2, max_length=64)
    barcode: str | None = Field(default=None, max_length=64)
    generic_name: str = Field(min_length=2, max_length=200)
    brand_name: str = Field(min_length=2, max_length=200)
    dosage_form: str | None = Field(default=None, max_length=64)
    strength_label: str | None = Field(default=None, max_length=64)
    manufacturer_name: str | None = Field(default=None, max_length=200)
    storage_condition: StorageCondition = StorageCondition.AMBIENT_15_25C
    min_storage_temp_c: Decimal | None = None
    max_storage_temp_c: Decimal | None = None
    requires_prescription: bool = False
    is_controlled_substance: bool = False
    is_batch_tracked: bool = True
    reorder_level: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    standard_cost: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    unit_sell_price: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    specifications_json: dict | None = None
    status: ProductStatus = ProductStatus.ACTIVE

    @model_validator(mode="after")
    def validate_temperature_range(self) -> "ProductCreate":
        if (
            self.min_storage_temp_c is not None
            and self.max_storage_temp_c is not None
            and self.min_storage_temp_c > self.max_storage_temp_c
        ):
            raise ValueError("min_storage_temp_c cannot exceed max_storage_temp_c")
        return self


class ProductUpdate(BaseModel):
    category_id: UUID | None = None
    product_type: ProductType | None = None
    barcode: str | None = Field(default=None, max_length=64)
    generic_name: str | None = Field(default=None, min_length=2, max_length=200)
    brand_name: str | None = Field(default=None, min_length=2, max_length=200)
    dosage_form: str | None = Field(default=None, max_length=64)
    strength_label: str | None = Field(default=None, max_length=64)
    manufacturer_name: str | None = Field(default=None, max_length=200)
    storage_condition: StorageCondition | None = None
    min_storage_temp_c: Decimal | None = None
    max_storage_temp_c: Decimal | None = None
    requires_prescription: bool | None = None
    is_controlled_substance: bool | None = None
    reorder_level: Decimal | None = Field(default=None, ge=Decimal("0"))
    standard_cost: Decimal | None = Field(default=None, ge=Decimal("0"))
    unit_sell_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    specifications_json: dict | None = None
    status: ProductStatus | None = None


class ProductOut(BaseModel):
    id: UUID
    company_id: UUID
    category_id: UUID
    category_name: str
    base_uom_id: UUID
    base_uom_code: str
    product_type: str
    product_code: str
    sku: str
    barcode: str | None
    generic_name: str
    brand_name: str
    dosage_form: str | None
    strength_label: str | None
    manufacturer_name: str | None
    storage_condition: str
    min_storage_temp_c: Decimal | None
    max_storage_temp_c: Decimal | None
    requires_prescription: bool
    is_controlled_substance: bool
    is_batch_tracked: bool
    reorder_level: Decimal
    standard_cost: Decimal
    unit_sell_price: Decimal
    specifications_json: dict | None
    status: str
    units: list[ProductUnitOut]
    created_at: datetime
    updated_at: datetime


class BarcodeLookupOut(BaseModel):
    matched_barcode: str
    matched_on: str
    conversion_factor: Decimal
    unit_uom_code: str
    product: ProductOut
