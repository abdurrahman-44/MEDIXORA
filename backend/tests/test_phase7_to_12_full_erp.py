"""Phase 7 to 12 full end-to-end integration test suite (Workflows C & D, Finance, HR, AI, Reports & Master Seed)."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Branch, Employee, Warehouse
from app.models.products import Product
from app.models.suppliers import Supplier
from app.seeds.seed_all import seed_all_demo_data
from app.seeds.seed_phase2 import DEFAULT_DEV_PASSWORD


async def _login(client: AsyncClient, user: str) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": user, "password": DEFAULT_DEV_PASSWORD},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_phase7_workflow_c_warehouse_transfer_and_branch_distribution_pod(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await seed_all_demo_data(db_session)
    admin_headers = await _login(async_client, "admin")

    wh_fg = (await db_session.execute(select(Warehouse).where(Warehouse.code == "WH-FG-01"))).scalar_one()
    wh_cld = (await db_session.execute(select(Warehouse).where(Warehouse.code == "WH-CLD-01"))).scalar_one()
    ph002 = (await db_session.execute(select(Branch).where(Branch.code == "PH-002"))).scalar_one()
    med1 = (await db_session.execute(select(Product).where(Product.sku == "MX-MED-001"))).scalar_one()

    # 1. Inter-warehouse Transfer (Workflow C): REQUEST -> APPROVE -> FEFO DISPATCH -> RECEIVE
    tr = await async_client.post(
        "/api/v1/transfers",
        headers=admin_headers,
        json={
            "source_warehouse_id": str(wh_fg.id),
            "destination_warehouse_id": str(wh_cld.id),
            "transfer_number": "TRF-2026-0001",
            "items": [{"product_id": str(med1.id), "quantity_requested": "1500.0000"}],
        },
    )
    assert tr.status_code == 201
    tr_id = tr.json()["id"]

    # Dispatch before approval MUST fail (409)
    early_disp = await async_client.post(f"/api/v1/transfers/{tr_id}/dispatch", headers=admin_headers)
    assert early_disp.status_code == 409

    assert (await async_client.post(f"/api/v1/transfers/{tr_id}/approve", headers=admin_headers)).status_code == 200
    dispatched = await async_client.post(f"/api/v1/transfers/{tr_id}/dispatch", headers=admin_headers)
    assert dispatched.status_code == 200
    # FEFO split: 1200 from DEMO-MED1-SOON + 300 from DEMO-MED1-FRESH
    assert len(dispatched.json()["items"]) == 2

    received = await async_client.post(f"/api/v1/transfers/{tr_id}/receive", headers=admin_headers)
    assert received.status_code == 200
    assert received.json()["status"] == "RECEIVED"

    # 2. Branch Replenishment Distribution Order -> Shipment -> POD -> Credits PH-002 Inventory
    dist = await async_client.post(
        "/api/v1/distribution/orders",
        headers=admin_headers,
        json={
            "source_warehouse_id": str(wh_fg.id),
            "destination_branch_id": str(ph002.id),
            "order_number": "DIST-2026-0001",
            "items": [{"product_id": str(med1.id), "quantity_requested": "500.0000"}],
        },
    )
    assert dist.status_code == 201
    dist_id = dist.json()["id"]

    ship = await async_client.post(
        f"/api/v1/distribution/orders/{dist_id}/dispatch",
        headers=admin_headers,
        json={
            "tracking_number": "TRK-MEDX-9001",
            "carrier_name": "Medixora Fleet",
            "driver_name": "Demo Driver",
            "cold_chain_verified": True,
        },
    )
    assert ship.status_code == 200
    assert ship.json()["shipments"][0]["tracking_number"] == "TRK-MEDX-9001"

    pod = await async_client.post(
        f"/api/v1/distribution/orders/{dist_id}/deliver",
        headers=admin_headers,
        json={"received_by_name": "Northgate Lead Pharmacist", "condition_notes": "Seals intact"},
    )
    assert pod.status_code == 200
    assert pod.json()["status"] == "DELIVERED"

    # Verify PH-002 now holds 500 ON_HAND units
    ph2_bal = (
        await async_client.get(
            f"/api/v1/inventory/balances?location_type=BRANCH&location_id={ph002.id}",
            headers=admin_headers,
        )
    ).json()
    assert sum(Decimal(b["quantity_on_hand"]) for b in ph2_bal) == Decimal("500")


@pytest.mark.asyncio
async def test_phase8_workflow_d_prescription_authorization_pos_checkout_and_return(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await seed_all_demo_data(db_session)
    admin_headers = await _login(async_client, "admin")
    pharm_headers = await _login(async_client, "pharm01")

    wh_fg = (await db_session.execute(select(Warehouse).where(Warehouse.code == "WH-FG-01"))).scalar_one()
    ph001 = (await db_session.execute(select(Branch).where(Branch.code == "PH-001"))).scalar_one()
    med2_rx = (await db_session.execute(select(Product).where(Product.sku == "MX-MED-002"))).scalar_one()

    # Replenish PH-001 with Rx medicine MX-MED-002
    dist = await async_client.post(
        "/api/v1/distribution/orders",
        headers=admin_headers,
        json={
            "source_warehouse_id": str(wh_fg.id),
            "destination_branch_id": str(ph001.id),
            "order_number": "DIST-RX-001",
            "items": [{"product_id": str(med2_rx.id), "quantity_requested": "100.0000"}],
        },
    )
    did = dist.json()["id"]
    await async_client.post(
        f"/api/v1/distribution/orders/{did}/dispatch",
        headers=admin_headers,
        json={"tracking_number": "TRK-RX-001", "carrier_name": "Medixora Fleet"},
    )
    await async_client.post(
        f"/api/v1/distribution/orders/{did}/deliver",
        headers=admin_headers,
        json={"received_by_name": "Nadia Lindqvist"},
    )

    # 1. Open cashier shift
    shift = await async_client.post(
        "/api/v1/pos/shifts/open",
        headers=pharm_headers,
        json={"branch_id": str(ph001.id), "opening_cash": "200.0000"},
    )
    assert shift.status_code == 201
    shift_id = shift.json()["id"]

    # 2. Selling Rx medicine WITHOUT prescription MUST fail (409 PRESCRIPTION_REQUIRED)
    no_rx = await async_client.post(
        "/api/v1/pos/sales",
        headers=pharm_headers,
        json={
            "branch_id": str(ph001.id),
            "invoice_number": "INV-NORX-01",
            "items": [{"product_id": str(med2_rx.id), "quantity": "10.0000"}],
        },
    )
    assert no_rx.status_code == 409
    assert no_rx.json()["error"]["code"] == "PRESCRIPTION_REQUIRED"

    # 3. Register Prescription -> Pharmacist approves -> POS checkout succeeds & deducts FEFO stock
    rx = await async_client.post(
        "/api/v1/prescriptions",
        headers=pharm_headers,
        json={
            "branch_id": str(ph001.id),
            "prescription_number": "RX-2026-0001",
            "patient_reference_code": "DEMO-PAT-0001",
            "prescriber_name": "Dr. Demo Prescriber",
            "prescriber_license": "MD-DEMO-8812",
            "items": [{"product_id": str(med2_rx.id), "quantity_prescribed": "30.0000"}],
        },
    )
    assert rx.status_code == 201
    rx_id = rx.json()["id"]

    rev = await async_client.post(
        f"/api/v1/prescriptions/{rx_id}/review",
        headers=pharm_headers,
        json={"approved": True, "review_notes": "Prescription verified by licensed pharmacist."},
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "APPROVED"

    sale = await async_client.post(
        "/api/v1/pos/sales",
        headers=pharm_headers,
        json={
            "branch_id": str(ph001.id),
            "invoice_number": "INV-RX-2026-01",
            "cashier_shift_id": shift_id,
            "prescription_id": rx_id,
            "payment_method": "CASH",
            "items": [{"product_id": str(med2_rx.id), "quantity": "30.0000"}],
        },
    )
    assert sale.status_code == 201
    sale_id = sale.json()["id"]
    assert Decimal(sale.json()["total_amount"]) == Decimal("8.4000")

    # 4. Controlled Return places returned medicines into QUARANTINE & close shift
    ret = await async_client.post(
        f"/api/v1/pos/sales/{sale_id}/return",
        headers=pharm_headers,
        json={"return_number": "RET-2026-01", "reason": "Customer returned unopened blister pack"},
    )
    assert ret.status_code == 201

    closed = await async_client.post(
        f"/api/v1/pos/shifts/{shift_id}/close",
        headers=pharm_headers,
        json={"counted_cash": "208.4000"},
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "CLOSED"


@pytest.mark.asyncio
async def test_phase9_10_11_12_finance_hr_ai_notifications_and_reports(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    # Verify seed_all is idempotent
    await seed_all_demo_data(db_session)
    await seed_all_demo_data(db_session)

    admin_headers = await _login(async_client, "admin")
    fin_headers = await _login(async_client, "finance")

    # --- PHASE 9: Double-Entry Finance & Controlled Reversals ---
    accounts = (await async_client.get("/api/v1/finance/accounts", headers=fin_headers)).json()
    cash_id = next(a["id"] for a in accounts if a["account_code"] == "1000")
    exp_id = next(a["id"] for a in accounts if a["account_code"] == "6100")

    # Unbalanced journal entry MUST fail (422)
    unbal = await async_client.post(
        "/api/v1/finance/journal-entries",
        headers=fin_headers,
        json={
            "entry_number": "JE-BAD-1",
            "entry_date": str(date.today()),
            "description": "Unbalanced test",
            "lines": [
                {"account_id": exp_id, "debit_amount": "500.0000", "credit_amount": "0.0000"},
                {"account_id": cash_id, "debit_amount": "0.0000", "credit_amount": "400.0000"},
            ],
        },
    )
    assert unbal.status_code == 422

    # Balanced journal entry posts cleanly, then controlled reversal zeroes out its net P&L impact
    je = await async_client.post(
        "/api/v1/finance/journal-entries",
        headers=fin_headers,
        json={
            "entry_number": "JE-2026-0100",
            "entry_date": str(date.today()),
            "description": "Cold-chain warehouse power invoice",
            "lines": [
                {"account_id": exp_id, "debit_amount": "1500.0000", "credit_amount": "0.0000"},
                {"account_id": cash_id, "debit_amount": "0.0000", "credit_amount": "1500.0000"},
            ],
        },
    )
    assert je.status_code == 201
    je_id = je.json()["id"]

    pnl_before = (await async_client.get("/api/v1/finance/profit-and-loss", headers=fin_headers)).json()
    assert Decimal(pnl_before["total_revenue"]) == Decimal("24000.0000")
    assert Decimal(pnl_before["total_expenses"]) == Decimal("1500.0000")
    assert Decimal(pnl_before["net_profit"]) == Decimal("22500.0000")

    rev = await async_client.post(
        f"/api/v1/finance/journal-entries/{je_id}/reverse", headers=fin_headers
    )
    assert rev.status_code == 201
    pnl_after = (await async_client.get("/api/v1/finance/profit-and-loss", headers=fin_headers)).json()
    assert Decimal(pnl_after["total_expenses"]) == Decimal("0.0000")

    # Supplier AP Invoice & Payment
    sup = (await db_session.execute(select(Supplier).where(Supplier.code == "SUP-API-01"))).scalar_one()
    inv = await async_client.post(
        "/api/v1/finance/supplier-invoices",
        headers=fin_headers,
        json={
            "supplier_id": str(sup.id),
            "invoice_number": "SUP-INV-2026-01",
            "invoice_date": str(date.today()),
            "due_date": str(date.today() + timedelta(days=30)),
            "total_amount": "3200.0000",
        },
    )
    assert inv.status_code == 201
    pay = await async_client.post(
        f"/api/v1/finance/supplier-invoices/{inv.json()['id']}/payments",
        headers=fin_headers,
        json={"payment_date": str(date.today()), "amount": "3200.0000", "reference_number": "WIRE-001"},
    )
    assert pay.status_code == 201
    assert pay.json()["invoice_status"] == "PAID"

    # --- PHASE 9: HR Management ---
    emp = (await db_session.execute(select(Employee).limit(1))).scalar_one()
    att = await async_client.post(
        "/api/v1/hr/attendance",
        headers=admin_headers,
        json={"employee_id": str(emp.id), "work_date": str(date.today()), "hours_worked": "8.50"},
    )
    assert att.status_code == 201
    lv = await async_client.post(
        "/api/v1/hr/leaves",
        headers=admin_headers,
        json={
            "employee_id": str(emp.id),
            "leave_type": "ANNUAL",
            "start_date": str(date.today() + timedelta(days=5)),
            "end_date": str(date.today() + timedelta(days=7)),
        },
    )
    assert lv.status_code == 201
    assert (await async_client.post(f"/api/v1/hr/leaves/{lv.json()['id']}/decide", headers=admin_headers, json={"approved": True})).status_code == 200
    hr_sum = (await async_client.get("/api/v1/hr/summary", headers=admin_headers)).json()
    assert hr_sum["total_employees"] >= 50

    # --- PHASE 10: Advisory AI Intelligence ---
    ai_run = await async_client.post("/api/v1/ai/run-analytics", headers=admin_headers)
    assert ai_run.status_code == 201
    assert ai_run.json()["advisory_only"] is True
    assert ai_run.json()["predictions_generated"] >= 15

    ai_preds = (await async_client.get("/api/v1/ai/predictions", headers=admin_headers)).json()
    pred_types = {p["prediction_type"] for p in ai_preds}
    assert {"DEMAND_AND_STOCKOUT", "EXPIRY_RISK", "SUPPLIER_SCORE", "EXECUTIVE_SUMMARY"}.issubset(pred_types)

    # --- PHASE 11: Notifications, Executive Summary & Real CSV/PDF Exports ---
    alerts = await async_client.post("/api/v1/notifications/generate-alerts", headers=admin_headers)
    assert alerts.status_code == 200
    assert alerts.json()["alerts_created"] >= 1  # Expiring DEMO-MED1-SOON lot triggers alert!

    exec_sum = (await async_client.get("/api/v1/reports/executive-summary", headers=admin_headers)).json()
    assert exec_sum["organization"]["branches"] == 7
    assert exec_sum["organization"]["warehouses"] == 3
    assert exec_sum["organization"]["employees"] >= 50

    csv_resp = await async_client.get("/api/v1/reports/export/inventory.csv", headers=admin_headers)
    assert csv_resp.status_code == 200
    assert "DEMO-MED1-SOON" in csv_resp.text

    pdf_resp = await async_client.get("/api/v1/reports/export/executive-report.pdf", headers=admin_headers)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-1.4")
