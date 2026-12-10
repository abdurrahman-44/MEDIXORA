"""Phase 7: Warehouse storage locations, inter-warehouse transfers, distribution & deliveries.

Revision ID: 0007_phase7_warehouse_distribution
Revises: 0006_phase6_quality_recalls
Create Date: 2026-11-29 00:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_phase7_warehouse_distribution"
down_revision: str | Sequence[str] | None = "0006_phase6_quality_recalls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "warehouse_locations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("zone", sa.String(64), nullable=False),
        sa.Column("aisle", sa.String(32), nullable=True),
        sa.Column("bin_type", sa.String(32), nullable=False, server_default="STANDARD"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_warehouse_locations_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["warehouse_id"], ["warehouses.id"], name=op.f("fk_warehouse_locations_warehouse_id_warehouses"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_warehouse_locations")),
        sa.UniqueConstraint("warehouse_id", "code", name="uq_wh_loc_code"),
    )

    op.create_table(
        "warehouse_transfers",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_warehouse_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("destination_warehouse_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("transfer_number", sa.String(40), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="REQUESTED"),
        sa.Column("requested_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("approved_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], name=op.f("fk_warehouse_transfers_approved_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_warehouse_transfers_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["destination_warehouse_id"], ["warehouses.id"], name=op.f("fk_warehouse_transfers_destination_warehouse_id_warehouses"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], name=op.f("fk_warehouse_transfers_requested_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_warehouse_id"], ["warehouses.id"], name=op.f("fk_warehouse_transfers_source_warehouse_id_warehouses"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_warehouse_transfers")),
        sa.UniqueConstraint("company_id", "transfer_number", name="uq_wh_transfer_number"),
    )

    op.create_table(
        "warehouse_transfer_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("transfer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("quantity_requested", sa.Numeric(18, 4), nullable=False),
        sa.Column("quantity_dispatched", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("quantity_received", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("quantity_requested > 0", name=op.f("ck_warehouse_transfer_items_wh_transfer_qty_positive")),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_warehouse_transfer_items_batch_id_batches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_warehouse_transfer_items_product_id_products"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["transfer_id"], ["warehouse_transfers.id"], name=op.f("fk_warehouse_transfer_items_transfer_id_warehouse_transfers"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_warehouse_transfer_items")),
    )

    op.create_table(
        "distribution_orders",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_warehouse_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("destination_branch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_number", sa.String(40), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="REQUESTED"),
        sa.Column("requested_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_distribution_orders_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["destination_branch_id"], ["branches.id"], name=op.f("fk_distribution_orders_destination_branch_id_branches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], name=op.f("fk_distribution_orders_requested_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_warehouse_id"], ["warehouses.id"], name=op.f("fk_distribution_orders_source_warehouse_id_warehouses"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_distribution_orders")),
        sa.UniqueConstraint("company_id", "order_number", name="uq_dist_order_number"),
    )

    op.create_table(
        "distribution_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("distribution_order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("quantity_requested", sa.Numeric(18, 4), nullable=False),
        sa.Column("quantity_dispatched", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("quantity_delivered", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_distribution_items_batch_id_batches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["distribution_order_id"], ["distribution_orders.id"], name=op.f("fk_distribution_items_distribution_order_id_distribution_orders"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_distribution_items_product_id_products"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_distribution_items")),
    )

    op.create_table(
        "shipments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("distribution_order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tracking_number", sa.String(64), nullable=False),
        sa.Column("carrier_name", sa.String(120), nullable=False),
        sa.Column("driver_name", sa.String(120), nullable=True),
        sa.Column("vehicle_number", sa.String(64), nullable=True),
        sa.Column("cold_chain_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(24), nullable=False, server_default="IN_TRANSIT"),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_shipments_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["distribution_order_id"], ["distribution_orders.id"], name=op.f("fk_shipments_distribution_order_id_distribution_orders"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shipments")),
        sa.UniqueConstraint("company_id", "tracking_number", name="uq_shipments_tracking_number"),
    )

    op.create_table(
        "deliveries",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("shipment_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("received_by_name", sa.String(150), nullable=False),
        sa.Column("received_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("pod_document_key", sa.String(255), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("condition_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_deliveries_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["received_by_user_id"], ["users.id"], name=op.f("fk_deliveries_received_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["shipment_id"], ["shipments.id"], name=op.f("fk_deliveries_shipment_id_shipments"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_deliveries")),
        sa.UniqueConstraint("shipment_id", name=op.f("uq_deliveries_shipment_id")),
    )


def downgrade() -> None:
    op.drop_table("deliveries")
    op.drop_table("shipments")
    op.drop_table("distribution_items")
    op.drop_table("distribution_orders")
    op.drop_table("warehouse_transfer_items")
    op.drop_table("warehouse_transfers")
    op.drop_table("warehouse_locations")
