# MEDIXORA System Architecture

## Architectural Style: Modular Monolith

MEDIXORA is structured as a single deployable backend application (`backend/app`) organized into 15 strictly bounded vertical domain modules sharing a normalized PostgreSQL database, Redis broker/cache, Celery worker pool, and S3-compatible object storage.

```mermaid
flowchart LR
    React["React + TypeScript SPA"] -->|REST /api/v1 & WS| FastAPI["FastAPI Modular Monolith"]
    FastAPI --> PG[("PostgreSQL 16")]
    FastAPI --> Redis[("Redis 7")]
    FastAPI --> S3[("S3 / MinIO / Local Storage")]
    Redis --> Celery["Celery Background Workers"]
    Celery --> PG
    Celery --> S3
```

## Module Boundaries & Ownership

| Module | Directory | Responsibility |
| :--- | :--- | :--- |
| Enterprise Admin & Auth | `app/modules/auth`, `enterprise` | Multi-location org hierarchy, Argon2 auth, rotating refresh tokens, RBAC & branch/warehouse scopes |
| Medicine & Products | `app/modules/products` | Product catalog, categories, UoM conversions, SKU/barcodes, storage rules |
| Suppliers & Procurement | `app/modules/suppliers`, `procurement` | Supplier verification, PR → Approval → PO → GRN lifecycle |
| Inventory & Batches | `app/modules/inventory` | Immutable stock ledger, row-locked balances, reservations, FEFO allocation |
| Manufacturing | `app/modules/manufacturing` | Formulations, BOMs, production orders, material issuance, batch creation |
| Quality (QA/QC) | `app/modules/quality` | Incoming & batch inspections, lab tests, authorized release, quarantine, CAPA, recalls |
| Warehouses & Distribution | `app/modules/warehouses`, `distribution` | Storage bins, inter-warehouse transfers, replenishment shipments, POD |
| Pharmacy, POS & Rx | `app/modules/pharmacy`, `pos`, `prescriptions` | Branch retail operations, barcode POS, pharmacist review & dispensing |
| Finance & HR | `app/modules/finance`, `hr` | Double-entry GL, AP/AR, budgets, P&L, employees, shifts, payroll |
| AI Intelligence | `app/modules/ai` | Isolated advisory ML models (demand, expiry risk, stockout, anomaly, supplier score) |
| Notifications, Reports & Audit | `app/modules/notifications`, `reports`, `audit` | Alerts, WebSockets, PDF/Excel exports, immutable audit trail |

## Cross-Cutting Invariants

1. **No Uncontrolled Stock Edits**: Every quantity change writes an append-only `stock_transactions` ledger row and updates `inventory_balances` inside a single SQL transaction with `SELECT ... FOR UPDATE`.
2. **Mandatory Quality Release**: Newly produced or received batches default to `PENDING_QC` / `QUARANTINE` and are excluded from FEFO allocation until an authorized QA user records a release approval.
3. **Balanced Double-Entry Accounting**: Journal entries require balanced debits and credits using `NUMERIC(18, 4)` decimal arithmetic; posted entries are corrected via reversal entries only.
4. **Advisory-Only AI**: AI predictions are persisted with model version and input provenance and never invoke operational approval transitions.
