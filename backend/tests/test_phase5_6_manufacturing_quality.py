"""Phase 5 & 6 tests: Manufacturing Workflow A, QA Release Gate, NCR/CAPA & Recall Workflow E."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.inventory import Batch, BatchStatus, LocationType, StockTransactionType
from app.models.organization import Branch, Company, Warehouse
from app.models.products import Product
from app.modules.inventory.service import post_stock_movement
from app.seeds.seed_phase2 import DEFAULT_DEV_PASSWORD
from app.seeds.seed_phase3 import seed_phase3_demo_data


async def _login(client: AsyncClient, user: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": user, "password": DEFAULT_DEV_PASSWORD},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_workflow_a_manufacturing_qa_release_gate_and_workflow_e_recall(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await seed_phase3_demo_data(db_session)
    company = (await db_session.execute(select(Company).where(Company.code == "MEDX-DEMO"))).scalar_one()
    mfg_branch = (await db_session.execute(select(Branch).where(Branch.code == "MFG-001"))).scalar_one()
    wh_raw = (await db_session.execute(select(Warehouse).where(Warehouse.code == "WH-RAW-01"))).scalar_one()
    wh_fg = (await db_session.execute(select(Warehouse).where(Warehouse.code == "WH-FG-01"))).scalar_one()
    med = (await db_session.execute(select(Product).where(Product.sku == "MX-MED-001"))).scalar_one()
    api_raw = (await db_session.execute(select(Product).where(Product.sku == "MX-RAW-001"))).scalar_one()

    # Seed released raw material batch in WH-RAW-01
    raw_batch = Batch(
        company_id=company.id, product_id=api_raw.id, batch_number="RAW-LOT-100",
        manufactured_date=date.today() - timedelta(days=20),
        expiry_date=date.today() + timedelta(days=500),
        unit_cost=Decimal("20.0000"), initial_quantity=Decimal("100.0000"),
        status=BatchStatus.RELEASED.value,
    )
    db_session.add(raw_batch)
    await db_session.flush()
    await post_stock_movement(
        db_session, company_id=company.id, product_id=api_raw.id, batch_id=raw_batch.id,
        location_type=LocationType.WAREHOUSE, location_id=wh_raw.id,
        transaction_type=StockTransactionType.QC_RELEASE, quantity_delta=Decimal("100.0000"),
        bucket="ON_HAND", unit_cost=Decimal("20.0000"),
    )
    await db_session.commit()

    mfg_headers = await _login(async_client, "mfgmgr")
    qa_headers = await _login(async_client, "qalead")

    # 1. Create Formulation & BOM (1000 tablets requires 5kg API + $100 overhead)
    form = await async_client.post(
        "/api/v1/manufacturing/formulations",
        headers=mfg_headers,
        json={
            "product_id": str(med.id),
            "code": "FRM-MED001",
            "version": "1.0",
            "name": "Medixol 500mg Tablet Master Formula",
            "batch_size_qty": "1000.0000",
            "overhead_cost_per_batch": "100.0000",
            "shelf_life_days": 730,
            "bom_items": [{"material_product_id": str(api_raw.id), "quantity_required": "5.0000", "scrap_factor_pct": "0.00"}],
        },
    )
    assert form.status_code == 201

    # 2. Plan Production Order for 2000 tablets -> needs 10kg API + $200 overhead
    po = await async_client.post(
        "/api/v1/manufacturing/orders",
        headers=mfg_headers,
        json={
            "branch_id": str(mfg_branch.id),
            "source_warehouse_id": str(wh_raw.id),
            "target_warehouse_id": str(wh_fg.id),
            "formulation_id": form.json()["id"],
            "order_number": "PROD-2026-0001",
            "planned_quantity": "2000.0000",
            "planned_start_date": str(date.today()),
        },
    )
    assert po.status_code == 201
    order_id = po.json()["id"]

    # Skipping reservation directly to start MUST fail (409)
    skip_start = await async_client.post(
        f"/api/v1/manufacturing/orders/{order_id}/start", headers=mfg_headers
    )
    assert skip_start.status_code == 409

    # 3. Reserve materials -> Start (issues 10kg @ $20 = $200 + $200 overhead = $400 total)
    res = await async_client.post(
        f"/api/v1/manufacturing/orders/{order_id}/reserve-materials", headers=mfg_headers
    )
    assert res.status_code == 200

    started = await async_client.post(
        f"/api/v1/manufacturing/orders/{order_id}/start", headers=mfg_headers
    )
    assert started.status_code == 200
    assert Decimal(started.json()["material_cost"]) == Decimal("200.0000")
    assert Decimal(started.json()["total_cost"]) == Decimal("400.0000")

    # 4. Complete production -> produces 2000 units @ $0.20/unit in PENDING_QC quarantine
    comp = await async_client.post(
        f"/api/v1/manufacturing/orders/{order_id}/complete",
        headers=mfg_headers,
        json={"batch_number": "MFG-LOT-2026A", "actual_quantity": "2000.0000"},
    )
    assert comp.status_code == 200
    pb = comp.json()["production_batches"][0]
    batch_id = pb["batch_id"]
    assert Decimal(pb["manufacturing_cost_per_unit"]) == Decimal("0.2000")

    # Newly manufactured batch MUST NOT be saleable yet!
    bal_before = (
        await async_client.get(
            f"/api/v1/inventory/balances?location_type=WAREHOUSE&location_id={wh_fg.id}&product_id={med.id}",
            headers=qa_headers,
        )
    ).json()[0]
    assert bal_before["batch_status"] == "PENDING_QC"
    assert Decimal(bal_before["quantity_on_hand"]) == Decimal("0")
    assert Decimal(bal_before["quantity_quarantined"]) == Decimal("2000")

    # 5. QA Inspection + Lab Test + Authorized Batch Release
    insp = await async_client.post(
        "/api/v1/quality/inspections",
        headers=qa_headers,
        json={
            "batch_id": batch_id,
            "warehouse_id": str(wh_fg.id),
            "inspection_number": "QI-2026-0001",
            "inspection_type": "FINISHED_BATCH",
        },
    )
    assert insp.status_code == 201
    insp_id = insp.json()["id"]

    test_add = await async_client.post(
        f"/api/v1/quality/inspections/{insp_id}/tests",
        headers=qa_headers,
        json={
            "test_name": "Assay Potency HPLC",
            "specification_min": "98.0",
            "specification_max": "102.0",
            "observed_value": "100.2",
            "unit": "%",
            "passed": True,
        },
    )
    assert test_add.status_code == 201

    # Manufacturing manager does NOT have quality:batch:release -> 403!
    unauth_rel = await async_client.post(
        f"/api/v1/quality/inspections/{insp_id}/decide",
        headers=mfg_headers,
        json={"decision": "RELEASED", "rationale": "Unauthorized release attempt"},
    )
    assert unauth_rel.status_code == 403

    # Authorized QA Lead releases batch -> 2000 moves from QUARANTINE to ON_HAND!
    rel = await async_client.post(
        f"/api/v1/quality/inspections/{insp_id}/decide",
        headers=qa_headers,
        json={"decision": "RELEASED", "rationale": "All USP analytical specifications satisfied."},
    )
    assert rel.status_code == 201

    bal_after = (
        await async_client.get(
            f"/api/v1/inventory/balances?location_type=WAREHOUSE&location_id={wh_fg.id}&product_id={med.id}",
            headers=qa_headers,
        )
    ).json()[0]
    assert bal_after["batch_status"] == "RELEASED"
    assert Decimal(bal_after["quantity_on_hand"]) == Decimal("2000")
    assert Decimal(bal_after["quantity_quarantined"]) == Decimal("0")

    # 6. Workflow E: Initiate Product Recall -> immediately blocks ALL 2000 units into RECALLED!
    recall = await async_client.post(
        "/api/v1/quality/recalls",
        headers=qa_headers,
        json={
            "product_id": str(med.id),
            "recall_number": "RCL-2026-0001",
            "severity_class": "CLASS_I",
            "reason": "Precautionary packaging seal integrity deviation detected.",
            "batch_ids": [batch_id],
        },
    )
    assert recall.status_code == 201
    recall_id = recall.json()["id"]
    assert Decimal(recall.json()["batch_items"][0]["quantity_blocked"]) == Decimal("2000")

    bal_recalled = (
        await async_client.get(
            f"/api/v1/inventory/balances?location_type=WAREHOUSE&location_id={wh_fg.id}&product_id={med.id}",
            headers=qa_headers,
        )
    ).json()[0]
    assert bal_recalled["batch_status"] == "RECALLED"
    assert Decimal(bal_recalled["quantity_on_hand"]) == Decimal("0")
    assert Decimal(bal_recalled["quantity_recalled"]) == Decimal("2000")

    # Closing before reconciliation MUST fail (409), then reconcile -> close succeeds
    early_close = await async_client.post(
        f"/api/v1/quality/recalls/{recall_id}/close", headers=qa_headers
    )
    assert early_close.status_code == 409

    rec_resp = await async_client.post(
        f"/api/v1/quality/recalls/{recall_id}/reconcile",
        headers=qa_headers,
        json={
            "batch_id": batch_id,
            "quantity_returned": "2000.0000",
            "quantity_reconciled": "2000.0000",
            "reconciliation_summary": "100% of recalled lot isolated and accounted for.",
        },
    )
    assert rec_resp.status_code == 200

    closed = await async_client.post(
        f"/api/v1/quality/recalls/{recall_id}/close", headers=qa_headers
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "CLOSED"
