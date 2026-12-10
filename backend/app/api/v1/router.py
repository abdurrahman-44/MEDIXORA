"""Master /api/v1 router aggregating all 15 MEDIXORA business modules."""

from fastapi import APIRouter

from app.api.v1.health import router as health_router
from app.modules.ai.router import router as ai_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.distribution.router import distribution_router, transfers_router
from app.modules.enterprise.router import (
    branches_router,
    companies_router,
    departments_router,
    employees_router,
    roles_router,
    users_router,
    warehouses_router,
)
from app.modules.finance.router import router as finance_router
from app.modules.hr.router import router as hr_router
from app.modules.inventory.router import router as inventory_router
from app.modules.manufacturing.router import router as manufacturing_router
from app.modules.pos.router import pos_router, prescriptions_router
from app.modules.procurement.router import router as procurement_router
from app.modules.products.router import router as products_router
from app.modules.quality.router import router as quality_router
from app.modules.reports.router import notifications_router, reports_router
from app.modules.suppliers.router import router as suppliers_router

api_v1_router = APIRouter()

# Phase 1: System & Health
api_v1_router.include_router(health_router)

# Phase 2: Authentication, Enterprise Administration, RBAC & Audit
api_v1_router.include_router(auth_router)
api_v1_router.include_router(companies_router)
api_v1_router.include_router(branches_router)
api_v1_router.include_router(warehouses_router)
api_v1_router.include_router(departments_router)
api_v1_router.include_router(employees_router)
api_v1_router.include_router(roles_router)
api_v1_router.include_router(users_router)
api_v1_router.include_router(audit_router)

# Phase 3: Medicine & Product Catalog + Suppliers
api_v1_router.include_router(products_router)
api_v1_router.include_router(suppliers_router)

# Phase 4: Procurement & Inventory Management
api_v1_router.include_router(procurement_router)
api_v1_router.include_router(inventory_router)

# Phase 5 & 6: Manufacturing + Quality Assurance, QC & Recalls
api_v1_router.include_router(manufacturing_router)
api_v1_router.include_router(quality_router)

# Phase 7: Warehouses, Inter-Warehouse Transfers & Distribution Logistics
api_v1_router.include_router(transfers_router)
api_v1_router.include_router(distribution_router)

# Phase 8: Pharmacy Branches, POS Sales & Prescriptions
api_v1_router.include_router(prescriptions_router)
api_v1_router.include_router(pos_router)

# Phase 9: Double-Entry Finance, Accounting & Human Resource Management
api_v1_router.include_router(finance_router)
api_v1_router.include_router(hr_router)

# Phase 10: Advisory AI Intelligence
api_v1_router.include_router(ai_router)

# Phase 11: Notifications, Real-Time WebSockets & Enterprise Reports/Exports
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(reports_router)
