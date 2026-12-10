"""Phase 3: Medicine & product catalog, categories, UoM, suppliers, and verifications.

Revision ID: 0003_phase3_products_and_suppliers
Revises: 0002_phase2_enterprise_auth_rbac
Create Date: 2026-11-28 00:00:00+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_phase3_products_and_suppliers"
down_revision: str | Sequence[str] | None = "0002_phase2_enterprise_auth_rbac"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. product_categories
    op.create_table(
        "product_categories",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("parent_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_product_categories_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["parent_id"], ["product_categories.id"], name=op.f("fk_product_categories_parent_id_product_categories"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_categories")),
        sa.UniqueConstraint("company_id", "code", name="uq_product_categories_company_code"),
    )
    op.create_index(op.f("ix_product_categories_company_id"), "product_categories", ["company_id"], unique=False)
    op.create_index(op.f("ix_product_categories_deleted_at"), "product_categories", ["deleted_at"], unique=False)

    # 2. units_of_measure
    op.create_table(
        "units_of_measure",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=24), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("uom_type", sa.String(length=24), nullable=False, server_default="COUNT"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_units_of_measure_company_id_companies"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_units_of_measure")),
        sa.UniqueConstraint("company_id", "code", name="uq_units_of_measure_company_code"),
    )
    op.create_index(op.f("ix_units_of_measure_company_id"), "units_of_measure", ["company_id"], unique=False)
    op.create_index(op.f("ix_units_of_measure_deleted_at"), "units_of_measure", ["deleted_at"], unique=False)

    # 3. products
    op.create_table(
        "products",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("category_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("base_uom_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_type", sa.String(length=32), nullable=False, server_default="FINISHED_MEDICINE"),
        sa.Column("product_code", sa.String(length=40), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("barcode", sa.String(length=64), nullable=True),
        sa.Column("generic_name", sa.String(length=200), nullable=False),
        sa.Column("brand_name", sa.String(length=200), nullable=False),
        sa.Column("dosage_form", sa.String(length=64), nullable=True),
        sa.Column("strength_label", sa.String(length=64), nullable=True),
        sa.Column("manufacturer_name", sa.String(length=200), nullable=True),
        sa.Column("storage_condition", sa.String(length=32), nullable=False, server_default="AMBIENT_15_25C"),
        sa.Column("min_storage_temp_c", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("max_storage_temp_c", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("requires_prescription", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_controlled_substance", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_batch_tracked", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("reorder_level", sa.Numeric(precision=18, scale=4), nullable=False, server_default="0.0000"),
        sa.Column("standard_cost", sa.Numeric(precision=18, scale=4), nullable=False, server_default="0.0000"),
        sa.Column("unit_sell_price", sa.Numeric(precision=18, scale=4), nullable=False, server_default="0.0000"),
        sa.Column("specifications_json", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("reorder_level >= 0", name=op.f("ck_products_products_reorder_non_negative")),
        sa.CheckConstraint("standard_cost >= 0", name=op.f("ck_products_products_standard_cost_non_negative")),
        sa.CheckConstraint("unit_sell_price >= 0", name=op.f("ck_products_products_sell_price_non_negative")),
        sa.ForeignKeyConstraint(["base_uom_id"], ["units_of_measure.id"], name=op.f("fk_products_base_uom_id_units_of_measure"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["category_id"], ["product_categories.id"], name=op.f("fk_products_category_id_product_categories"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_products_company_id_companies"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
        sa.UniqueConstraint("company_id", "barcode", name="uq_products_company_barcode"),
        sa.UniqueConstraint("company_id", "product_code", name="uq_products_company_code"),
        sa.UniqueConstraint("company_id", "sku", name="uq_products_company_sku"),
    )
    op.create_index(op.f("ix_products_barcode"), "products", ["barcode"], unique=False)
    op.create_index("ix_products_company_category", "products", ["company_id", "category_id"], unique=False)
    op.create_index(op.f("ix_products_company_id"), "products", ["company_id"], unique=False)
    op.create_index("ix_products_company_type_status", "products", ["company_id", "product_type", "status"], unique=False)
    op.create_index(op.f("ix_products_deleted_at"), "products", ["deleted_at"], unique=False)

    # 4. product_units
    op.create_table(
        "product_units",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("uom_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("conversion_factor", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("barcode", sa.String(length=64), nullable=True),
        sa.Column("is_purchase_unit", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_sales_unit", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("conversion_factor > 0", name=op.f("ck_product_units_product_units_conversion_positive")),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_product_units_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_product_units_product_id_products"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uom_id"], ["units_of_measure.id"], name=op.f("fk_product_units_uom_id_units_of_measure"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_product_units")),
        sa.UniqueConstraint("company_id", "barcode", name="uq_product_units_company_barcode"),
        sa.UniqueConstraint("product_id", "uom_id", name="uq_product_units_product_uom"),
    )
    op.create_index(op.f("ix_product_units_barcode"), "product_units", ["barcode"], unique=False)
    op.create_index(op.f("ix_product_units_company_id"), "product_units", ["company_id"], unique=False)
    op.create_index(op.f("ix_product_units_product_id"), "product_units", ["product_id"], unique=False)

    # 5. suppliers
    op.create_table(
        "suppliers",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("legal_name", sa.String(length=250), nullable=False),
        sa.Column("supplier_type", sa.String(length=32), nullable=False, server_default="RAW_MATERIAL"),
        sa.Column("tax_id", sa.String(length=100), nullable=True),
        sa.Column("license_number", sa.String(length=100), nullable=True),
        sa.Column("contact_name", sa.String(length=150), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=50), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("country", sa.String(length=100), nullable=True),
        sa.Column("payment_terms_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("currency_code", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("verification_status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("rating_score", sa.Numeric(precision=4, scale=2), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("payment_terms_days >= 0", name=op.f("ck_suppliers_suppliers_payment_terms_non_negative")),
        sa.CheckConstraint("rating_score IS NULL OR (rating_score >= 0 AND rating_score <= 5)", name=op.f("ck_suppliers_suppliers_rating_range")),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_suppliers_company_id_companies"), ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_suppliers")),
        sa.UniqueConstraint("company_id", "code", name="uq_suppliers_company_code"),
    )
    op.create_index(op.f("ix_suppliers_company_id"), "suppliers", ["company_id"], unique=False)
    op.create_index("ix_suppliers_company_status", "suppliers", ["company_id", "verification_status"], unique=False)
    op.create_index(op.f("ix_suppliers_deleted_at"), "suppliers", ["deleted_at"], unique=False)

    # 6. supplier_verifications (immutable)
    op.create_table(
        "supplier_verifications",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("supplier_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("verification_type", sa.String(length=40), nullable=False),
        sa.Column("certificate_number", sa.String(length=120), nullable=True),
        sa.Column("issuing_authority", sa.String(length=200), nullable=True),
        sa.Column("outcome", sa.String(length=24), nullable=False),
        sa.Column("verified_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.Date(), nullable=True),
        sa.Column("document_key", sa.String(length=255), nullable=True),
        sa.Column("findings", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_supplier_verifications_company_id_companies"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], name=op.f("fk_supplier_verifications_supplier_id_suppliers"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["verified_by_user_id"], ["users.id"], name=op.f("fk_supplier_verifications_verified_by_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supplier_verifications")),
    )
    op.create_index(op.f("ix_supplier_verifications_company_id"), "supplier_verifications", ["company_id"], unique=False)
    op.create_index("ix_supplier_verifications_supplier", "supplier_verifications", ["supplier_id", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_table("supplier_verifications")
    op.drop_table("suppliers")
    op.drop_table("product_units")
    op.drop_table("products")
    op.drop_table("units_of_measure")
    op.drop_table("product_categories")
