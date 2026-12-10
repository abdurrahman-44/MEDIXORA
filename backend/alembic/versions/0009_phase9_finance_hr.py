"""Phase 9: Double-entry finance, GL, AP, expenses, budgets & HR management.

Revision ID: 0009_phase9_finance_hr
Revises: 0008_phase8_pharmacy_pos_prescriptions
Create Date: 2026-11-29 00:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009_phase9_finance_hr"
down_revision: str | Sequence[str] | None = "0008_phase8_pharmacy_pos_prescriptions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chart_of_accounts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("account_code", sa.String(24), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("account_type", sa.String(24), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_chart_of_accounts_company_id_companies"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chart_of_accounts")),
        sa.UniqueConstraint("company_id", "account_code", name="uq_coa_company_code"),
    )

    op.create_table(
        "journal_entries",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("entry_number", sa.String(40), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("reference_type", sa.String(64), nullable=True),
        sa.Column("reference_id", sa.String(64), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="POSTED"),
        sa.Column("reverses_entry_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("posted_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], name=op.f("fk_journal_entries_branch_id_branches"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_journal_entries_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["posted_by_user_id"], ["users.id"], name=op.f("fk_journal_entries_posted_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reverses_entry_id"], ["journal_entries.id"], name=op.f("fk_journal_entries_reverses_entry_id_journal_entries"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_journal_entries")),
        sa.UniqueConstraint("company_id", "entry_number", name="uq_je_company_number"),
    )

    op.create_table(
        "journal_entry_lines",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("journal_entry_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("account_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("debit_amount", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("credit_amount", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("memo", sa.String(255), nullable=True),
        sa.CheckConstraint("debit_amount >= 0 AND credit_amount >= 0", name=op.f("ck_journal_entry_lines_jel_amounts_non_negative")),
        sa.ForeignKeyConstraint(["account_id"], ["chart_of_accounts.id"], name=op.f("fk_journal_entry_lines_account_id_chart_of_accounts"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["journal_entry_id"], ["journal_entries.id"], name=op.f("fk_journal_entry_lines_journal_entry_id_journal_entries"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_journal_entry_lines")),
    )

    op.create_table(
        "supplier_invoices",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("supplier_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("invoice_number", sa.String(64), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("total_amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("amount_paid", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("status", sa.String(24), nullable=False, server_default="OPEN"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_supplier_invoices_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["purchase_order_id"], ["purchase_orders.id"], name=op.f("fk_supplier_invoices_purchase_order_id_purchase_orders"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], name=op.f("fk_supplier_invoices_supplier_id_suppliers"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supplier_invoices")),
        sa.UniqueConstraint("company_id", "invoice_number", name="uq_sup_inv_company_number"),
    )

    op.create_table(
        "supplier_payments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("supplier_invoice_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("payment_method", sa.String(32), nullable=False, server_default="BANK_TRANSFER"),
        sa.Column("reference_number", sa.String(80), nullable=True),
        sa.Column("authorized_by_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["authorized_by_user_id"], ["users.id"], name=op.f("fk_supplier_payments_authorized_by_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_supplier_payments_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["supplier_invoice_id"], ["supplier_invoices.id"], name=op.f("fk_supplier_payments_supplier_invoice_id_supplier_invoices"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supplier_payments")),
    )

    op.create_table(
        "expenses",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("account_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("expense_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="RECORDED"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["account_id"], ["chart_of_accounts.id"], name=op.f("fk_expenses_account_id_chart_of_accounts"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], name=op.f("fk_expenses_branch_id_branches"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_expenses_company_id_companies"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_expenses")),
    )

    op.create_table(
        "budgets",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("fiscal_year", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("total_allocated", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], name=op.f("fk_budgets_branch_id_branches"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_budgets_company_id_companies"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_budgets")),
    )

    op.create_table(
        "budget_lines",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("budget_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("account_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("allocated_amount", sa.Numeric(18, 4), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["chart_of_accounts.id"], name=op.f("fk_budget_lines_account_id_chart_of_accounts"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["budget_id"], ["budgets.id"], name=op.f("fk_budget_lines_budget_id_budgets"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_budget_lines")),
    )

    op.create_table(
        "attendance_records",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("employee_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("work_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="PRESENT"),
        sa.Column("hours_worked", sa.Numeric(5, 2), nullable=False, server_default="8.00"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_attendance_records_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], name=op.f("fk_attendance_records_employee_id_employees"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attendance_records")),
    )

    op.create_table(
        "leave_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("employee_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("leave_type", sa.String(32), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("approved_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], name=op.f("fk_leave_requests_approved_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_leave_requests_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], name=op.f("fk_leave_requests_employee_id_employees"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_leave_requests")),
    )

    op.create_table(
        "shift_schedules",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("employee_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("shift_date", sa.Date(), nullable=False),
        sa.Column("shift_name", sa.String(40), nullable=False),
        sa.Column("start_time", sa.String(16), nullable=False),
        sa.Column("end_time", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], name=op.f("fk_shift_schedules_branch_id_branches"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_shift_schedules_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], name=op.f("fk_shift_schedules_employee_id_employees"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shift_schedules")),
    )

    op.create_table(
        "payroll_records",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("employee_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("pay_period", sa.String(16), nullable=False),
        sa.Column("base_salary", sa.Numeric(18, 4), nullable=False),
        sa.Column("allowances", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("deductions", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("net_pay", sa.Numeric(18, 4), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="PROCESSED"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_payroll_records_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], name=op.f("fk_payroll_records_employee_id_employees"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payroll_records")),
        sa.UniqueConstraint("employee_id", "pay_period", name="uq_payroll_emp_period"),
    )


def downgrade() -> None:
    op.drop_table("payroll_records")
    op.drop_table("shift_schedules")
    op.drop_table("leave_requests")
    op.drop_table("attendance_records")
    op.drop_table("budget_lines")
    op.drop_table("budgets")
    op.drop_table("expenses")
    op.drop_table("supplier_payments")
    op.drop_table("supplier_invoices")
    op.drop_table("journal_entry_lines")
    op.drop_table("journal_entries")
    op.drop_table("chart_of_accounts")
