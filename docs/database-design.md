# MEDIXORA Database Design

## Core Principles

- **Engine**: PostgreSQL 16 (normalized relational schema managed strictly via Alembic migrations).
- **Primary Keys**: `UUID` (`uuid.uuid4`) across all entities.
- **Temporal Columns**: `TIMESTAMPTZ` (UTC) for `created_at`, `updated_at`, and business event timestamps.
- **Precision**: `NUMERIC(18, 4)` for all monetary amounts and inventory quantities.
- **Tenancy & Location Scoping**: `company_id` on all company-owned data, plus `branch_id` and `warehouse_id` where operationally scoped.
- **Immutability**: `audit_logs`, `stock_transactions`, `quality_inspections`, `quality_test_results`, `quality_approvals`, `sales`, `payments`, `journal_entries`, and `journal_entry_lines` are append-only and never soft-deleted or overwritten.

## Table Domains

1. **System**: `system_settings` (Phase 1), `notifications`, `approval_requests`, `approval_actions`, `documents`
2. **Organization**: `companies`, `branches`, `warehouses`, `departments`, `employees`
3. **Access Control**: `users`, `roles`, `permissions`, `user_roles`, `role_permissions`, `refresh_tokens`, `audit_logs`
4. **Products**: `product_categories`, `units_of_measure`, `products`, `product_units`
5. **Manufacturing**: `formulations`, `bill_of_materials`, `production_orders`, `production_order_materials`, `production_batches`, `batch_operations`
6. **Quality**: `quality_inspections`, `quality_test_results`, `quality_approvals`, `quarantines`, `non_conformances`, `capa_records`, `product_recalls`, `recall_batch_items`
7. **Inventory**: `batches`, `inventory_balances`, `stock_transactions`, `stock_reservations`
8. **Procurement**: `suppliers`, `supplier_verifications`, `purchase_requisitions`, `purchase_orders`, `purchase_order_items`, `goods_receipts`, `goods_receipt_items`
9. **Warehouse**: `warehouse_locations`, `warehouse_transfers`, `warehouse_transfer_items`
10. **Distribution**: `distribution_orders`, `distribution_items`, `shipments`, `deliveries`
11. **Pharmacy & POS**: `prescriptions`, `prescription_items`, `dispensing_records`, `sales`, `sale_items`, `payments`, `sales_returns`, `sales_return_items`, `cashier_shifts`
12. **Finance & HR**: `chart_of_accounts`, `journal_entries`, `journal_entry_lines`, `expenses`, `supplier_invoices`, `supplier_payments`, `budgets`, `budget_lines`, `attendance_records`, `leave_requests`, `shift_schedules`, `payroll_records`
13. **AI Intelligence**: `model_versions`, `ai_predictions`, `ai_prediction_inputs`

## Migration Policy

- Every schema change is authored as a versioned Alembic migration in `backend/alembic/versions/`.
- Application code never depends on schema changes that do not have a corresponding migration.
- Deterministic constraint naming is enforced in `app/core/database.py` (`pk_`, `fk_`, `uq_`, `ix_`, `ck_`).
