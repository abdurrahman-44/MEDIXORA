"""Pydantic schemas for Module 01 — Enterprise Administration."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.auth import RoleScopeLevel
from app.models.organization import BranchType, EmploymentStatus, WarehouseType


# --- Company & System Settings ---
class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    legal_name: str
    registration_number: str | None
    tax_id: str | None
    email: str | None
    phone: str | None
    address: str | None
    currency_code: str
    timezone: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CompanyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    legal_name: str | None = Field(default=None, min_length=2, max_length=250)
    registration_number: str | None = Field(default=None, max_length=100)
    tax_id: str | None = Field(default=None, max_length=100)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = None
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    timezone: str | None = Field(default=None, max_length=64)


class SystemSettingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    company_id: UUID | None
    setting_key: str
    category: str
    value_json: dict
    description: str | None
    is_public: bool
    updated_at: datetime


class SystemSettingUpsert(BaseModel):
    category: str = Field(default="general", min_length=2, max_length=64)
    value_json: dict
    description: str | None = None
    is_public: bool = False


# --- Branch ---
class BranchCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=200)
    branch_type: BranchType = BranchType.PHARMACY
    license_number: str | None = Field(default=None, max_length=100)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)


class BranchUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    branch_type: BranchType | None = None
    license_number: str | None = Field(default=None, max_length=100)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = None
    city: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    is_active: bool | None = None


class BranchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    company_id: UUID
    code: str
    name: str
    branch_type: str
    license_number: str | None
    email: str | None
    phone: str | None
    address: str | None
    city: str | None
    country: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# --- Warehouse ---
class WarehouseCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=200)
    branch_id: UUID | None = None
    warehouse_type: WarehouseType = WarehouseType.FINISHED_GOODS
    temperature_controlled: bool = False
    min_temp_c: Decimal | None = None
    max_temp_c: Decimal | None = None
    address: str | None = None


class WarehouseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    branch_id: UUID | None = None
    warehouse_type: WarehouseType | None = None
    temperature_controlled: bool | None = None
    min_temp_c: Decimal | None = None
    max_temp_c: Decimal | None = None
    address: str | None = None
    is_active: bool | None = None


class WarehouseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    company_id: UUID
    branch_id: UUID | None
    code: str
    name: str
    warehouse_type: str
    temperature_controlled: bool
    min_temp_c: Decimal | None
    max_temp_c: Decimal | None
    address: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# --- Department ---
class DepartmentCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=150)
    branch_id: UUID | None = None
    description: str | None = None


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    branch_id: UUID | None = None
    description: str | None = None
    is_active: bool | None = None


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    company_id: UUID
    branch_id: UUID | None
    code: str
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# --- Employee ---
class EmployeeCreate(BaseModel):
    employee_code: str = Field(min_length=2, max_length=32)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=50)
    job_title: str = Field(min_length=2, max_length=150)
    department_id: UUID | None = None
    branch_id: UUID | None = None
    warehouse_id: UUID | None = None
    employment_status: EmploymentStatus = EmploymentStatus.ACTIVE
    hire_date: date | None = None


class EmployeeUpdate(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    job_title: str | None = Field(default=None, min_length=2, max_length=150)
    department_id: UUID | None = None
    branch_id: UUID | None = None
    warehouse_id: UUID | None = None
    employment_status: EmploymentStatus | None = None
    hire_date: date | None = None
    is_active: bool | None = None


class EmployeeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    company_id: UUID
    branch_id: UUID | None
    warehouse_id: UUID | None
    department_id: UUID | None
    employee_code: str
    first_name: str
    last_name: str
    email: str
    phone: str | None
    job_title: str
    employment_status: str
    hire_date: date | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# --- Roles & Permissions ---
class PermissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    module: str
    resource: str
    action: str
    description: str | None


class RoleCreate(BaseModel):
    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None
    scope_level: RoleScopeLevel = RoleScopeLevel.BRANCH
    permission_codes: list[str] = Field(default_factory=list)


class RoleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = None
    scope_level: RoleScopeLevel | None = None
    is_active: bool | None = None
    permission_codes: list[str] | None = None


class RoleOut(BaseModel):
    id: UUID
    company_id: UUID
    code: str
    name: str
    description: str | None
    scope_level: str
    is_system_role: bool
    is_active: bool
    permission_codes: list[str]
    created_at: datetime
    updated_at: datetime


# --- Users & Role Assignments ---
class RoleAssignmentIn(BaseModel):
    role_id: UUID
    branch_id: UUID | None = None
    warehouse_id: UUID | None = None


class RoleAssignmentOut(BaseModel):
    id: UUID
    role_id: UUID
    role_code: str
    role_name: str
    scope_level: str
    branch_id: UUID | None
    warehouse_id: UUID | None


class UserCreate(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=80)
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=10, max_length=256)
    employee_id: UUID | None = None
    default_branch_id: UUID | None = None
    default_warehouse_id: UUID | None = None
    must_change_password: bool = True
    role_assignments: list[RoleAssignmentIn] = Field(default_factory=list)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    is_active: bool | None = None
    must_change_password: bool | None = None
    default_branch_id: UUID | None = None
    default_warehouse_id: UUID | None = None


class UserOut(BaseModel):
    id: UUID
    company_id: UUID
    employee_id: UUID | None
    email: str
    username: str
    full_name: str
    is_active: bool
    is_superuser: bool
    must_change_password: bool
    default_branch_id: UUID | None
    default_warehouse_id: UUID | None
    last_login_at: datetime | None
    role_assignments: list[RoleAssignmentOut]
    created_at: datetime
    updated_at: datetime
