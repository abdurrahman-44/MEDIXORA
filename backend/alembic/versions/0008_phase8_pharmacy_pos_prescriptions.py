"""Phase 8: Prescriptions, dispensing records, cashier shifts, POS sales, payments & returns.

Revision ID: 0008_phase8_pharmacy_pos_prescriptions
Revises: 0007_phase7_warehouse_distribution
Create Date: 2026-11-29 00:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008_phase8_pharmacy_pos_prescriptions"
down_revision: str | Sequence[str] | None = "0007_phase7_warehouse_distribution"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "prescriptions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("prescription_number", sa.String(40), nullable=False),
        sa.Column("patient_reference_code", sa.String(64), nullable=False),
        sa.Column("prescriber_name", sa.String(150), nullable=False),
        sa.Column("prescriber_license", sa.String(80), nullable=False),
        sa.Column("document_key", sa.String(255), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="PENDING_REVIEW"),
        sa.Column("reviewed_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], name=op.f("fk_prescriptions_branch_id_branches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_prescriptions_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], name=op.f("fk_prescriptions_reviewed_by_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_prescriptions")),
        sa.UniqueConstraint("company_id", "prescription_number", name="uq_rx_company_number"),
    )

    op.create_table(
        "prescription_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("prescription_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity_prescribed", sa.Numeric(18, 4), nullable=False),
        sa.Column("quantity_dispensed", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["prescription_id"], ["prescriptions.id"], name=op.f("fk_prescription_items_prescription_id_prescriptions"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_prescription_items_product_id_products"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_prescription_items")),
    )

    op.create_table(
        "cashier_shifts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("cashier_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("opening_cash", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("expected_cash", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("counted_cash", sa.Numeric(18, 4), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="OPEN"),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], name=op.f("fk_cashier_shifts_branch_id_branches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["cashier_user_id"], ["users.id"], name=op.f("fk_cashier_shifts_cashier_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_cashier_shifts_company_id_companies"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cashier_shifts")),
    )

    op.create_table(
        "sales",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("cashier_shift_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("prescription_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("invoice_number", sa.String(40), nullable=False),
        sa.Column("subtotal_amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("discount_amount", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("tax_amount", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("total_amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="COMPLETED"),
        sa.Column("cashier_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], name=op.f("fk_sales_branch_id_branches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["cashier_shift_id"], ["cashier_shifts.id"], name=op.f("fk_sales_cashier_shift_id_cashier_shifts"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["cashier_user_id"], ["users.id"], name=op.f("fk_sales_cashier_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_sales_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["prescription_id"], ["prescriptions.id"], name=op.f("fk_sales_prescription_id_prescriptions"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sales")),
        sa.UniqueConstraint("company_id", "invoice_number", name="uq_sales_company_invoice"),
    )

    op.create_table(
        "sale_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sale_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("unit_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 4), nullable=False),
        sa.Column("line_total", sa.Numeric(18, 4), nullable=False),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_sale_items_sale_items_qty_positive")),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_sale_items_batch_id_batches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_sale_items_product_id_products"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["sale_id"], ["sales.id"], name=op.f("fk_sale_items_sale_id_sales"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sale_items")),
    )

    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sale_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("payment_method", sa.String(32), nullable=False),
        sa.Column("amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("reference_number", sa.String(80), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_payments_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["sale_id"], ["sales.id"], name=op.f("fk_payments_sale_id_sales"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payments")),
    )

    op.create_table(
        "dispensing_records",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("prescription_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sale_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity_dispensed", sa.Numeric(18, 4), nullable=False),
        sa.Column("pharmacist_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("dispensed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_dispensing_records_batch_id_batches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], name=op.f("fk_dispensing_records_branch_id_branches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_dispensing_records_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["pharmacist_user_id"], ["users.id"], name=op.f("fk_dispensing_records_pharmacist_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["prescription_id"], ["prescriptions.id"], name=op.f("fk_dispensing_records_prescription_id_prescriptions"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["sale_id"], ["sales.id"], name=op.f("fk_dispensing_records_sale_id_sales"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dispensing_records")),
    )

    op.create_table(
        "sales_returns",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sale_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("return_number", sa.String(40), nullable=False),
        sa.Column("refund_amount", sa.Numeric(18, 4), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("authorized_by_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["authorized_by_user_id"], ["users.id"], name=op.f("fk_sales_returns_authorized_by_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], name=op.f("fk_sales_returns_branch_id_branches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_sales_returns_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["sale_id"], ["sales.id"], name=op.f("fk_sales_returns_sale_id_sales"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sales_returns")),
        sa.UniqueConstraint("return_number", name=op.f("uq_sales_returns_return_number")),
    )

    op.create_table(
        "sales_return_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sales_return_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("refund_line_amount", sa.Numeric(18, 4), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_sales_return_items_batch_id_batches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_sales_return_items_product_id_products"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["sales_return_id"], ["sales_returns.id"], name=op.f("fk_sales_return_items_sales_return_id_sales_returns"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sales_return_items")),
    )


def downgrade() -> None:
    op.drop_table("sales_return_items")
    op.drop_table("sales_returns")
    op.drop_table("dispensing_records")
    op.drop_table("payments")
    op.drop_table("sale_items")
    op.drop_table("sales")
    op.drop_table("cashier_shifts")
    op.drop_table("prescription_items")
    op.drop_table("prescriptions")
