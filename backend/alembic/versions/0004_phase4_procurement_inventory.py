"""Phase 4: Procurement (PR, PO, GRN), Batch management, Immutable Inventory Ledger & Reservations.

Revision ID: 0004_phase4_procurement_inventory
Revises: 0003_phase3_products_and_suppliers
Create Date: 2026-11-28 00:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_phase4_procurement_inventory"
down_revision: str | Sequence[str] | None = "0003_phase3_products_and_suppliers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "batches",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("supplier_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("batch_number", sa.String(length=64), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False, server_default="PROCUREMENT"),
        sa.Column("manufactured_date", sa.Date(), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("initial_quantity", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING_QC"),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("released_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_batches_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_batches_product_id_products"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["released_by_user_id"], ["users.id"], name=op.f("fk_batches_released_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], name=op.f("fk_batches_supplier_id_suppliers"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_batches")),
        sa.UniqueConstraint("company_id", "product_id", "batch_number", name="uq_batches_company_product_lot"),
    )
    op.create_index("ix_batches_fefo", "batches", ["company_id", "product_id", "status", "expiry_date"], unique=False)
    op.create_index("ix_batches_expiry", "batches", ["company_id", "expiry_date"], unique=False)

    op.create_table(
        "inventory_balances",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("location_type", sa.String(length=24), nullable=False),
        sa.Column("location_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity_on_hand", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("quantity_reserved", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("quantity_quarantined", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("quantity_damaged", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("quantity_recalled", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("quantity_on_hand >= 0", name=op.f("ck_inventory_balances_inv_bal_on_hand_non_negative")),
        sa.CheckConstraint("quantity_reserved >= 0", name=op.f("ck_inventory_balances_inv_bal_reserved_non_negative")),
        sa.CheckConstraint("quantity_quarantined >= 0", name=op.f("ck_inventory_balances_inv_bal_quarantined_non_negative")),
        sa.CheckConstraint("quantity_damaged >= 0", name=op.f("ck_inventory_balances_inv_bal_damaged_non_negative")),
        sa.CheckConstraint("quantity_recalled >= 0", name=op.f("ck_inventory_balances_inv_bal_recalled_non_negative")),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_inventory_balances_batch_id_batches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_inventory_balances_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_inventory_balances_product_id_products"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inventory_balances")),
        sa.UniqueConstraint("company_id", "batch_id", "location_type", "location_id", name="uq_inventory_balances_batch_location"),
    )
    op.create_index("ix_inv_bal_company_loc_product", "inventory_balances", ["company_id", "location_type", "location_id", "product_id"], unique=False)

    op.create_table(
        "stock_transactions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("location_type", sa.String(length=24), nullable=False),
        sa.Column("location_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("transaction_type", sa.String(length=40), nullable=False),
        sa.Column("quantity_delta", sa.Numeric(18, 4), nullable=False),
        sa.Column("bucket", sa.String(length=24), nullable=False, server_default="ON_HAND"),
        sa.Column("unit_cost", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("reference_type", sa.String(length=64), nullable=True),
        sa.Column("reference_id", sa.String(length=64), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], name=op.f("fk_stock_transactions_actor_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_stock_transactions_batch_id_batches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_stock_transactions_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_stock_transactions_product_id_products"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_transactions")),
    )
    op.create_index("ix_stock_tx_company_created", "stock_transactions", ["company_id", "created_at"], unique=False)
    op.create_index("ix_stock_tx_batch", "stock_transactions", ["batch_id", "created_at"], unique=False)

    op.create_table(
        "stock_reservations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("inventory_balance_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("location_type", sa.String(length=24), nullable=False),
        sa.Column("location_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("reference_type", sa.String(length=64), nullable=False),
        sa.Column("reference_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="ACTIVE"),
        sa.Column("created_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_stock_reservations_stock_reservations_qty_positive")),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_stock_reservations_batch_id_batches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_stock_reservations_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name=op.f("fk_stock_reservations_created_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["inventory_balance_id"], ["inventory_balances.id"], name=op.f("fk_stock_reservations_inventory_balance_id_inventory_balances"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_stock_reservations_product_id_products"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_reservations")),
    )

    op.create_table(
        "purchase_requisitions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("requisition_number", sa.String(length=40), nullable=False),
        sa.Column("quantity_requested", sa.Numeric(18, 4), nullable=False),
        sa.Column("needed_by_date", sa.Date(), nullable=True),
        sa.Column("justification", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="DRAFT"),
        sa.Column("requested_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("approved_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("quantity_requested > 0", name=op.f("ck_purchase_requisitions_pr_qty_positive")),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], name=op.f("fk_purchase_requisitions_approved_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_purchase_requisitions_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_purchase_requisitions_product_id_products"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], name=op.f("fk_purchase_requisitions_requested_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["warehouse_id"], ["warehouses.id"], name=op.f("fk_purchase_requisitions_warehouse_id_warehouses"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_requisitions")),
        sa.UniqueConstraint("company_id", "requisition_number", name="uq_pr_company_number"),
    )

    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("supplier_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("destination_warehouse_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("requisition_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("po_number", sa.String(length=40), nullable=False),
        sa.Column("order_date", sa.Date(), nullable=False),
        sa.Column("expected_delivery_date", sa.Date(), nullable=True),
        sa.Column("currency_code", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("total_amount", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="DRAFT"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("approved_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], name=op.f("fk_purchase_orders_approved_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_purchase_orders_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name=op.f("fk_purchase_orders_created_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["destination_warehouse_id"], ["warehouses.id"], name=op.f("fk_purchase_orders_destination_warehouse_id_warehouses"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requisition_id"], ["purchase_requisitions.id"], name=op.f("fk_purchase_orders_requisition_id_purchase_requisitions"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], name=op.f("fk_purchase_orders_supplier_id_suppliers"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_orders")),
        sa.UniqueConstraint("company_id", "po_number", name="uq_po_company_number"),
    )

    op.create_table(
        "purchase_order_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity_ordered", sa.Numeric(18, 4), nullable=False),
        sa.Column("quantity_received", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("unit_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("line_total", sa.Numeric(18, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("quantity_ordered > 0", name=op.f("ck_purchase_order_items_po_item_qty_ordered_positive")),
        sa.CheckConstraint("quantity_received >= 0", name=op.f("ck_purchase_order_items_po_item_qty_received_non_negative")),
        sa.CheckConstraint("unit_price >= 0", name=op.f("ck_purchase_order_items_po_item_unit_price_non_negative")),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_purchase_order_items_product_id_products"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["purchase_order_id"], ["purchase_orders.id"], name=op.f("fk_purchase_order_items_purchase_order_id_purchase_orders"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_order_items")),
    )

    op.create_table(
        "goods_receipts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("grn_number", sa.String(length=40), nullable=False),
        sa.Column("received_date", sa.Date(), nullable=False),
        sa.Column("supplier_delivery_note", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="RECEIVED_PENDING_QC"),
        sa.Column("received_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_goods_receipts_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["purchase_order_id"], ["purchase_orders.id"], name=op.f("fk_goods_receipts_purchase_order_id_purchase_orders"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["received_by_user_id"], ["users.id"], name=op.f("fk_goods_receipts_received_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["warehouse_id"], ["warehouses.id"], name=op.f("fk_goods_receipts_warehouse_id_warehouses"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_goods_receipts")),
        sa.UniqueConstraint("company_id", "grn_number", name="uq_grn_company_number"),
    )

    op.create_table(
        "goods_receipt_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("goods_receipt_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("purchase_order_item_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity_received", sa.Numeric(18, 4), nullable=False),
        sa.Column("unit_cost", sa.Numeric(18, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("quantity_received > 0", name=op.f("ck_goods_receipt_items_grn_item_qty_positive")),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_goods_receipt_items_batch_id_batches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["goods_receipt_id"], ["goods_receipts.id"], name=op.f("fk_goods_receipt_items_goods_receipt_id_goods_receipts"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_goods_receipt_items_product_id_products"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["purchase_order_item_id"], ["purchase_order_items.id"], name=op.f("fk_goods_receipt_items_purchase_order_item_id_purchase_order_items"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_goods_receipt_items")),
    )


def downgrade() -> None:
    op.drop_table("goods_receipt_items")
    op.drop_table("goods_receipts")
    op.drop_table("purchase_order_items")
    op.drop_table("purchase_orders")
    op.drop_table("purchase_requisitions")
    op.drop_table("stock_reservations")
    op.drop_table("stock_transactions")
    op.drop_table("inventory_balances")
    op.drop_table("batches")
