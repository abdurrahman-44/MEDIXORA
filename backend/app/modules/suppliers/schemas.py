"""Pydantic schemas for Supplier Management & Compliance Verifications."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.suppliers import (
    SupplierType,
    SupplierVerificationStatus,
    VerificationOutcome,
    VerificationType,
)


class SupplierVerificationCreate(BaseModel):
    verification_type: VerificationType
    certificate_number: str | None = Field(default=None, max_length=120)
    issuing_authority: str | None = Field(default=None, max_length=200)
    outcome: VerificationOutcome
    expires_at: date | None = None
    document_key: str | None = Field(default=None, max_length=255)
    findings: str | None = None


class SupplierVerificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    supplier_id: UUID
    verification_type: str
    certificate_number: str | None
    issuing_authority: str | None
    outcome: str
    verified_by_user_id: UUID | None
    verified_at: datetime
    expires_at: date | None
    document_key: str | None
    findings: str | None
    created_at: datetime


class SupplierCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=200)
    legal_name: str = Field(min_length=2, max_length=250)
    supplier_type: SupplierType = SupplierType.RAW_MATERIAL
    tax_id: str | None = Field(default=None, max_length=100)
    license_number: str | None = Field(default=None, max_length=100)
    contact_name: str | None = Field(default=None, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    payment_terms_days: int = Field(default=30, ge=0, le=365)
    currency_code: str = Field(default="USD", min_length=3, max_length=3)
    notes: str | None = None


class SupplierUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    legal_name: str | None = Field(default=None, min_length=2, max_length=250)
    supplier_type: SupplierType | None = None
    tax_id: str | None = Field(default=None, max_length=100)
    license_number: str | None = Field(default=None, max_length=100)
    contact_name: str | None = Field(default=None, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    payment_terms_days: int | None = Field(default=None, ge=0, le=365)
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    rating_score: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("5"))
    is_active: bool | None = None
    notes: str | None = None


class SupplierStatusTransition(BaseModel):
    verification_status: SupplierVerificationStatus
    reason: str = Field(min_length=5, max_length=500)


class SupplierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    company_id: UUID
    code: str
    name: str
    legal_name: str
    supplier_type: str
    tax_id: str | None
    license_number: str | None
    contact_name: str | None
    email: str | None
    phone: str | None
    address: str | None
    city: str | None
    country: str | None
    payment_terms_days: int
    currency_code: str
    verification_status: str
    rating_score: Decimal | None
    is_active: bool
    notes: str | None
    verifications: list[SupplierVerificationOut]
    created_at: datetime
    updated_at: datetime
