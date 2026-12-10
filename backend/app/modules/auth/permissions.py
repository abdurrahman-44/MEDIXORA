"""Authoritative RBAC permission catalog across all MEDIXORA ERP modules."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PermissionDef:
    code: str
    module: str
    resource: str
    action: str
    description: str


PERMISSION_CATALOG: tuple[PermissionDef, ...] = (
    # Module 01: Enterprise Administration
    PermissionDef("enterprise:company:read", "enterprise", "company", "read", "View company profile and settings"),
    PermissionDef("enterprise:company:write", "enterprise", "company", "write", "Update company profile and settings"),
    PermissionDef("enterprise:branch:read", "enterprise", "branch", "read", "View branches within authorized scope"),
    PermissionDef("enterprise:branch:write", "enterprise", "branch", "write", "Create, update, or deactivate branches"),
    PermissionDef("enterprise:warehouse:read", "enterprise", "warehouse", "read", "View warehouses within authorized scope"),
    PermissionDef("enterprise:warehouse:write", "enterprise", "warehouse", "write", "Create, update, or deactivate warehouses"),
    PermissionDef("enterprise:department:read", "enterprise", "department", "read", "View organizational departments"),
    PermissionDef("enterprise:department:write", "enterprise", "department", "write", "Manage organizational departments"),
    PermissionDef("enterprise:employee:read", "enterprise", "employee", "read", "View employee records"),
    PermissionDef("enterprise:employee:write", "enterprise", "employee", "write", "Create and manage employee records"),
    PermissionDef("enterprise:user:read", "enterprise", "user", "read", "View user accounts and role assignments"),
    PermissionDef("enterprise:user:write", "enterprise", "user", "write", "Create, update, and assign roles to users"),
    PermissionDef("enterprise:role:read", "enterprise", "role", "read", "View RBAC roles and permissions"),
    PermissionDef("enterprise:role:write", "enterprise", "role", "write", "Create and modify RBAC roles"),
    PermissionDef("audit:log:read", "audit", "log", "read", "View immutable enterprise audit trail"),
    # Module 02: Manufacturing
    PermissionDef("manufacturing:formulation:read", "manufacturing", "formulation", "read", "View product formulations and BOM"),
    PermissionDef("manufacturing:formulation:write", "manufacturing", "formulation", "write", "Manage formulations and BOM"),
    PermissionDef("manufacturing:order:read", "manufacturing", "order", "read", "View production orders"),
    PermissionDef("manufacturing:order:write", "manufacturing", "order", "write", "Create and execute production orders"),
    # Module 03: Quality Assurance & Control
    PermissionDef("quality:inspection:read", "quality", "inspection", "read", "View quality inspections and lab tests"),
    PermissionDef("quality:inspection:write", "quality", "inspection", "write", "Record quality inspections and lab results"),
    PermissionDef("quality:batch:release", "quality", "batch", "release", "Authorize pharmaceutical batch release or rejection"),
    PermissionDef("quality:recall:manage", "quality", "recall", "manage", "Initiate and close pharmaceutical product recalls"),
    # Module 04: Products
    PermissionDef("products:catalog:read", "products", "catalog", "read", "View medicine and product catalog"),
    PermissionDef("products:catalog:write", "products", "catalog", "write", "Register and edit products, categories, and UoM"),
    # Module 05: Inventory
    PermissionDef("inventory:stock:read", "inventory", "stock", "read", "View batch balances and stock ledger"),
    PermissionDef("inventory:stock:adjust", "inventory", "stock", "adjust", "Record controlled stock adjustments and damage"),
    # Module 06: Suppliers & Procurement
    PermissionDef("procurement:supplier:read", "procurement", "supplier", "read", "View supplier profiles and verifications"),
    PermissionDef("procurement:supplier:write", "procurement", "supplier", "write", "Manage supplier records and verification"),
    PermissionDef("procurement:order:read", "procurement", "order", "read", "View requisitions, POs, and goods receipts"),
    PermissionDef("procurement:order:write", "procurement", "order", "write", "Create requisitions, POs, and goods receipts"),
    PermissionDef("procurement:order:approve", "procurement", "order", "approve", "Approve purchase requisitions and orders"),
    # Module 07 & 08: Warehouses & Distribution
    PermissionDef("warehouse:transfer:read", "warehouse", "transfer", "read", "View warehouse transfers"),
    PermissionDef("warehouse:transfer:write", "warehouse", "transfer", "write", "Create, dispatch, and receive warehouse transfers"),
    PermissionDef("distribution:shipment:read", "distribution", "shipment", "read", "View distribution orders and deliveries"),
    PermissionDef("distribution:shipment:write", "distribution", "shipment", "write", "Manage distribution dispatch and POD"),
    # Module 09-11: Pharmacy, POS & Prescriptions
    PermissionDef("pos:sale:read", "pos", "sale", "read", "View pharmacy sales and shifts"),
    PermissionDef("pos:sale:create", "pos", "sale", "create", "Execute pharmacy POS checkout transactions"),
    PermissionDef("pos:sale:refund", "pos", "sale", "refund", "Authorize discounts, returns, and refunds"),
    PermissionDef("prescription:record:read", "prescription", "record", "read", "View prescription records"),
    PermissionDef("prescription:record:dispense", "prescription", "record", "dispense", "Review and authorize prescription dispensing"),
    # Module 12 & 13: Finance & HR
    PermissionDef("finance:ledger:read", "finance", "ledger", "read", "View chart of accounts, GL, and financial reports"),
    PermissionDef("finance:ledger:write", "finance", "ledger", "write", "Post journal entries, invoices, payments, and budgets"),
    PermissionDef("hr:records:read", "hr", "records", "read", "View attendance, leave, shifts, and payroll"),
    PermissionDef("hr:records:write", "hr", "records", "write", "Manage HR schedules, leave approvals, and payroll"),
    # Module 14 & 15: AI & Reports
    PermissionDef("ai:insights:read", "ai", "insights", "read", "View advisory AI forecasts and anomaly alerts"),
    PermissionDef("ai:models:run", "ai", "models", "run", "Trigger advisory AI training and prediction jobs"),
    PermissionDef("reports:export:read", "reports", "export", "read", "Generate and export PDF/Excel enterprise reports"),
)

ALL_PERMISSION_CODES: frozenset[str] = frozenset(p.code for p in PERMISSION_CATALOG)
