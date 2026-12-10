"""Phase 4 tests: Procurement Workflow B (PR -> PO -> GRN), Quarantine Gating, FEFO & Row-Locked Ledger."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError
from app.models.inventory import (
    Batch,
    BatchStatus,
    LocationType,
    StockTransactionType,
)
from app.models.organization import Company, Warehouse
from app.models.products import Product
from app.models.suppliers import Supplier
from app.modules.inventory.service import (
    allocate_fefo,
    consume_reservations,
    post_stock_movement,
    reserve_fefo_stock,
)
from app.seeds.seed_phase2 import DEFAULT_DEV_PASSWORD
from app.seeds.seed_phase3 import seed_phase3_demo_data


async def _login(client: AsyncClient, user: str = "admin") -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": user, "password": DEFAULT_DEV_PASSWORD},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_procurement_workflow_enforces_verified_supplier_approval_and_quarantine(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await seed_phase3_demo_data(db_session)
    headers = await _login(async_client, "admin")

    wh_raw = (await db_session.execute(select(Warehouse).where(Warehouse.code == "WH-RAW-01"))).scalar_one()
    raw_prod = (await db_session.execute(select(Product).where(Product.sku == "MX-RAW-001"))).scalar_one()
    verified_sup = (await db_session.execute(select(Supplier).where(Supplier.code == "SUP-API-01"))).scalar_one()
    pending_sup = (await db_session.execute(select(Supplier).where(Supplier.code == "SUP-NEW-01"))).scalar_one()

    # 1. Create and approve Purchase Requisition
    pr = await async_client.post(
        "/api/v1/procurement/requisitions",
        headers=headers,
        json={
            "warehouse_id": str(wh_raw.id),
            "product_id": str(raw_prod.id),
            "requisition_number": "PR-2026-0001",
            "quantity_requested": "250.0000",
            "justification": "Replenish Acetamex API below reorder threshold",
        },
    )
    assert pr.status_code == 201
    pr_id = pr.json()["id"]

    pr_app = await async_client.post(
        f"/api/v1/procurement/requisitions/{pr_id}/approve", headers=headers
    )
    assert pr_app.status_code == 200
    assert pr_app.json()["status"] == "APPROVED"

    # 2. Unverified supplier MUST be rejected (409 SUPPLIER_NOT_VERIFIED)
    bad_po = await async_client.post(
        "/api/v1/procurement/purchase-orders",
        headers=headers,
        json={
            "supplier_id": str(pending_sup.id),
            "destination_warehouse_id": str(wh_raw.id),
            "po_number": "PO-UNVERIFIED-1",
            "order_date": str(date.today()),
            "items": [{"product_id": str(raw_prod.id), "quantity_ordered": "100", "unit_price": "22.50"}],
        },
    )
    assert bad_po.status_code == 409
    assert bad_po.json()["error"]["code"] == "SUPPLIER_NOT_VERIFIED"

    # 3. Create PO with verified supplier linked to approved PR
    po = await async_client.post(
        "/api/v1/procurement/purchase-orders",
        headers=headers,
        json={
            "supplier_id": str(verified_sup.id),
            "destination_warehouse_id": str(wh_raw.id),
            "requisition_id": pr_id,
            "po_number": "PO-2026-0001",
            "order_date": str(date.today()),
            "items": [{"product_id": str(raw_prod.id), "quantity_ordered": "250.0000", "unit_price": "22.5000"}],
        },
    )
    assert po.status_code == 201
    po_data = po.json()
    assert po_data["status"] == "PENDING_APPROVAL"
    assert Decimal(po_data["total_amount"]) == Decimal("5625.0000")

    # 4. Receiving goods BEFORE PO approval MUST fail (409)
    early_grn = await async_client.post(
        "/api/v1/procurement/goods-receipts",
        headers=headers,
        json={
            "purchase_order_id": po_data["id"],
            "grn_number": "GRN-EARLY-01",
            "received_date": str(date.today()),
            "items": [
                {
                    "purchase_order_item_id": po_data["items"][0]["id"],
                    "batch_number": "LOT-API-001",
                    "manufactured_date": str(date.today() - timedelta(days=30)),
                    "expiry_date": str(date.today() + timedelta(days=700)),
                    "quantity_received": "250.0000",
                }
            ],
        },
    )
    assert early_grn.status_code == 409

    # 5. Approve PO then receive goods -> registers batch in PENDING_QC and QUARANTINE bucket
    po_app = await async_client.post(
        f"/api/v1/procurement/purchase-orders/{po_data['id']}/approve", headers=headers
    )
    assert po_app.status_code == 200

    grn = await async_client.post(
        "/api/v1/procurement/goods-receipts",
        headers=headers,
        json={
            "purchase_order_id": po_data["id"],
            "grn_number": "GRN-2026-0001",
            "received_date": str(date.today()),
            "supplier_delivery_note": "DN-HELIOS-991",
            "items": [
                {
                    "purchase_order_item_id": po_data["items"][0]["id"],
                    "batch_number": "LOT-API-001",
                    "manufactured_date": str(date.today() - timedelta(days=30)),
                    "expiry_date": str(date.today() + timedelta(days=700)),
                    "quantity_received": "250.0000",
                }
            ],
        },
    )
    assert grn.status_code == 201
    batch_id = grn.json()["items"][0]["batch_id"]

    # Verify balance is strictly in QUARANTINE (0 ON_HAND, 250 QUARANTINED)
    balances = (
        await async_client.get(
            f"/api/v1/inventory/balances?location_type=WAREHOUSE&location_id={wh_raw.id}",
            headers=headers,
        )
    ).json()
    assert len(balances) == 1
    assert balances[0]["batch_status"] == "PENDING_QC"
    assert Decimal(balances[0]["quantity_on_hand"]) == Decimal("0")
    assert Decimal(balances[0]["quantity_quarantined"]) == Decimal("250")

    # Manual adjustment trying to inject unreleased batch into ON_HAND must fail (409)
    sneaky = await async_client.post(
        "/api/v1/inventory/adjustments",
        headers=headers,
        json={
            "product_id": str(raw_prod.id),
            "batch_id": batch_id,
            "location_type": "WAREHOUSE",
            "location_id": str(wh_raw.id),
            "adjustment_type": "ADJUSTMENT_IN",
            "quantity_delta": "10",
            "bucket": "ON_HAND",
            "reason": "Attempting bypass of QA release gate",
        },
    )
    assert sneaky.status_code == 409
    assert sneaky.json()["error"]["code"] == "BATCH_NOT_RELEASED"


@pytest.mark.asyncio
async def test_fefo_allocation_expiry_exclusion_reservations_and_oversell_prevention(
    db_session: AsyncSession,
) -> None:
    await seed_phase3_demo_data(db_session)
    company = (await db_session.execute(select(Company).where(Company.code == "MEDX-DEMO"))).scalar_one()
    wh = (await db_session.execute(select(Warehouse).where(Warehouse.code == "WH-FG-01"))).scalar_one()
    med = (await db_session.execute(select(Product).where(Product.sku == "MX-MED-001"))).scalar_one()

    today = date.today()
    # Create 4 batches: 1 expired, 1 pending QC, 1 expiring soon (RELEASED), 1 expiring later (RELEASED)
    b_expired = Batch(
        company_id=company.id, product_id=med.id, batch_number="B-EXP",
        manufactured_date=today - timedelta(days=400), expiry_date=today - timedelta(days=5),
        unit_cost=Decimal("0.05"), initial_quantity=Decimal("100"), status=BatchStatus.RELEASED.value,
    )
    b_unreleased = Batch(
        company_id=company.id, product_id=med.id, batch_number="B-QC",
        manufactured_date=today - timedelta(days=10), expiry_date=today + timedelta(days=30),
        unit_cost=Decimal("0.05"), initial_quantity=Decimal("100"), status=BatchStatus.PENDING_QC.value,
    )
    b_soon = Batch(
        company_id=company.id, product_id=med.id, batch_number="B-SOON",
        manufactured_date=today - timedelta(days=60), expiry_date=today + timedelta(days=90),
        unit_cost=Decimal("0.05"), initial_quantity=Decimal("60"), status=BatchStatus.RELEASED.value,
    )
    b_later = Batch(
        company_id=company.id, product_id=med.id, batch_number="B-LATER",
        manufactured_date=today - timedelta(days=10), expiry_date=today + timedelta(days=365),
        unit_cost=Decimal("0.05"), initial_quantity=Decimal("100"), status=BatchStatus.RELEASED.value,
    )
    db_session.add_all([b_expired, b_unreleased, b_soon, b_later])
    await db_session.flush()

    for b, qty in [(b_expired, Decimal("100")), (b_unreleased, Decimal("100")), (b_soon, Decimal("60")), (b_later, Decimal("100"))]:
        await post_stock_movement(
            db_session, company_id=company.id, product_id=med.id, batch_id=b.id,
            location_type=LocationType.WAREHOUSE, location_id=wh.id,
            transaction_type=StockTransactionType.QC_RELEASE, quantity_delta=qty,
            bucket="ON_HAND", unit_cost=b.unit_cost,
        )

    # FEFO allocation for 80 units MUST skip B-EXP and B-QC, taking 60 from B-SOON + 20 from B-LATER
    slices = await allocate_fefo(
        db_session, company_id=company.id, product_id=med.id,
        location_type=LocationType.WAREHOUSE, location_id=wh.id, quantity_needed=Decimal("80"),
    )
    assert [(s.batch_number, s.quantity) for s in slices] == [
        ("B-SOON", Decimal("60")),
        ("B-LATER", Decimal("20")),
    ]

    # Reserve 120 units -> only 40 remain unreserved
    await reserve_fefo_stock(
        db_session, company_id=company.id, product_id=med.id,
        location_type=LocationType.WAREHOUSE, location_id=wh.id,
        quantity=Decimal("120"), reference_type="test_order", reference_id="ORD-1",
    )

    # Attempting to reserve 50 more MUST fail with ConflictError (oversell prevention!)
    with pytest.raises(ConflictError):
        await reserve_fefo_stock(
            db_session, company_id=company.id, product_id=med.id,
            location_type=LocationType.WAREHOUSE, location_id=wh.id,
            quantity=Decimal("50"), reference_type="test_order", reference_id="ORD-2",
        )

    # Consuming ORD-1 reservations deducts 120 from ON_HAND and creates immutable ledger rows
    txs = await consume_reservations(
        db_session, company_id=company.id, reference_type="test_order", reference_id="ORD-1",
        transaction_type=StockTransactionType.TRANSFER_OUT,
    )
    assert sum(abs(t.quantity_delta) for t in txs) == Decimal("120")
