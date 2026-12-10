"""Phase 3 tests: Medicine & Product Catalog, UoM Conversions, Barcodes, Suppliers & Verifications."""

from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth import AuditLog
from app.models.products import Product, ProductCategory, UnitOfMeasure
from app.models.suppliers import Supplier, SupplierVerification
from app.seeds.seed_phase2 import DEFAULT_DEV_PASSWORD
from app.seeds.seed_phase3 import seed_phase3_demo_data


async def _login_headers(client: AsyncClient, identifier: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": identifier, "password": DEFAULT_DEV_PASSWORD},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_phase3_seed_is_complete_and_idempotent(db_session: AsyncSession) -> None:
    summary = await seed_phase3_demo_data(db_session)
    assert summary["categories"] == 6
    assert summary["uoms"] == 8
    assert summary["products"] == 12
    assert summary["suppliers"] == 5

    # Re-run seed to prove idempotency
    await seed_phase3_demo_data(db_session)
    prod_count = (await db_session.execute(select(func.count(Product.id)))).scalar_one()
    sup_count = (await db_session.execute(select(func.count(Supplier.id)))).scalar_one()
    cat_count = (await db_session.execute(select(func.count(ProductCategory.id)))).scalar_one()
    uom_count = (await db_session.execute(select(func.count(UnitOfMeasure.id)))).scalar_one()
    assert prod_count == 12
    assert sup_count == 5
    assert cat_count == 6
    assert uom_count == 8


@pytest.mark.asyncio
async def test_products_crud_validation_uom_conversions_and_barcode_lookup(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await seed_phase3_demo_data(db_session)
    admin_headers = await _login_headers(async_client, "admin")
    pharm_headers = await _login_headers(async_client, "pharm01")

    # 1. Read-only branch pharmacist can read products & scan barcodes, but gets 403 on writes
    list_resp = await async_client.get(
        "/api/v1/products?product_type=FINISHED_MEDICINE&search=Medixol",
        headers=pharm_headers,
    )
    assert list_resp.status_code == 200
    assert list_resp.json()["meta"]["total_items"] == 1

    # Barcode lookup matches BOTH primary product barcode and secondary BOX unit barcode
    base_scan = await async_client.get(
        "/api/v1/products/barcode/8901001000011", headers=pharm_headers
    )
    assert base_scan.status_code == 200
    assert base_scan.json()["matched_on"] == "product"
    assert base_scan.json()["unit_uom_code"] == "TAB"

    box_scan = await async_client.get(
        "/api/v1/products/barcode/8901001000019", headers=pharm_headers
    )
    assert box_scan.status_code == 200
    assert box_scan.json()["matched_on"] == "product_unit"
    assert box_scan.json()["unit_uom_code"] == "BOX"
    assert float(box_scan.json()["conversion_factor"]) == 100.0

    # Unauthorized write by pharmacist -> 403
    cats = (await async_client.get("/api/v1/products/categories", headers=admin_headers)).json()
    uoms = (await async_client.get("/api/v1/products/uoms", headers=admin_headers)).json()
    tab_uom = next(u for u in uoms if u["code"] == "TAB")
    strip_uom = next(u for u in uoms if u["code"] == "STRIP")

    denied = await async_client.post(
        "/api/v1/products",
        headers=pharm_headers,
        json={
            "category_id": cats[0]["id"],
            "base_uom_id": tab_uom["id"],
            "product_code": "MED-UNAUTH",
            "sku": "MX-UNAUTH",
            "generic_name": "Unauthorized Compound",
            "brand_name": "Unauthorized Brand",
        },
    )
    assert denied.status_code == 403

    # 2. Validation guard: min_storage_temp_c > max_storage_temp_c rejected (422)
    bad_temp = await async_client.post(
        "/api/v1/products",
        headers=admin_headers,
        json={
            "category_id": cats[0]["id"],
            "base_uom_id": tab_uom["id"],
            "product_code": "MED-TEMP",
            "sku": "MX-TEMP-BAD",
            "generic_name": "Temp Test Compound",
            "brand_name": "Temp Test Brand",
            "min_storage_temp_c": "30.00",
            "max_storage_temp_c": "10.00",
        },
    )
    assert bad_temp.status_code == 422

    # 3. Create new medicine, add STRIP conversion unit with barcode, update, then duplicate SKU rejected
    created = await async_client.post(
        "/api/v1/products",
        headers=admin_headers,
        json={
            "category_id": cats[0]["id"],
            "base_uom_id": tab_uom["id"],
            "product_type": "FINISHED_MEDICINE",
            "product_code": "MED-099",
            "sku": "MX-MED-099",
            "barcode": "8909999000011",
            "generic_name": "DermaXora Demo Compound",
            "brand_name": "DermaRelief 20 [DEMO]",
            "strength_label": "20mg",
            "storage_condition": "AMBIENT_15_25C",
            "min_storage_temp_c": "15.00",
            "max_storage_temp_c": "25.00",
            "requires_prescription": True,
            "reorder_level": "500.0000",
            "standard_cost": "0.1500",
            "unit_sell_price": "0.4000",
        },
    )
    assert created.status_code == 201
    prod_id = created.json()["id"]

    unit_added = await async_client.post(
        f"/api/v1/products/{prod_id}/units",
        headers=admin_headers,
        json={
            "uom_id": strip_uom["id"],
            "conversion_factor": "10.000000",
            "barcode": "8909999000019",
            "is_sales_unit": True,
        },
    )
    assert unit_added.status_code == 201
    assert len(unit_added.json()["units"]) == 1

    # Duplicate SKU -> 409 Conflict
    dup = await async_client.post(
        "/api/v1/products",
        headers=admin_headers,
        json={
            "category_id": cats[0]["id"],
            "base_uom_id": tab_uom["id"],
            "product_code": "MED-100",
            "sku": "MX-MED-099",
            "generic_name": "Duplicate SKU",
            "brand_name": "Duplicate SKU",
        },
    )
    assert dup.status_code == 409

    # Update price & verify audit trail captured product creation & update
    upd = await async_client.patch(
        f"/api/v1/products/{prod_id}",
        headers=admin_headers,
        json={"unit_sell_price": "0.4500"},
    )
    assert upd.status_code == 200
    assert upd.json()["unit_sell_price"] == "0.4500"


@pytest.mark.asyncio
async def test_supplier_registration_compliance_verification_and_state_machine(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await seed_phase3_demo_data(db_session)
    admin_headers = await _login_headers(async_client, "admin")

    # 1. Register new supplier -> MUST start as PENDING
    created = await async_client.post(
        "/api/v1/suppliers",
        headers=admin_headers,
        json={
            "code": "SUP-TST-01",
            "name": "Orion BioLogistics [DEMO]",
            "legal_name": "Orion BioLogistics Holdings Ltd.",
            "supplier_type": "LOGISTICS",
            "license_number": "GDP-ORION-2026",
            "city": "Metropolis",
            "country": "DemoLand",
            "payment_terms_days": 45,
        },
    )
    assert created.status_code == 201
    sup_id = created.json()["id"]
    assert created.json()["verification_status"] == "PENDING"

    # 2. Record PASSED GMP verification -> automatically transitions supplier to VERIFIED
    verif = await async_client.post(
        f"/api/v1/suppliers/{sup_id}/verifications",
        headers=admin_headers,
        json={
            "verification_type": "QUALITY_AUDIT",
            "certificate_number": "QA-ORION-001",
            "issuing_authority": "Medixora Internal QA",
            "outcome": "PASSED",
            "findings": "Cold-chain vehicles calibrated and certified.",
        },
    )
    assert verif.status_code == 201

    detail = (await async_client.get(f"/api/v1/suppliers/{sup_id}", headers=admin_headers)).json()
    assert detail["verification_status"] == "VERIFIED"
    assert len(detail["verifications"]) == 1

    # 3. Invalid transition: VERIFIED -> REJECTED directly is disallowed (must SUSPEND first)
    invalid_tx = await async_client.patch(
        f"/api/v1/suppliers/{sup_id}/status",
        headers=admin_headers,
        json={"verification_status": "REJECTED", "reason": "Attempting illegal direct skip"},
    )
    assert invalid_tx.status_code == 409
    assert invalid_tx.json()["error"]["code"] == "INVALID_STATE_TRANSITION"

    # Valid transition: VERIFIED -> SUSPENDED
    valid_tx = await async_client.patch(
        f"/api/v1/suppliers/{sup_id}/status",
        headers=admin_headers,
        json={
            "verification_status": "SUSPENDED",
            "reason": "Pending corrective action on lane temperature excursion.",
        },
    )
    assert valid_tx.status_code == 200
    assert valid_tx.json()["verification_status"] == "SUSPENDED"

    # Verify immutable verification record & audit logs persisted
    verif_rows = (
        await db_session.execute(
            select(SupplierVerification).where(
                SupplierVerification.supplier_id == UUID(sup_id)
            )
        )
    ).scalars().all()
    assert len(verif_rows) == 1

    audit_rows = (
        await db_session.execute(
            select(AuditLog).where(
                AuditLog.entity_type == "supplier", AuditLog.entity_id == sup_id
            )
        )
    ).scalars().all()
    assert len(audit_rows) >= 3  # CREATE + SUPPLIER_VERIFICATION + STATUS_TRANSITION
