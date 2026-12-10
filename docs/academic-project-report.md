# MEDIXORA — Academic & Portfolio Project Documentation

## 1. Executive Abstract
**MEDIXORA** is a centralized Pharmaceutical Enterprise Resource Planning (ERP) platform engineered as a **Modular Monolith** with **FastAPI**, **PostgreSQL**, **SQLAlchemy 2 (Async)**, **Alembic**, **React + TypeScript**, **Tailwind CSS**, and an isolated **Advisory AI Intelligence** module. It models the end-to-end operational lifecycle of a multi-location pharmaceutical enterprise operating one head office, one GMP manufacturing facility, three specialized warehouses (including 2°C–8°C cold-chain), and five retail pharmacy branches.

## 2. Core Engineering & Regulatory Invariants
1. **Multi-Scope Access Isolation**: Enforced at backend FastAPI dependencies and service methods across company, branch (`assert_branch_access`), and warehouse (`assert_warehouse_access`) scopes with 45 fine-grained RBAC permissions.
2. **Cryptographic Session Security**: Argon2id password hashing, short-lived signed JWT access tokens, and opaque SHA-256 rotating refresh tokens with **token family reuse detection** (replaying a revoked refresh token invalidates the entire session family and writes an immutable audit event).
3. **Immutable Append-Only Inventory Ledger & FEFO**: Stock quantities are never edited directly. Every receipt, production issue, QA release, transfer, POS sale, return, and recall writes an immutable `stock_transactions` record while updating row-locked (`SELECT ... FOR UPDATE`) `inventory_balances`. FEFO allocation strictly filters `RELEASED`, non-expired batches ordered by `expiry_date ASC`.
4. **Mandatory QA Release Gate**: Incoming procured goods and newly manufactured batches always enter `PENDING_QC` and the `QUARANTINE` stock bucket. Only users holding `quality:batch:release` can release passing batches to saleable `ON_HAND` inventory.
5. **Immediate Enterprise Recall Blocking**: Initiating a product recall transitions affected batches to `RECALLED` and atomically moves all `ON_HAND` and `QUARANTINE` balances across every warehouse and branch into `RECALLED` stock.
6. **Balanced Double-Entry Accounting**: Journal entries enforce exact decimal equality ($\sum \text{Debits} = \sum \text{Credits}$) in `NUMERIC(18, 4)` and disallow silent edits; posted entries are corrected solely through linked mirror reversals.
7. **Advisory-Only AI Boundary**: Predictive models (demand forecasting, expiry risk, stockout alerts, z-score anomaly detection, supplier analytics, and metric summaries) persist `model_versions`, `ai_predictions`, and `ai_prediction_inputs` and never perform regulated operational approvals.

## 3. Deliverables Matrix
- **Database Schema**: 60+ normalized relational tables across 10 Alembic migrations (`0001` through `0010`).
- **REST & WebSocket API**: 15 integrated modules mounted under `/api/v1/` with OpenAPI 3 documentation at `/api/v1/docs`.
- **Frontend Dashboards**: Dark-first React + TypeScript enterprise workspace covering all 10 role dashboards and 15 operational modules with zero hardcoded business metrics.
- **Demonstration Seed**: Idempotent full-lifecycle seeder (`python -m app.seeds.seed_all`) clearly labeled `[DEMO]` with 52 fictional employees and zero real patient data.
- **Automated Test Suite**: Pytest unit, integration, RBAC, scope-isolation, concurrency/reservation, workflow A–E, finance, AI, and report export tests + Playwright E2E configuration.
