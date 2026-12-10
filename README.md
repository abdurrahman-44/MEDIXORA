# MEDIXORA — Pharmaceutical Enterprise Management System

**MEDIXORA** is a full-stack Pharmaceutical Enterprise Resource Planning (ERP) platform engineered as a **Modular Monolith** using **FastAPI (Python)**, **PostgreSQL**, **React + TypeScript**, **Redis/Celery**, and an isolated **Advisory AI Intelligence** module.

It manages the complete pharmaceutical lifecycle across one head office, one manufacturing plant, three specialized warehouses (raw material, finished goods, 2°C–8°C cold-chain), and five pharmacy branches.

---

## Completed 12-Phase Architecture

| Phase | Scope | Status |
| :---: | :--- | :---: |
| **1** | Project foundation, architecture, Alembic baseline, API core & React shell | Complete |
| **2** | Argon2 Auth, Rotating Refresh Tokens, Company/Branch/Warehouse & RBAC | Complete |
| **3** | Medicine/Product Catalog, Categories, UoM, Barcodes & Verified Suppliers | Complete |
| **4** | Procurement (PR → PO → GRN), Immutable Stock Ledger, Reservations & FEFO | Complete |
| **5** | Manufacturing, Formulations, BOM, Material Issuance & Production Batches | Complete |
| **6** | Quality Assurance/Control, Authorized Batch Release, NCR/CAPA & Recalls | Complete |
| **7** | Multi-Warehouse Transfers & Distribution Logistics (Shipments & POD) | Complete |
| **8** | Pharmacy Branches, Cashier Shifts, POS Checkout & Prescriptions | Complete |
| **9** | Double-Entry Finance/GL (Reversals & P&L) & Human Resource Management | Complete |
| **10** | Advisory AI Intelligence (Demand, Expiry Risk, Stockout, Anomalies, Supplier Score) | Complete |
| **11** | Notifications, WebSockets, Live Executive Dashboard & PDF/CSV Exports | Complete |
| **12** | Master Lifecycle Seed, Full Automated Test Suite & Academic Documentation | Complete |

---

## Quick Start

### 1. Environment Configuration
```bash
cp .env.example .env
# Update SECRET_KEY and POSTGRES_PASSWORD in .env
```

### 2. Run with Docker Compose
```bash
docker compose up --build
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.seeds.seed_all
```

### 3. Local Development
**Backend:**
```bash
cd backend
uv sync --extra dev
uv run alembic upgrade head
uv run python -m app.seeds.seed_all
uv run uvicorn app.main:app --reload --port 8000
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```

---

## Demo Accounts (Local Development Seed Only)

After running `python -m app.seeds.seed_all` (blocked in `APP_ENV=production`), default local password is `MedixoraDemo!2026` (override via `MEDIXORA_DEMO_PASSWORD`):

| Username | Role | Access Scope |
| :--- | :--- | :--- |
| `admin` | `SUPER_ADMIN` | Company-wide |
| `qalead` | `QA_RELEASE_OFFICER` | Company-wide QA & Batch Release |
| `mfgmgr` | `MANUFACTURING_MGR` | Manufacturing Facility (`MFG-001`) |
| `whfg` | `WAREHOUSE_MGR` | Finished Goods Warehouse (`WH-FG-01`) |
| `pharm01` | `BRANCH_PHARMACIST` | Central Plaza Pharmacy (`PH-001`) |
| `finance` | `FINANCE_CONTROLLER` | Company-wide Finance & GL |

---

## Documentation

- [System Architecture](docs/architecture.md)
- [Database Design](docs/database-design.md)
- [Entity-Relationship Diagram](docs/er-diagram.md)
- [UML Sequence & State Diagrams](docs/uml-diagrams.md)
- [Academic Project Report](docs/academic-project-report.md)
- [Installation Guide](docs/installation.md)
- [Testing Guide](docs/testing.md)
- [Deployment Guide](docs/deployment.md)

## License

Licensed under the [MIT License](LICENSE).
