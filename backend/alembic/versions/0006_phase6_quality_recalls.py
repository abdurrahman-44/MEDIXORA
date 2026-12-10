"""Phase 6: Quality Assurance, Quality Control, Quarantine, NCR, CAPA & Product Recalls.

Revision ID: 0006_phase6_quality_recalls
Revises: 0005_phase5_manufacturing
Create Date: 2026-11-28 00:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_phase6_quality_recalls"
down_revision: str | Sequence[str] | None = "0005_phase5_manufacturing"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "quality_inspections",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("inspection_number", sa.String(40), nullable=False),
        sa.Column("inspection_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("inspector_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("summary_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_quality_inspections_batch_id_batches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_quality_inspections_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["inspector_user_id"], ["users.id"], name=op.f("fk_quality_inspections_inspector_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["warehouse_id"], ["warehouses.id"], name=op.f("fk_quality_inspections_warehouse_id_warehouses"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quality_inspections")),
        sa.UniqueConstraint("company_id", "inspection_number", name="uq_qi_company_number"),
    )

    op.create_table(
        "quality_test_results",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("inspection_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("test_name", sa.String(120), nullable=False),
        sa.Column("specification_min", sa.String(64), nullable=True),
        sa.Column("specification_max", sa.String(64), nullable=True),
        sa.Column("observed_value", sa.String(120), nullable=False),
        sa.Column("unit", sa.String(32), nullable=True),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("recorded_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["inspection_id"], ["quality_inspections.id"], name=op.f("fk_quality_test_results_inspection_id_quality_inspections"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["recorded_by_user_id"], ["users.id"], name=op.f("fk_quality_test_results_recorded_by_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quality_test_results")),
    )

    op.create_table(
        "quality_approvals",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("inspection_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("decision", sa.String(32), nullable=False),
        sa.Column("approver_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["approver_user_id"], ["users.id"], name=op.f("fk_quality_approvals_approver_user_id_users"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_quality_approvals_batch_id_batches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_quality_approvals_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["inspection_id"], ["quality_inspections.id"], name=op.f("fk_quality_approvals_inspection_id_quality_inspections"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quality_approvals")),
    )

    op.create_table(
        "quarantines",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("quantity", sa.Numeric(18, 4), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="ACTIVE"),
        sa.Column("created_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_quarantines_batch_id_batches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_quarantines_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name=op.f("fk_quarantines_created_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["warehouse_id"], ["warehouses.id"], name=op.f("fk_quarantines_warehouse_id_warehouses"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quarantines")),
    )

    op.create_table(
        "non_conformances",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("inspection_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("ncr_number", sa.String(40), nullable=False),
        sa.Column("severity", sa.String(24), nullable=False, server_default="MAJOR"),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("root_cause", sa.Text(), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="OPEN"),
        sa.Column("reported_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_non_conformances_batch_id_batches"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_non_conformances_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["inspection_id"], ["quality_inspections.id"], name=op.f("fk_non_conformances_inspection_id_quality_inspections"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reported_by_user_id"], ["users.id"], name=op.f("fk_non_conformances_reported_by_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_non_conformances")),
        sa.UniqueConstraint("company_id", "ncr_number", name="uq_ncr_company_number"),
    )

    op.create_table(
        "capa_records",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("non_conformance_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("capa_number", sa.String(40), nullable=False),
        sa.Column("action_type", sa.String(24), nullable=False, server_default="CORRECTIVE"),
        sa.Column("action_plan", sa.Text(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("verification_notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="OPEN"),
        sa.Column("verified_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_capa_records_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["non_conformance_id"], ["non_conformances.id"], name=op.f("fk_capa_records_non_conformance_id_non_conformances"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], name=op.f("fk_capa_records_owner_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["verified_by_user_id"], ["users.id"], name=op.f("fk_capa_records_verified_by_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_capa_records")),
        sa.UniqueConstraint("company_id", "capa_number", name="uq_capa_company_number"),
    )

    op.create_table(
        "product_recalls",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("recall_number", sa.String(40), nullable=False),
        sa.Column("severity_class", sa.String(24), nullable=False, server_default="CLASS_II"),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="ACTIVE"),
        sa.Column("initiated_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("initiated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("closed_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reconciliation_summary", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["closed_by_user_id"], ["users.id"], name=op.f("fk_product_recalls_closed_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_product_recalls_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["initiated_by_user_id"], ["users.id"], name=op.f("fk_product_recalls_initiated_by_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_product_recalls_product_id_products"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_recalls")),
        sa.UniqueConstraint("company_id", "recall_number", name="uq_recalls_company_number"),
    )

    op.create_table(
        "recall_batch_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("recall_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("batch_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("quantity_blocked", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("quantity_returned", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("quantity_reconciled", sa.Numeric(18, 4), nullable=False, server_default="0.0000"),
        sa.Column("affected_locations_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], name=op.f("fk_recall_batch_items_batch_id_batches"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["recall_id"], ["product_recalls.id"], name=op.f("fk_recall_batch_items_recall_id_product_recalls"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recall_batch_items")),
        sa.UniqueConstraint("recall_id", "batch_id", name="uq_recall_batch_item"),
    )


def downgrade() -> None:
    op.drop_table("recall_batch_items")
    op.drop_table("product_recalls")
    op.drop_table("capa_records")
    op.drop_table("non_conformances")
    op.drop_table("quarantines")
    op.drop_table("quality_approvals")
    op.drop_table("quality_test_results")
    op.drop_table("quality_inspections")
