"""Module 01 — Enterprise Administration REST APIs with RBAC and scope isolation."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db_session
from app.core.exceptions import ConflictError, DomainValidationError, ForbiddenError, NotFoundError
from app.core.pagination import PaginatedResponse
from app.core.security import hash_password
from app.models.auth import Permission, Role, RolePermission, User, UserRole
from app.models.organization import Branch, Company, Department, Employee, Warehouse
from app.models.system import SystemSetting
from app.modules.audit.service import record_audit
from app.modules.auth.dependencies import (
    CurrentUserContext,
    assert_branch_access,
    assert_warehouse_access,
    require_permissions,
)
from app.modules.enterprise.schemas import (
    BranchCreate,
    BranchOut,
    BranchUpdate,
    CompanyOut,
    CompanyUpdate,
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
    EmployeeCreate,
    EmployeeOut,
    EmployeeUpdate,
    PermissionOut,
    RoleAssignmentIn,
    RoleAssignmentOut,
    RoleCreate,
    RoleOut,
    RoleUpdate,
    SystemSettingOut,
    SystemSettingUpsert,
    UserCreate,
    UserOut,
    UserUpdate,
    WarehouseCreate,
    WarehouseOut,
    WarehouseUpdate,
)

companies_router = APIRouter(prefix="/companies", tags=["Enterprise — Companies"])
branches_router = APIRouter(prefix="/branches", tags=["Enterprise — Branches"])
warehouses_router = APIRouter(prefix="/warehouses", tags=["Enterprise — Warehouses"])
departments_router = APIRouter(prefix="/departments", tags=["Enterprise — Departments"])
employees_router = APIRouter(prefix="/employees", tags=["Enterprise — Employees"])
roles_router = APIRouter(prefix="/roles", tags=["Enterprise — Roles & Permissions"])
users_router = APIRouter(prefix="/users", tags=["Enterprise — Users"])


# =============================================================================
# COMPANIES & SYSTEM SETTINGS
# =============================================================================
@companies_router.get("/current", response_model=CompanyOut)
async def get_current_company(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:company:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CompanyOut:
    company = (
        await session.execute(
            select(Company).where(Company.id == ctx.company_id, Company.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if company is None:
        raise NotFoundError("Company record not found.")
    return CompanyOut.model_validate(company)


@companies_router.patch("/current", response_model=CompanyOut)
async def update_current_company(
    payload: CompanyUpdate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:company:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CompanyOut:
    if not ctx.has_company_scope:
        raise ForbiddenError("Company-level scope is required to modify company settings.")
    company = (
        await session.execute(
            select(Company).where(Company.id == ctx.company_id, Company.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if company is None:
        raise NotFoundError("Company record not found.")

    updates = payload.model_dump(exclude_unset=True)
    before = {k: getattr(company, k) for k in updates}
    for field, value in updates.items():
        setattr(company, field, value)

    await record_audit(
        session,
        action="UPDATE",
        entity_type="company",
        entity_id=company.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data=before,
        after_data=updates,
        request=request,
    )
    await session.commit()
    await session.refresh(company)
    return CompanyOut.model_validate(company)


@companies_router.get("/settings", response_model=list[SystemSettingOut])
async def list_company_settings(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:company:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    category: str | None = Query(default=None, max_length=64),
) -> list[SystemSettingOut]:
    filters = [
        or_(SystemSetting.company_id == ctx.company_id, SystemSetting.company_id.is_(None))
    ]
    if category:
        filters.append(SystemSetting.category == category)
    rows = (
        await session.execute(
            select(SystemSetting).where(*filters).order_by(SystemSetting.setting_key.asc())
        )
    ).scalars().all()
    return [SystemSettingOut.model_validate(row) for row in rows]


@companies_router.put("/settings/{setting_key}", response_model=SystemSettingOut)
async def upsert_company_setting(
    setting_key: str,
    payload: SystemSettingUpsert,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:company:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SystemSettingOut:
    if not ctx.has_company_scope:
        raise ForbiddenError("Company-level scope is required to update system settings.")

    existing = (
        await session.execute(
            select(SystemSetting).where(
                SystemSetting.company_id == ctx.company_id,
                SystemSetting.setting_key == setting_key,
            )
        )
    ).scalar_one_or_none()

    if existing is None:
        setting = SystemSetting(
            company_id=ctx.company_id,
            setting_key=setting_key,
            category=payload.category,
            value_json=payload.value_json,
            description=payload.description,
            is_public=payload.is_public,
        )
        session.add(setting)
        await session.flush()
        before = None
        action = "CREATE"
    else:
        before = {
            "category": existing.category,
            "value_json": existing.value_json,
            "is_public": existing.is_public,
        }
        existing.category = payload.category
        existing.value_json = payload.value_json
        existing.description = payload.description
        existing.is_public = payload.is_public
        setting = existing
        action = "UPDATE"

    await record_audit(
        session,
        action=action,
        entity_type="system_setting",
        entity_id=setting.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data=before,
        after_data={"setting_key": setting_key, "value_json": payload.value_json},
        request=request,
    )
    await session.commit()
    await session.refresh(setting)
    return SystemSettingOut.model_validate(setting)


# =============================================================================
# BRANCHES (Branch-Level Isolation Enforced)
# =============================================================================
@branches_router.get("", response_model=list[BranchOut])
async def list_branches(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:branch:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    branch_type: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
) -> list[BranchOut]:
    filters = [Branch.company_id == ctx.company_id, Branch.deleted_at.is_(None)]
    if not ctx.has_company_scope:
        if not ctx.allowed_branch_ids:
            return []
        filters.append(Branch.id.in_(ctx.allowed_branch_ids))
    if branch_type:
        filters.append(Branch.branch_type == branch_type.upper())
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(or_(Branch.name.ilike(pattern), Branch.code.ilike(pattern)))

    rows = (
        await session.execute(select(Branch).where(*filters).order_by(Branch.code.asc()))
    ).scalars().all()
    return [BranchOut.model_validate(r) for r in rows]


@branches_router.post("", response_model=BranchOut, status_code=status.HTTP_201_CREATED)
async def create_branch(
    payload: BranchCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:branch:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> BranchOut:
    if not ctx.has_company_scope:
        raise ForbiddenError("Company-level scope is required to create branches.")
    code = payload.code.strip().upper()
    dup = (
        await session.execute(
            select(Branch.id).where(Branch.company_id == ctx.company_id, Branch.code == code)
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"Branch code '{code}' already exists.")

    branch = Branch(
        company_id=ctx.company_id,
        code=code,
        name=payload.name.strip(),
        branch_type=payload.branch_type.value,
        license_number=payload.license_number,
        email=str(payload.email) if payload.email else None,
        phone=payload.phone,
        address=payload.address,
        city=payload.city,
        country=payload.country,
    )
    session.add(branch)
    await session.flush()

    await record_audit(
        session,
        action="CREATE",
        entity_type="branch",
        entity_id=branch.id,
        company_id=ctx.company_id,
        branch_id=branch.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"code": branch.code, "name": branch.name, "branch_type": branch.branch_type},
        request=request,
    )
    await session.commit()
    await session.refresh(branch)
    return BranchOut.model_validate(branch)


@branches_router.get("/{branch_id}", response_model=BranchOut)
async def get_branch(
    branch_id: UUID,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:branch:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> BranchOut:
    assert_branch_access(ctx, branch_id)
    branch = (
        await session.execute(
            select(Branch).where(
                Branch.id == branch_id,
                Branch.company_id == ctx.company_id,
                Branch.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if branch is None:
        raise NotFoundError("Branch not found.")
    return BranchOut.model_validate(branch)


@branches_router.patch("/{branch_id}", response_model=BranchOut)
async def update_branch(
    branch_id: UUID,
    payload: BranchUpdate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:branch:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> BranchOut:
    assert_branch_access(ctx, branch_id)
    branch = (
        await session.execute(
            select(Branch).where(
                Branch.id == branch_id,
                Branch.company_id == ctx.company_id,
                Branch.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if branch is None:
        raise NotFoundError("Branch not found.")

    updates = payload.model_dump(exclude_unset=True)
    if "branch_type" in updates and updates["branch_type"] is not None:
        updates["branch_type"] = updates["branch_type"].value
    before = {k: getattr(branch, k) for k in updates}
    for field, value in updates.items():
        setattr(branch, field, value)

    await record_audit(
        session,
        action="UPDATE",
        entity_type="branch",
        entity_id=branch.id,
        company_id=ctx.company_id,
        branch_id=branch.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data=before,
        after_data=updates,
        request=request,
    )
    await session.commit()
    await session.refresh(branch)
    return BranchOut.model_validate(branch)


@branches_router.delete("/{branch_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_branch(
    branch_id: UUID,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:branch:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    if not ctx.has_company_scope:
        raise ForbiddenError("Company-level scope is required to archive branches.")
    branch = (
        await session.execute(
            select(Branch).where(
                Branch.id == branch_id,
                Branch.company_id == ctx.company_id,
                Branch.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if branch is None:
        raise NotFoundError("Branch not found.")

    branch.deleted_at = datetime.now(UTC)
    branch.is_active = False
    await record_audit(
        session,
        action="DELETE",
        entity_type="branch",
        entity_id=branch.id,
        company_id=ctx.company_id,
        branch_id=branch.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data={"code": branch.code, "is_active": True},
        after_data={"is_active": False},
        request=request,
    )
    await session.commit()


# =============================================================================
# WAREHOUSES (Warehouse-Level Isolation Enforced)
# =============================================================================
@warehouses_router.get("", response_model=list[WarehouseOut])
async def list_warehouses(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:warehouse:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    warehouse_type: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
) -> list[WarehouseOut]:
    filters = [Warehouse.company_id == ctx.company_id, Warehouse.deleted_at.is_(None)]
    if not ctx.has_company_scope:
        if not ctx.allowed_warehouse_ids:
            return []
        filters.append(Warehouse.id.in_(ctx.allowed_warehouse_ids))
    if warehouse_type:
        filters.append(Warehouse.warehouse_type == warehouse_type.upper())
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(or_(Warehouse.name.ilike(pattern), Warehouse.code.ilike(pattern)))

    rows = (
        await session.execute(select(Warehouse).where(*filters).order_by(Warehouse.code.asc()))
    ).scalars().all()
    return [WarehouseOut.model_validate(r) for r in rows]


@warehouses_router.post("", response_model=WarehouseOut, status_code=status.HTTP_201_CREATED)
async def create_warehouse(
    payload: WarehouseCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:warehouse:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WarehouseOut:
    if not ctx.has_company_scope:
        raise ForbiddenError("Company-level scope is required to create warehouses.")
    if (
        payload.min_temp_c is not None
        and payload.max_temp_c is not None
        and payload.min_temp_c > payload.max_temp_c
    ):
        raise DomainValidationError("Minimum temperature cannot exceed maximum temperature.")

    code = payload.code.strip().upper()
    dup = (
        await session.execute(
            select(Warehouse.id).where(
                Warehouse.company_id == ctx.company_id, Warehouse.code == code
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"Warehouse code '{code}' already exists.")

    warehouse = Warehouse(
        company_id=ctx.company_id,
        branch_id=payload.branch_id,
        code=code,
        name=payload.name.strip(),
        warehouse_type=payload.warehouse_type.value,
        temperature_controlled=payload.temperature_controlled,
        min_temp_c=payload.min_temp_c,
        max_temp_c=payload.max_temp_c,
        address=payload.address,
    )
    session.add(warehouse)
    await session.flush()

    await record_audit(
        session,
        action="CREATE",
        entity_type="warehouse",
        entity_id=warehouse.id,
        company_id=ctx.company_id,
        warehouse_id=warehouse.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={
            "code": warehouse.code,
            "name": warehouse.name,
            "warehouse_type": warehouse.warehouse_type,
        },
        request=request,
    )
    await session.commit()
    await session.refresh(warehouse)
    return WarehouseOut.model_validate(warehouse)


@warehouses_router.get("/{warehouse_id}", response_model=WarehouseOut)
async def get_warehouse(
    warehouse_id: UUID,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:warehouse:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WarehouseOut:
    assert_warehouse_access(ctx, warehouse_id)
    warehouse = (
        await session.execute(
            select(Warehouse).where(
                Warehouse.id == warehouse_id,
                Warehouse.company_id == ctx.company_id,
                Warehouse.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if warehouse is None:
        raise NotFoundError("Warehouse not found.")
    return WarehouseOut.model_validate(warehouse)


@warehouses_router.patch("/{warehouse_id}", response_model=WarehouseOut)
async def update_warehouse(
    warehouse_id: UUID,
    payload: WarehouseUpdate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:warehouse:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WarehouseOut:
    assert_warehouse_access(ctx, warehouse_id)
    warehouse = (
        await session.execute(
            select(Warehouse).where(
                Warehouse.id == warehouse_id,
                Warehouse.company_id == ctx.company_id,
                Warehouse.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if warehouse is None:
        raise NotFoundError("Warehouse not found.")

    updates = payload.model_dump(exclude_unset=True)
    if "warehouse_type" in updates and updates["warehouse_type"] is not None:
        updates["warehouse_type"] = updates["warehouse_type"].value
    before = {k: getattr(warehouse, k) for k in updates}
    for field, value in updates.items():
        setattr(warehouse, field, value)

    await record_audit(
        session,
        action="UPDATE",
        entity_type="warehouse",
        entity_id=warehouse.id,
        company_id=ctx.company_id,
        warehouse_id=warehouse.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data=before,
        after_data=updates,
        request=request,
    )
    await session.commit()
    await session.refresh(warehouse)
    return WarehouseOut.model_validate(warehouse)


@warehouses_router.delete("/{warehouse_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_warehouse(
    warehouse_id: UUID,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:warehouse:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    if not ctx.has_company_scope:
        raise ForbiddenError("Company-level scope is required to archive warehouses.")
    warehouse = (
        await session.execute(
            select(Warehouse).where(
                Warehouse.id == warehouse_id,
                Warehouse.company_id == ctx.company_id,
                Warehouse.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if warehouse is None:
        raise NotFoundError("Warehouse not found.")
    warehouse.deleted_at = datetime.now(UTC)
    warehouse.is_active = False
    await record_audit(
        session,
        action="DELETE",
        entity_type="warehouse",
        entity_id=warehouse.id,
        company_id=ctx.company_id,
        warehouse_id=warehouse.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        request=request,
    )
    await session.commit()


# =============================================================================
# DEPARTMENTS
# =============================================================================
@departments_router.get("", response_model=list[DepartmentOut])
async def list_departments(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:department:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[DepartmentOut]:
    rows = (
        await session.execute(
            select(Department)
            .where(Department.company_id == ctx.company_id, Department.deleted_at.is_(None))
            .order_by(Department.code.asc())
        )
    ).scalars().all()
    return [DepartmentOut.model_validate(r) for r in rows]


@departments_router.post("", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
async def create_department(
    payload: DepartmentCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:department:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> DepartmentOut:
    code = payload.code.strip().upper()
    dup = (
        await session.execute(
            select(Department.id).where(
                Department.company_id == ctx.company_id, Department.code == code
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"Department code '{code}' already exists.")

    dept = Department(
        company_id=ctx.company_id,
        branch_id=payload.branch_id,
        code=code,
        name=payload.name.strip(),
        description=payload.description,
    )
    session.add(dept)
    await session.flush()

    await record_audit(
        session,
        action="CREATE",
        entity_type="department",
        entity_id=dept.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"code": dept.code, "name": dept.name},
        request=request,
    )
    await session.commit()
    await session.refresh(dept)
    return DepartmentOut.model_validate(dept)


@departments_router.patch("/{department_id}", response_model=DepartmentOut)
async def update_department(
    department_id: UUID,
    payload: DepartmentUpdate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:department:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> DepartmentOut:
    dept = (
        await session.execute(
            select(Department).where(
                Department.id == department_id,
                Department.company_id == ctx.company_id,
                Department.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if dept is None:
        raise NotFoundError("Department not found.")

    updates = payload.model_dump(exclude_unset=True)
    before = {k: getattr(dept, k) for k in updates}
    for field, value in updates.items():
        setattr(dept, field, value)

    await record_audit(
        session,
        action="UPDATE",
        entity_type="department",
        entity_id=dept.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data=before,
        after_data=updates,
        request=request,
    )
    await session.commit()
    await session.refresh(dept)
    return DepartmentOut.model_validate(dept)


# =============================================================================
# EMPLOYEES
# =============================================================================
@employees_router.get("", response_model=PaginatedResponse[EmployeeOut])
async def list_employees(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:employee:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    department_id: Annotated[UUID | None, Query()] = None,
    branch_id: Annotated[UUID | None, Query()] = None,
    employment_status: Annotated[str | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
) -> PaginatedResponse[EmployeeOut]:
    filters = [Employee.company_id == ctx.company_id, Employee.deleted_at.is_(None)]
    if not ctx.has_company_scope:
        scope_clauses = []
        if ctx.allowed_branch_ids:
            scope_clauses.append(Employee.branch_id.in_(ctx.allowed_branch_ids))
        if ctx.allowed_warehouse_ids:
            scope_clauses.append(Employee.warehouse_id.in_(ctx.allowed_warehouse_ids))
        if not scope_clauses:
            return PaginatedResponse[EmployeeOut].build(
                items=[], total_items=0, page=page, page_size=page_size
            )
        filters.append(or_(*scope_clauses))

    if department_id:
        filters.append(Employee.department_id == department_id)
    if branch_id:
        assert_branch_access(ctx, branch_id)
        filters.append(Employee.branch_id == branch_id)
    if employment_status:
        filters.append(Employee.employment_status == employment_status.upper())
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                Employee.first_name.ilike(pattern),
                Employee.last_name.ilike(pattern),
                Employee.employee_code.ilike(pattern),
                Employee.email.ilike(pattern),
                Employee.job_title.ilike(pattern),
            )
        )

    total = int(
        (await session.execute(select(func.count(Employee.id)).where(*filters))).scalar_one()
    )
    rows = (
        await session.execute(
            select(Employee)
            .where(*filters)
            .order_by(Employee.employee_code.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    return PaginatedResponse[EmployeeOut].build(
        items=[EmployeeOut.model_validate(r) for r in rows],
        total_items=total,
        page=page,
        page_size=page_size,
    )


@employees_router.post("", response_model=EmployeeOut, status_code=status.HTTP_201_CREATED)
async def create_employee(
    payload: EmployeeCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:employee:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> EmployeeOut:
    if payload.branch_id:
        assert_branch_access(ctx, payload.branch_id)
    if payload.warehouse_id:
        assert_warehouse_access(ctx, payload.warehouse_id)

    code = payload.employee_code.strip().upper()
    dup = (
        await session.execute(
            select(Employee.id).where(
                Employee.company_id == ctx.company_id, Employee.employee_code == code
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"Employee code '{code}' already exists.")

    emp = Employee(
        company_id=ctx.company_id,
        branch_id=payload.branch_id,
        warehouse_id=payload.warehouse_id,
        department_id=payload.department_id,
        employee_code=code,
        first_name=payload.first_name.strip(),
        last_name=payload.last_name.strip(),
        email=str(payload.email).lower(),
        phone=payload.phone,
        job_title=payload.job_title.strip(),
        employment_status=payload.employment_status.value,
        hire_date=payload.hire_date,
    )
    session.add(emp)
    await session.flush()

    await record_audit(
        session,
        action="CREATE",
        entity_type="employee",
        entity_id=emp.id,
        company_id=ctx.company_id,
        branch_id=emp.branch_id,
        warehouse_id=emp.warehouse_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"employee_code": emp.employee_code, "email": emp.email, "job_title": emp.job_title},
        request=request,
    )
    await session.commit()
    await session.refresh(emp)
    return EmployeeOut.model_validate(emp)


@employees_router.patch("/{employee_id}", response_model=EmployeeOut)
async def update_employee(
    employee_id: UUID,
    payload: EmployeeUpdate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:employee:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> EmployeeOut:
    emp = (
        await session.execute(
            select(Employee).where(
                Employee.id == employee_id,
                Employee.company_id == ctx.company_id,
                Employee.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if emp is None:
        raise NotFoundError("Employee not found.")
    if emp.branch_id:
        assert_branch_access(ctx, emp.branch_id)

    updates = payload.model_dump(exclude_unset=True)
    if "employment_status" in updates and updates["employment_status"] is not None:
        updates["employment_status"] = updates["employment_status"].value
    before = {k: getattr(emp, k) for k in updates}
    for field, value in updates.items():
        setattr(emp, field, value)

    await record_audit(
        session,
        action="UPDATE",
        entity_type="employee",
        entity_id=emp.id,
        company_id=ctx.company_id,
        branch_id=emp.branch_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data=before,
        after_data=updates,
        request=request,
    )
    await session.commit()
    await session.refresh(emp)
    return EmployeeOut.model_validate(emp)


# =============================================================================
# ROLES & PERMISSIONS
# =============================================================================
def _serialize_role(role: Role) -> RoleOut:
    perm_codes = sorted(
        rp.permission.code for rp in role.role_permissions if rp.permission is not None
    )
    return RoleOut(
        id=role.id,
        company_id=role.company_id,
        code=role.code,
        name=role.name,
        description=role.description,
        scope_level=role.scope_level,
        is_system_role=role.is_system_role,
        is_active=role.is_active,
        permission_codes=perm_codes,
        created_at=role.created_at,
        updated_at=role.updated_at,
    )


@roles_router.get("/permissions", response_model=list[PermissionOut])
async def list_permissions(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:role:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[PermissionOut]:
    _ = ctx
    rows = (
        await session.execute(select(Permission).order_by(Permission.module, Permission.code))
    ).scalars().all()
    return [PermissionOut.model_validate(r) for r in rows]


@roles_router.get("", response_model=list[RoleOut])
async def list_roles(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:role:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[RoleOut]:
    rows = (
        await session.execute(
            select(Role)
            .where(Role.company_id == ctx.company_id, Role.deleted_at.is_(None))
            .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
            .order_by(Role.code.asc())
        )
    ).scalars().all()
    return [_serialize_role(r) for r in rows]


@roles_router.post("", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
async def create_role(
    payload: RoleCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:role:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> RoleOut:
    if not ctx.has_company_scope:
        raise ForbiddenError("Company-level scope is required to manage RBAC roles.")

    code = payload.code.strip().upper()
    dup = (
        await session.execute(
            select(Role.id).where(Role.company_id == ctx.company_id, Role.code == code)
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"Role code '{code}' already exists.")

    perms = []
    if payload.permission_codes:
        perms = (
            await session.execute(
                select(Permission).where(Permission.code.in_(payload.permission_codes))
            )
        ).scalars().all()
        found_codes = {p.code for p in perms}
        unknown = sorted(set(payload.permission_codes) - found_codes)
        if unknown:
            raise DomainValidationError(
                "Unknown permission code(s) provided.",
                details={"unknown_permissions": unknown},
            )

    role = Role(
        company_id=ctx.company_id,
        code=code,
        name=payload.name.strip(),
        description=payload.description,
        scope_level=payload.scope_level.value,
        is_system_role=False,
    )
    session.add(role)
    await session.flush()

    for perm in perms:
        session.add(RolePermission(role_id=role.id, permission_id=perm.id))

    await record_audit(
        session,
        action="CREATE",
        entity_type="role",
        entity_id=role.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"code": role.code, "permissions": sorted(payload.permission_codes)},
        request=request,
    )
    await session.commit()

    reloaded = (
        await session.execute(
            select(Role)
            .where(Role.id == role.id)
            .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
        )
    ).scalar_one()
    return _serialize_role(reloaded)


@roles_router.patch("/{role_id}", response_model=RoleOut)
async def update_role(
    role_id: UUID,
    payload: RoleUpdate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:role:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> RoleOut:
    if not ctx.has_company_scope:
        raise ForbiddenError("Company-level scope is required to modify RBAC roles.")

    role = (
        await session.execute(
            select(Role)
            .where(Role.id == role_id, Role.company_id == ctx.company_id, Role.deleted_at.is_(None))
            .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
        )
    ).scalar_one_or_none()
    if role is None:
        raise NotFoundError("Role not found.")

    before_perms = sorted(rp.permission.code for rp in role.role_permissions if rp.permission)
    if payload.name is not None:
        role.name = payload.name.strip()
    if payload.description is not None:
        role.description = payload.description
    if payload.scope_level is not None:
        role.scope_level = payload.scope_level.value
    if payload.is_active is not None:
        role.is_active = payload.is_active

    if payload.permission_codes is not None:
        perms = (
            await session.execute(
                select(Permission).where(Permission.code.in_(payload.permission_codes))
            )
        ).scalars().all()
        found_codes = {p.code for p in perms}
        unknown = sorted(set(payload.permission_codes) - found_codes)
        if unknown:
            raise DomainValidationError(
                "Unknown permission code(s) provided.",
                details={"unknown_permissions": unknown},
            )
        role.role_permissions.clear()
        await session.flush()
        for perm in perms:
            role.role_permissions.append(RolePermission(role_id=role.id, permission_id=perm.id))

    await record_audit(
        session,
        action="UPDATE",
        entity_type="role",
        entity_id=role.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data={"permissions": before_perms},
        after_data={"permissions": sorted(payload.permission_codes) if payload.permission_codes is not None else before_perms},
        request=request,
    )
    await session.commit()

    reloaded = (
        await session.execute(
            select(Role)
            .where(Role.id == role.id)
            .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
        )
    ).scalar_one()
    return _serialize_role(reloaded)


# =============================================================================
# USERS & SCOPED ROLE ASSIGNMENTS
# =============================================================================
def _serialize_user(user: User) -> UserOut:
    assignments = [
        RoleAssignmentOut(
            id=ur.id,
            role_id=ur.role_id,
            role_code=ur.role.code,
            role_name=ur.role.name,
            scope_level=ur.role.scope_level,
            branch_id=ur.branch_id,
            warehouse_id=ur.warehouse_id,
        )
        for ur in user.user_roles
        if ur.role is not None
    ]
    return UserOut(
        id=user.id,
        company_id=user.company_id,
        employee_id=user.employee_id,
        email=user.email,
        username=user.username,
        full_name=user.full_name,
        is_active=user.is_active,
        is_superuser=user.is_superuser,
        must_change_password=user.must_change_password,
        default_branch_id=user.default_branch_id,
        default_warehouse_id=user.default_warehouse_id,
        last_login_at=user.last_login_at,
        role_assignments=assignments,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


@users_router.get("", response_model=PaginatedResponse[UserOut])
async def list_users(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:user:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None, max_length=120),
) -> PaginatedResponse[UserOut]:
    filters = [User.company_id == ctx.company_id, User.deleted_at.is_(None)]
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                User.email.ilike(pattern),
                User.username.ilike(pattern),
                User.full_name.ilike(pattern),
            )
        )

    total = int((await session.execute(select(func.count(User.id)).where(*filters))).scalar_one())
    rows = (
        await session.execute(
            select(User)
            .where(*filters)
            .options(selectinload(User.user_roles).selectinload(UserRole.role))
            .order_by(User.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    return PaginatedResponse[UserOut].build(
        items=[_serialize_user(u) for u in rows],
        total_items=total,
        page=page,
        page_size=page_size,
    )


@users_router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:user:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserOut:
    if not ctx.has_company_scope:
        raise ForbiddenError("Company-level scope is required to provision user accounts.")

    email = str(payload.email).strip().lower()
    username = payload.username.strip().lower()
    dup = (
        await session.execute(
            select(User.id).where(or_(User.email == email, User.username == username))
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError("A user with this email or username already exists.")

    user = User(
        company_id=ctx.company_id,
        employee_id=payload.employee_id,
        email=email,
        username=username,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        must_change_password=payload.must_change_password,
        default_branch_id=payload.default_branch_id,
        default_warehouse_id=payload.default_warehouse_id,
    )
    session.add(user)
    await session.flush()

    for assignment in payload.role_assignments:
        role = (
            await session.execute(
                select(Role).where(
                    Role.id == assignment.role_id,
                    Role.company_id == ctx.company_id,
                    Role.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if role is None:
            raise DomainValidationError(f"Role '{assignment.role_id}' not found in company.")
        session.add(
            UserRole(
                user_id=user.id,
                role_id=role.id,
                branch_id=assignment.branch_id,
                warehouse_id=assignment.warehouse_id,
            )
        )

    await record_audit(
        session,
        action="CREATE",
        entity_type="user",
        entity_id=user.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"email": user.email, "username": user.username, "full_name": user.full_name},
        request=request,
    )
    await session.commit()

    reloaded = (
        await session.execute(
            select(User)
            .where(User.id == user.id)
            .options(selectinload(User.user_roles).selectinload(UserRole.role))
        )
    ).scalar_one()
    return _serialize_user(reloaded)


@users_router.patch("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: UUID,
    payload: UserUpdate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:user:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserOut:
    if not ctx.has_company_scope:
        raise ForbiddenError("Company-level scope is required to modify user accounts.")
    user = (
        await session.execute(
            select(User)
            .where(User.id == user_id, User.company_id == ctx.company_id, User.deleted_at.is_(None))
            .options(selectinload(User.user_roles).selectinload(UserRole.role))
        )
    ).scalar_one_or_none()
    if user is None:
        raise NotFoundError("User not found.")

    updates = payload.model_dump(exclude_unset=True)
    before = {k: getattr(user, k) for k in updates}
    for field, value in updates.items():
        setattr(user, field, value)

    await record_audit(
        session,
        action="UPDATE",
        entity_type="user",
        entity_id=user.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data=before,
        after_data=updates,
        request=request,
    )
    await session.commit()
    await session.refresh(user)
    return _serialize_user(user)


@users_router.post(
    "/{user_id}/roles",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
)
async def assign_user_role(
    user_id: UUID,
    payload: RoleAssignmentIn,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:user:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserOut:
    if not ctx.has_company_scope:
        raise ForbiddenError("Company-level scope is required to assign roles.")
    user = (
        await session.execute(
            select(User).where(
                User.id == user_id, User.company_id == ctx.company_id, User.deleted_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if user is None:
        raise NotFoundError("User not found.")

    role = (
        await session.execute(
            select(Role).where(
                Role.id == payload.role_id,
                Role.company_id == ctx.company_id,
                Role.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if role is None:
        raise NotFoundError("Role not found.")

    assignment = UserRole(
        user_id=user.id,
        role_id=role.id,
        branch_id=payload.branch_id,
        warehouse_id=payload.warehouse_id,
    )
    session.add(assignment)
    await session.flush()

    await record_audit(
        session,
        action="ROLE_ASSIGNED",
        entity_type="user_role",
        entity_id=assignment.id,
        company_id=ctx.company_id,
        branch_id=payload.branch_id,
        warehouse_id=payload.warehouse_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"user_id": user.id, "role_code": role.code},
        request=request,
    )
    await session.commit()

    reloaded = (
        await session.execute(
            select(User)
            .where(User.id == user.id)
            .options(selectinload(User.user_roles).selectinload(UserRole.role))
        )
    ).scalar_one()
    return _serialize_user(reloaded)


@users_router.delete("/{user_id}/roles/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_user_role(
    user_id: UUID,
    assignment_id: UUID,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("enterprise:user:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    if not ctx.has_company_scope:
        raise ForbiddenError("Company-level scope is required to revoke roles.")
    assignment = (
        await session.execute(
            select(UserRole)
            .join(User, User.id == UserRole.user_id)
            .where(
                UserRole.id == assignment_id,
                UserRole.user_id == user_id,
                User.company_id == ctx.company_id,
            )
        )
    ).scalar_one_or_none()
    if assignment is None:
        raise NotFoundError("Role assignment not found.")

    await session.delete(assignment)
    await record_audit(
        session,
        action="ROLE_REVOKED",
        entity_type="user_role",
        entity_id=assignment_id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data={"user_id": user_id, "role_id": assignment.role_id},
        request=request,
    )
    await session.commit()
