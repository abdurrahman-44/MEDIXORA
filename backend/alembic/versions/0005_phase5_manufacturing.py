"""Phase 5: Manufacturing formulations, BOM, production orders, batches, and operations.

Revision ID: 0005_phase5_manufacturing
Revises: 0004_phase4_procurement_inventory
Create Date: 2026-11-28 00:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_phase5_manufacturing"
down_revision: str | Sequence[str] | None = "0004_phase4_procurement_inventory"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "formulations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("version", sa.String(16), nullable=False, server_default="1.0"),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("batch_size_qty", sa.Numeric(18, 4), nullable=False),
        sa.Column("overhead_cost_per_batch", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("shelf_life_days", sa.Integer(), nullable=False, server_default="730"),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("batch_size_qty > 0", name=op.f("ck_formulations_formulations_batch_size_positive")),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_formulations_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_formulations_product_id_products"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_formulations")),
        sa.UniqueConstraint("company_id", "code", "version", name="uq_formulations_company_code_ver"),
    )

    op.create_table(
        "bill_of_materials",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("formulation_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("material_product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity_required", sa.Numeric(18, 4), nullable=False),
        sa.Column("scrap_factor_pct", sa.Numeric(5, 2), nullable=False, server_default="0.00"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("quantity_required > 0", name=op.f("ck_bill_of_materials_bom_qty_positive")),
        sa.ForeignKeyConstraint(["formulation_id"], ["formulations.id"], name=op.f("fk_bill_of_materials_formulation_id_formulations"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["material_product_id"], ["products.id"], name=op.f("fk_bill_of_materials_material_product_id_products"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bill_of_materials")),
        sa.UniqueConstraint("formulation_id", "material_product_id", name="uq_bom_formulation_material"),
    )

    op.create_table(
        "production_orders",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_warehouse_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("target_warehouse_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("formulation_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_number", sa.String(40), nullable=False),
        sa.Column("planned_quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("actual_quantity", sa.Numeric(18, 4), nullable=True),
        sa.Column("material_cost", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("overhead_cost", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("total_cost", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("status", sa.String(32), nullable=False, server_default="PLANNED"),
        sa.Column("planned_start_date", sa.Date(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("planned_quantity > 0", name=op.f("ck_production_orders_prod_orders_planned_qty_positive")),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], name=op.f("fk_production_orders_branch_id_branches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_production_orders_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name=op.f("fk_production_orders_created_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["formulation_id"], ["formulations.id"], name=op.f("fk_production_orders_formulation_id_formulations"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_production_orders_product_id_products"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["source_warehouse_id"], ["warehouses.id"], name=op.f("fk_production_orders_source_warehouse_id_warehouses"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["target_warehouse_id"], ["warehouses.id"], name=op.f("fk_production_orders_target_warehouse_id_warehouses"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_production_orders")),
        sa.UniqueConstraint("company_id", "order_number", name="uq_prod_orders_company_number"),
    )

    op.create_table(
        "production_order_materials",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("production_order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("material_product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("required_quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("issued_quantity", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("total_issued_cost", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["material_product_id"], ["products.id"], name=op.f("fk_production_order_materials_material_product_id_products"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["production_order_id"], ["production_orders.id"], name=op.f("fk_production_order_materials_production_order_id_production_orders"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_production_order_materials")),
    )

    op.create_table(
        "production_batches",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("production_order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("produced_quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("yield_percentage", sa.Numeric(6, 2), nullable=False),
        sa.Column("manufacturing_cost_per_unit", sa.Numeric(18, 4), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_production_batches_batch_id_batches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_production_batches_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["production_order_id"], ["production_orders.id"], name=op.f("fk_production_batches_production_order_id_production_orders"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_production_batches")),
        sa.UniqueConstraint("batch_id", name=op.f("uq_production_batches_batch_id")),
    )

    op.create_table(
        "batch_operations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("production_order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("step_number", sa.Integer(), nullable=False),
        sa.Column("operation_name", sa.String(120), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="COMPLETED"),
        sa.Column("operator_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["operator_user_id"], ["users.id"], name=op.f("fk_batch_operations_operator_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["production_order_id"], ["production_orders.id"], name=op.f("fk_batch_operations_production_order_id_production_orders"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_batch_operations")),
    )


def downgrade() -> None:
    op.drop_table("batch_operations")
    op.drop_table("production_batches")
    op.drop_table("production_order_materials")
    op.drop_table("production_orders")
    op.drop_table("bill_of_materials")
    op.drop_table("formulations")
