"""Idempotent development demonstration seed script for Phase 2 (Organization, RBAC & Users).

SAFETY:
- Refuses to execute when APP_ENV=production.
- Uses 100% fictional company, location, and employee demonstration data.
- Contains zero real patient or clinical records.
"""

import asyncio
import os
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.auth import (
    Permission,
    Role,
    RolePermission,
    RoleScopeLevel,
    User,
    UserRole,
)
from app.models.organization import (
    Branch,
    BranchType,
    Company,
    Department,
    Employee,
    EmploymentStatus,
    Warehouse,
    WarehouseType,
)
from app.models.system import SystemSetting
from app.modules.auth.permissions import ALL_PERMISSION_CODES, PERMISSION_CATALOG

DEFAULT_DEV_PASSWORD = os.environ.get("MEDIXORA_DEMO_PASSWORD", "MedixoraDemo!2026")

ROLE_BLUEPRINTS: list[tuple[str, str, RoleScopeLevel, list[str]]] = [
    (
        "SUPER_ADMIN",
        "Super Administrator",
        RoleScopeLevel.COMPANY,
        sorted(ALL_PERMISSION_CODES),
    ),
    (
        "ENTERPRISE_ADMIN",
        "Enterprise Administrator",
        RoleScopeLevel.COMPANY,
        [
            "enterprise:company:read",
            "enterprise:company:write",
            "enterprise:branch:read",
            "enterprise:branch:write",
            "enterprise:warehouse:read",
            "enterprise:warehouse:write",
            "enterprise:department:read",
            "enterprise:department:write",
            "enterprise:employee:read",
            "enterprise:employee:write",
            "enterprise:user:read",
            "enterprise:user:write",
            "enterprise:role:read",
            "enterprise:role:write",
            "audit:log:read",
            "reports:export:read",
        ],
    ),
    (
        "MANUFACTURING_MGR",
        "Manufacturing Manager",
        RoleScopeLevel.BRANCH,
        [
            "enterprise:branch:read",
            "enterprise:warehouse:read",
            "products:catalog:read",
            "inventory:stock:read",
            "manufacturing:formulation:read",
            "manufacturing:formulation:write",
            "manufacturing:order:read",
            "manufacturing:order:write",
            "quality:inspection:read",
        ],
    ),
    (
        "QA_RELEASE_OFFICER",
        "Quality Assurance Release Officer",
        RoleScopeLevel.COMPANY,
        [
            "enterprise:branch:read",
            "enterprise:warehouse:read",
            "products:catalog:read",
            "inventory:stock:read",
            "manufacturing:order:read",
            "quality:inspection:read",
            "quality:inspection:write",
            "quality:batch:release",
            "quality:recall:manage",
            "audit:log:read",
        ],
    ),
    (
        "WAREHOUSE_MGR",
        "Warehouse Manager",
        RoleScopeLevel.WAREHOUSE,
        [
            "enterprise:warehouse:read",
            "enterprise:warehouse:write",
            "products:catalog:read",
            "inventory:stock:read",
            "inventory:stock:adjust",
            "warehouse:transfer:read",
            "warehouse:transfer:write",
            "distribution:shipment:read",
            "distribution:shipment:write",
        ],
    ),
    (
        "PROCUREMENT_MGR",
        "Procurement Manager",
        RoleScopeLevel.COMPANY,
        [
            "enterprise:branch:read",
            "enterprise:warehouse:read",
            "products:catalog:read",
            "products:catalog:write",
            "inventory:stock:read",
            "procurement:supplier:read",
            "procurement:supplier:write",
            "procurement:order:read",
            "procurement:order:write",
            "procurement:order:approve",
        ],
    ),
    (
        "BRANCH_PHARMACIST",
        "Branch Lead Pharmacist",
        RoleScopeLevel.BRANCH,
        [
            "enterprise:branch:read",
            "products:catalog:read",
            "inventory:stock:read",
            "pos:sale:read",
            "pos:sale:create",
            "pos:sale:refund",
            "prescription:record:read",
            "prescription:record:dispense",
        ],
    ),
    (
        "FINANCE_CONTROLLER",
        "Finance Controller",
        RoleScopeLevel.COMPANY,
        [
            "enterprise:company:read",
            "enterprise:branch:read",
            "procurement:order:read",
            "pos:sale:read",
            "finance:ledger:read",
            "finance:ledger:write",
            "reports:export:read",
            "audit:log:read",
        ],
    ),
    (
        "HR_MANAGER",
        "Human Resources Manager",
        RoleScopeLevel.COMPANY,
        [
            "enterprise:branch:read",
            "enterprise:department:read",
            "enterprise:department:write",
            "enterprise:employee:read",
            "enterprise:employee:write",
            "hr:records:read",
            "hr:records:write",
        ],
    ),
]


async def seed_phase2_demo_data(session: AsyncSession) -> dict[str, int]:
    """Idempotently seed fictional enterprise organization, RBAC, 52 employees, and demo users."""
    settings = get_settings()
    if settings.app_env == "production":
        raise RuntimeError("Refusing to seed demonstration data in production environment.")

    # 1. Permissions
    perm_map: dict[str, Permission] = {}
    existing_perms = (await session.execute(select(Permission))).scalars().all()
    for p in existing_perms:
        perm_map[p.code] = p

    for pdef in PERMISSION_CATALOG:
        if pdef.code not in perm_map:
            perm = Permission(
                code=pdef.code,
                module=pdef.module,
                resource=pdef.resource,
                action=pdef.action,
                description=pdef.description,
            )
            session.add(perm)
            perm_map[pdef.code] = perm
    await session.flush()

    # 2. Fictional Company
    company = (
        await session.execute(select(Company).where(Company.code == "MEDX-DEMO"))
    ).scalar_one_or_none()
    if company is None:
        company = Company(
            code="MEDX-DEMO",
            name="Medixora Pharma Enterprise [DEMO]",
            legal_name="Medixora Pharmaceutical Industries Ltd. (Demonstration Entity)",
            registration_number="DEMO-REG-2026-0001",
            tax_id="DEMO-TAX-904821",
            email="contact@medixora-demo.example",
            phone="+1-555-0100",
            address="100 Innovation Parkway, BioScience District, Metropolis",
            currency_code="USD",
            timezone="UTC",
        )
        session.add(company)
        await session.flush()

    # 3. Branches: 1 Head Office + 1 Manufacturing Facility + 5 Pharmacy Branches
    branch_specs = [
        ("HQ-001", "Medixora Global Headquarters [DEMO]", BranchType.HEAD_OFFICE, "LIC-HQ-001", "Metropolis"),
        ("MFG-001", "Medixora Bio-Manufacturing Plant [DEMO]", BranchType.MANUFACTURING, "GMP-MFG-001", "Industrial Park"),
        ("PH-001", "Medixora Pharmacy — Central Plaza [DEMO]", BranchType.PHARMACY, "PHARM-LIC-101", "Metropolis"),
        ("PH-002", "Medixora Pharmacy — Northgate Medical [DEMO]", BranchType.PHARMACY, "PHARM-LIC-102", "Northgate"),
        ("PH-003", "Medixora Pharmacy — Riverside Health [DEMO]", BranchType.PHARMACY, "PHARM-LIC-103", "Riverside"),
        ("PH-004", "Medixora Pharmacy — Eastview Care [DEMO]", BranchType.PHARMACY, "PHARM-LIC-104", "Eastview"),
        ("PH-005", "Medixora Pharmacy — Metro Clinic [DEMO]", BranchType.PHARMACY, "PHARM-LIC-105", "Midtown"),
    ]
    branches: dict[str, Branch] = {}
    for code, name, btype, lic, city in branch_specs:
        branch = (
            await session.execute(
                select(Branch).where(Branch.company_id == company.id, Branch.code == code)
            )
        ).scalar_one_or_none()
        if branch is None:
            branch = Branch(
                company_id=company.id,
                code=code,
                name=name,
                branch_type=btype.value,
                license_number=lic,
                email=f"{code.lower()}@medixora-demo.example",
                city=city,
                country="DemoLand",
            )
            session.add(branch)
        branches[code] = branch
    await session.flush()

    # 4. Warehouses: 3 Warehouses (Raw Material, Finished Goods, Cold Chain)
    warehouse_specs = [
        ("WH-RAW-01", "Central Raw Material Warehouse [DEMO]", "MFG-001", WarehouseType.RAW_MATERIAL, True, Decimal("15.00"), Decimal("25.00")),
        ("WH-FG-01", "Central Finished Goods Distribution Hub [DEMO]", "HQ-001", WarehouseType.FINISHED_GOODS, True, Decimal("15.00"), Decimal("25.00")),
        ("WH-CLD-01", "Cold-Chain Biologics Warehouse [DEMO]", "HQ-001", WarehouseType.COLD_CHAIN, True, Decimal("2.00"), Decimal("8.00")),
    ]
    warehouses: dict[str, Warehouse] = {}
    for code, name, bcode, wtype, temp_ctrl, min_t, max_t in warehouse_specs:
        wh = (
            await session.execute(
                select(Warehouse).where(Warehouse.company_id == company.id, Warehouse.code == code)
            )
        ).scalar_one_or_none()
        if wh is None:
            wh = Warehouse(
                company_id=company.id,
                branch_id=branches[bcode].id,
                code=code,
                name=name,
                warehouse_type=wtype.value,
                temperature_controlled=temp_ctrl,
                min_temp_c=min_t,
                max_temp_c=max_t,
            )
            session.add(wh)
        warehouses[code] = wh
    await session.flush()

    # 5. Departments (8 enterprise departments)
    dept_specs = [
        ("EXEC", "Executive Administration", "HQ-001"),
        ("MFG", "Manufacturing Operations", "MFG-001"),
        ("QAQC", "Quality Assurance & Quality Control", "MFG-001"),
        ("WHLG", "Warehouse & Distribution Logistics", "HQ-001"),
        ("PROC", "Procurement & Supplier Management", "HQ-001"),
        ("PHRM", "Retail Pharmacy Operations", "PH-001"),
        ("FIN", "Finance & Accounting", "HQ-001"),
        ("HR", "Human Resources", "HQ-001"),
    ]
    departments: dict[str, Department] = {}
    for code, name, bcode in dept_specs:
        dept = (
            await session.execute(
                select(Department).where(
                    Department.company_id == company.id, Department.code == code
                )
            )
        ).scalar_one_or_none()
        if dept is None:
            dept = Department(
                company_id=company.id,
                branch_id=branches[bcode].id,
                code=code,
                name=name,
                description=f"[DEMO] {name} department",
            )
            session.add(dept)
        departments[code] = dept
    await session.flush()

    # 6. 52 Simulated Fictional Employees distributed across HQ, Plant, 3 Warehouses, 5 Pharmacies
    first_names = [
        "Elena", "Marcus", "Priya", "Tariq", "Hannah", "Lucas", "Nadia", "Kenji",
        "Sofia", "Omar", "Clara", "Devon", "Amina", "Mateo", "Yuki", "Liam",
    ]
    last_names = [
        "Vance", "Patel", "Alvarez", "Chen", "Kowalski", "Okafor", "Lindqvist", "Haddad",
        "Moreau", "Sato", "Bauer", "Costa", "Sterling",
    ]
    roster_plan: list[tuple[str, str, str | None, str, int]] = [
        # (dept_code, branch_code, warehouse_code, job_title, count)
        ("EXEC", "HQ-001", None, "Enterprise Operations Lead", 4),
        ("MFG", "MFG-001", None, "Production Process Specialist", 10),
        ("QAQC", "MFG-001", None, "Quality Control Analyst", 7),
        ("WHLG", "MFG-001", "WH-RAW-01", "Raw Material Store Officer", 4),
        ("WHLG", "HQ-001", "WH-FG-01", "Distribution Warehouse Specialist", 5),
        ("WHLG", "HQ-001", "WH-CLD-01", "Cold-Chain Logistics Officer", 3),
        ("PROC", "HQ-001", None, "Procurement Specialist", 4),
        ("FIN", "HQ-001", None, "Enterprise Accountant", 4),
        ("HR", "HQ-001", None, "HR Coordinator", 3),
        ("PHRM", "PH-001", None, "Licensed Pharmacist", 2),
        ("PHRM", "PH-002", None, "Licensed Pharmacist", 2),
        ("PHRM", "PH-003", None, "Licensed Pharmacist", 2),
        ("PHRM", "PH-004", None, "Licensed Pharmacist", 1),
        ("PHRM", "PH-005", None, "Licensed Pharmacist", 1),
    ]
    emp_index = 1
    base_hire = date(2023, 1, 15)
    for dept_code, bcode, wh_code, title, count in roster_plan:
        for _ in range(count):
            emp_code = f"EMP-{emp_index:04d}"
            existing_emp = (
                await session.execute(
                    select(Employee).where(
                        Employee.company_id == company.id,
                        Employee.employee_code == emp_code,
                    )
                )
            ).scalar_one_or_none()
            if existing_emp is None:
                fname = first_names[(emp_index - 1) % len(first_names)]
                lname = last_names[(emp_index - 1) % len(last_names)]
                session.add(
                    Employee(
                        company_id=company.id,
                        branch_id=branches[bcode].id,
                        warehouse_id=warehouses[wh_code].id if wh_code else None,
                        department_id=departments[dept_code].id,
                        employee_code=emp_code,
                        first_name=fname,
                        last_name=lname,
                        email=f"{fname.lower()}.{lname.lower()}.{emp_index}@medixora-demo.example",
                        phone=f"+1-555-01{emp_index:02d}",
                        job_title=title,
                        employment_status=EmploymentStatus.ACTIVE.value,
                        hire_date=base_hire + timedelta(days=emp_index * 11),
                    )
                )
            emp_index += 1
    await session.flush()

    # 7. Roles & Permissions
    roles: dict[str, Role] = {}
    for rcode, rname, scope_lvl, perm_codes in ROLE_BLUEPRINTS:
        role = (
            await session.execute(
                select(Role).where(Role.company_id == company.id, Role.code == rcode)
            )
        ).scalar_one_or_none()
        if role is None:
            role = Role(
                company_id=company.id,
                code=rcode,
                name=rname,
                description=f"[DEMO] Standard {rname} role",
                scope_level=scope_lvl.value,
                is_system_role=True,
            )
            session.add(role)
            await session.flush()
            for pcode in perm_codes:
                session.add(RolePermission(role_id=role.id, permission_id=perm_map[pcode].id))
        roles[rcode] = role
    await session.flush()

    # 8. Development-only Demo User Accounts (with scoped roles)
    demo_users = [
        # (email, username, full_name, role_code, branch_code, warehouse_code, is_superuser)
        ("admin@medixora-demo.example", "admin", "Elena Vance (Demo Admin)", "SUPER_ADMIN", "HQ-001", None, True),
        ("qa.lead@medixora-demo.example", "qalead", "Priya Alvarez (Demo QA Officer)", "QA_RELEASE_OFFICER", "MFG-001", None, False),
        ("mfg.mgr@medixora-demo.example", "mfgmgr", "Marcus Patel (Demo Mfg Manager)", "MANUFACTURING_MGR", "MFG-001", None, False),
        ("wh.fg@medixora-demo.example", "whfg", "Tariq Chen (Demo WH-FG Manager)", "WAREHOUSE_MGR", "HQ-001", "WH-FG-01", False),
        ("pharm.ph001@medixora-demo.example", "pharm01", "Nadia Lindqvist (Demo PH-001 Pharmacist)", "BRANCH_PHARMACIST", "PH-001", None, False),
        ("finance@medixora-demo.example", "finance", "Omar Moreau (Demo Finance Controller)", "FINANCE_CONTROLLER", "HQ-001", None, False),
    ]
    pw_hash = hash_password(DEFAULT_DEV_PASSWORD)
    for email, username, full_name, rcode, bcode, wh_code, is_super in demo_users:
        user = (
            await session.execute(select(User).where(User.email == email))
        ).scalar_one_or_none()
        if user is None:
            user = User(
                company_id=company.id,
                email=email,
                username=username,
                full_name=full_name,
                password_hash=pw_hash,
                is_active=True,
                is_superuser=is_super,
                must_change_password=False,
                default_branch_id=branches[bcode].id if bcode else None,
                default_warehouse_id=warehouses[wh_code].id if wh_code else None,
            )
            session.add(user)
            await session.flush()

            role = roles[rcode]
            scoped_branch = branches[bcode].id if role.scope_level == RoleScopeLevel.BRANCH.value and bcode else None
            scoped_wh = warehouses[wh_code].id if role.scope_level == RoleScopeLevel.WAREHOUSE.value and wh_code else None
            session.add(
                UserRole(
                    user_id=user.id,
                    role_id=role.id,
                    branch_id=scoped_branch,
                    warehouse_id=scoped_wh,
                )
            )

    # 9. Baseline System Settings
    baseline_settings = [
        ("enterprise.demo_mode", "system", {"enabled": True, "label": "DEMONSTRATION DATA"}, "Marks seeded dataset as demonstration data", True),
        ("inventory.fefo_enforced", "inventory", {"enabled": True}, "Require First-Expired-First-Out allocation across transfers and POS", False),
        ("quality.auto_release_disabled", "quality", {"enabled": True}, "Block newly manufactured or received batches from sale until QA release", False),
        ("finance.decimal_precision", "finance", {"scale": 4, "currency": "USD"}, "Double-entry ledger decimal scale", False),
    ]
    for key, cat, val, desc, is_pub in baseline_settings:
        existing_set = (
            await session.execute(
                select(SystemSetting).where(
                    SystemSetting.company_id == company.id,
                    SystemSetting.setting_key == key,
                )
            )
        ).scalar_one_or_none()
        if existing_set is None:
            session.add(
                SystemSetting(
                    company_id=company.id,
                    setting_key=key,
                    category=cat,
                    value_json=val,
                    description=desc,
                    is_public=is_pub,
                )
            )

    await session.commit()
    return {
        "permissions": len(perm_map),
        "branches": len(branches),
        "warehouses": len(warehouses),
        "departments": len(departments),
        "employees": emp_index - 1,
        "roles": len(roles),
        "demo_users": len(demo_users),
    }


async def _main() -> None:
    async with AsyncSessionLocal() as session:
        summary = await seed_phase2_demo_data(session)
        print("MEDIXORA Phase 2 Demo Seed Complete:", summary)


if __name__ == "__main__":
    asyncio.run(_main())
