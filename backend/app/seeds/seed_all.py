"""Master full-lifecycle development demonstration seed script (Phases 1-12).

Clearly labeled as DEMONSTRATION DATA. Refuses to run when APP_ENV=production.
"""

import asyncio
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.auth import User
from app.models.finance_hr import (
    AccountType,
    ChartOfAccount,
    JournalEntry,
    JournalEntryLine,
    PayrollRecord,
)
from app.models.inventory import Batch, BatchStatus, LocationType, StockTransactionType
from app.models.manufacturing import BillOfMaterial, Formulation
from app.models.organization import Branch, Company, Employee, Warehouse
from app.models.pharmacy import Payment, Sale, SaleItem
from app.models.products import Product
from app.modules.inventory.service import post_stock_movement
from app.seeds.seed_phase3 import seed_phase3_demo_data


async def seed_all_demo_data(session: AsyncSession) -> dict[str, int]:
    """Idempotently seed complete interconnected pharmaceutical enterprise demo data."""
    settings = get_settings()
    if settings.app_env == "production":
        raise RuntimeError("Refusing to seed demonstration data in production environment.")

    await seed_phase3_demo_data(session)

    company = (await session.execute(select(Company).where(Company.code == "MEDX-DEMO"))).scalar_one()
    admin = (await session.execute(select(User).where(User.username == "admin"))).scalar_one()
    wh_raw = (await session.execute(select(Warehouse).where(Warehouse.code == "WH-RAW-01"))).scalar_one()
    wh_fg = (await session.execute(select(Warehouse).where(Warehouse.code == "WH-FG-01"))).scalar_one()
    wh_cld = (await session.execute(select(Warehouse).where(Warehouse.code == "WH-CLD-01"))).scalar_one()
    ph001 = (await session.execute(select(Branch).where(Branch.code == "PH-001"))).scalar_one()

    med1 = (await session.execute(select(Product).where(Product.sku == "MX-MED-001"))).scalar_one()
    med2 = (await session.execute(select(Product).where(Product.sku == "MX-MED-002"))).scalar_one()
    med4 = (await session.execute(select(Product).where(Product.sku == "MX-MED-004"))).scalar_one()
    raw1 = (await session.execute(select(Product).where(Product.sku == "MX-RAW-001"))).scalar_one()
    raw2 = (await session.execute(select(Product).where(Product.sku == "MX-RAW-002"))).scalar_one()

    today = date.today()

    # 1. Seed Released & Expiring-Soon Batches across Warehouses & Pharmacy Branch
    batch_specs = [
        ("DEMO-RAW-01", raw1, wh_raw.id, LocationType.WAREHOUSE, Decimal("500.0000"), Decimal("22.5000"), today + timedelta(days=540), BatchStatus.RELEASED),
        ("DEMO-RAW-02", raw2, wh_raw.id, LocationType.WAREHOUSE, Decimal("600.0000"), Decimal("8.4000"), today + timedelta(days=600), BatchStatus.RELEASED),
        ("DEMO-MED1-SOON", med1, wh_fg.id, LocationType.WAREHOUSE, Decimal("1200.0000"), Decimal("0.0450"), today + timedelta(days=45), BatchStatus.RELEASED),
        ("DEMO-MED1-FRESH", med1, wh_fg.id, LocationType.WAREHOUSE, Decimal("8000.0000"), Decimal("0.0450"), today + timedelta(days=600), BatchStatus.RELEASED),
        ("DEMO-MED2-FG", med2, wh_fg.id, LocationType.WAREHOUSE, Decimal("4500.0000"), Decimal("0.1100"), today + timedelta(days=400), BatchStatus.RELEASED),
        ("DEMO-BIO-CLD", med4, wh_cld.id, LocationType.WAREHOUSE, Decimal("600.0000"), Decimal("14.5000"), today + timedelta(days=180), BatchStatus.RELEASED),
        ("DEMO-PH1-MED1", med1, ph001.id, LocationType.BRANCH, Decimal("1500.0000"), Decimal("0.0450"), today + timedelta(days=300), BatchStatus.RELEASED),
    ]
    seeded_batches: dict[str, Batch] = {}
    for bnum, prod, loc_id, loc_type, qty, cost, exp, bstat in batch_specs:
        existing = (
            await session.execute(
                select(Batch).where(
                    Batch.company_id == company.id,
                    Batch.product_id == prod.id,
                    Batch.batch_number == bnum,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            existing = Batch(
                company_id=company.id,
                product_id=prod.id,
                batch_number=bnum,
                source_type="DEMO_SEED",
                manufactured_date=today - timedelta(days=30),
                expiry_date=exp,
                unit_cost=cost,
                initial_quantity=qty,
                status=bstat.value,
            )
            session.add(existing)
            await session.flush()
            await post_stock_movement(
                session,
                company_id=company.id,
                product_id=prod.id,
                batch_id=existing.id,
                location_type=loc_type,
                location_id=loc_id,
                transaction_type=StockTransactionType.QC_RELEASE,
                quantity_delta=qty,
                bucket="ON_HAND",
                unit_cost=cost,
                actor_user_id=admin.id,
                reason="[DEMO] Initial demonstration balance",
            )
        seeded_batches[bnum] = existing

    # 2. Sample Master Formulation + BOM
    form = (
        await session.execute(
            select(Formulation).where(
                Formulation.company_id == company.id, Formulation.code == "FRM-MED001"
            )
        )
    ).scalar_one_or_none()
    if form is None:
        form = Formulation(
            company_id=company.id,
            product_id=med1.id,
            code="FRM-MED001",
            version="1.0",
            name="Medixol 500mg Tablet Master Formula [DEMO]",
            batch_size_qty=Decimal("10000.0000"),
            overhead_cost_per_batch=Decimal("250.0000"),
            shelf_life_days=730,
        )
        session.add(form)
        await session.flush()
        session.add(BillOfMaterial(formulation_id=form.id, material_product_id=raw1.id, quantity_required=Decimal("5.0000")))
        session.add(BillOfMaterial(formulation_id=form.id, material_product_id=raw2.id, quantity_required=Decimal("2.5000")))

    # 3. Sample POS Sale at PH-001
    existing_sale = (
        await session.execute(
            select(Sale).where(Sale.company_id == company.id, Sale.invoice_number == "INV-DEMO-0001")
        )
    ).scalar_one_or_none()
    if existing_sale is None:
        sale = Sale(
            company_id=company.id,
            branch_id=ph001.id,
            invoice_number="INV-DEMO-0001",
            subtotal_amount=Decimal("24.0000"),
            discount_amount=Decimal("0.0000"),
            tax_amount=Decimal("0.0000"),
            total_amount=Decimal("24.0000"),
            cashier_user_id=admin.id,
        )
        session.add(sale)
        await session.flush()
        b_ph = seeded_batches["DEMO-PH1-MED1"]
        session.add(
            SaleItem(
                sale_id=sale.id,
                product_id=med1.id,
                batch_id=b_ph.id,
                quantity=Decimal("200.0000"),
                unit_price=Decimal("0.1200"),
                unit_cost=Decimal("0.0450"),
                line_total=Decimal("24.0000"),
            )
        )
        session.add(
            Payment(
                company_id=company.id,
                sale_id=sale.id,
                payment_method="CARD",
                amount=Decimal("24.0000"),
                reference_number="DEMO-POS-TX-001",
            )
        )
        await post_stock_movement(
            session,
            company_id=company.id,
            product_id=med1.id,
            batch_id=b_ph.id,
            location_type=LocationType.BRANCH,
            location_id=ph001.id,
            transaction_type=StockTransactionType.POS_SALE,
            quantity_delta=Decimal("-200.0000"),
            bucket="ON_HAND",
            unit_cost=Decimal("0.0450"),
            reference_type="pos_sale",
            reference_id=sale.id,
            actor_user_id=admin.id,
            reason="[DEMO] Seed POS sale",
        )

    # 4. Chart of Accounts + Sample Balanced Double-Entry Journal Entry
    coa_specs = [
        ("1000", "Cash & Bank Accounts", AccountType.ASSET),
        ("1200", "Pharmaceutical Inventory Asset", AccountType.ASSET),
        ("2000", "Accounts Payable — Suppliers", AccountType.LIABILITY),
        ("3000", "Enterprise Retained Equity", AccountType.EQUITY),
        ("4000", "Pharmacy Retail Sales Revenue", AccountType.REVENUE),
        ("5000", "Cost of Goods Sold (COGS)", AccountType.EXPENSE),
        ("6100", "Manufacturing & Cold-Chain Utilities", AccountType.EXPENSE),
    ]
    accounts: dict[str, ChartOfAccount] = {}
    for acode, aname, atype in coa_specs:
        acct = (
            await session.execute(
                select(ChartOfAccount).where(
                    ChartOfAccount.company_id == company.id, ChartOfAccount.account_code == acode
                )
            )
        ).scalar_one_or_none()
        if acct is None:
            acct = ChartOfAccount(
                company_id=company.id,
                account_code=acode,
                name=aname,
                account_type=atype.value,
            )
            session.add(acct)
        accounts[acode] = acct
    await session.flush()

    existing_je = (
        await session.execute(
            select(JournalEntry).where(
                JournalEntry.company_id == company.id, JournalEntry.entry_number == "JE-DEMO-0001"
            )
        )
    ).scalar_one_or_none()
    if existing_je is None:
        je = JournalEntry(
            company_id=company.id,
            branch_id=ph001.id,
            entry_number="JE-DEMO-0001",
            entry_date=today,
            description="[DEMO] Opening pharmacy retail revenue & cash recognition",
            posted_by_user_id=admin.id,
        )
        session.add(je)
        await session.flush()
        session.add(JournalEntryLine(journal_entry_id=je.id, account_id=accounts["1000"].id, debit_amount=Decimal("24000.0000"), credit_amount=Decimal("0.0000"), memo="Retail deposits"))
        session.add(JournalEntryLine(journal_entry_id=je.id, account_id=accounts["4000"].id, debit_amount=Decimal("0.0000"), credit_amount=Decimal("24000.0000"), memo="Pharmacy sales"))

    # 5. Sample HR Payroll record for first employee
    first_emp = (
        await session.execute(
            select(Employee).where(Employee.company_id == company.id).order_by(Employee.employee_code.asc()).limit(1)
        )
    ).scalar_one_or_none()
    if first_emp is not None:
        pay_exists = (
            await session.execute(
                select(PayrollRecord).where(
                    PayrollRecord.employee_id == first_emp.id, PayrollRecord.pay_period == "2026-11"
                )
            )
        ).scalar_one_or_none()
        if pay_exists is None:
            session.add(
                PayrollRecord(
                    company_id=company.id,
                    employee_id=first_emp.id,
                    pay_period="2026-11",
                    base_salary=Decimal("6500.0000"),
                    allowances=Decimal("500.0000"),
                    deductions=Decimal("900.0000"),
                    net_pay=Decimal("6100.0000"),
                )
            )

    await session.commit()
    return {
        "batches_seeded": len(seeded_batches),
        "accounts_seeded": len(accounts),
    }


async def _main() -> None:
    async with AsyncSessionLocal() as session:
        summary = await seed_all_demo_data(session)
        print("MEDIXORA Full-Lifecycle Demo Seed Complete:", summary)


if __name__ == "__main__":
    asyncio.run(_main())
