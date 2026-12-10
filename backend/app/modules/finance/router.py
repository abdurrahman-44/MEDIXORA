"""Module 12 — Double-Entry Finance, General Ledger, AP, Budgets & P&L API (/api/v1/finance)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db_session
from app.core.exceptions import ConflictError, DomainValidationError, NotFoundError
from app.models.finance_hr import (
    AccountType,
    Budget,
    BudgetLine,
    ChartOfAccount,
    Expense,
    JournalEntry,
    JournalEntryLine,
    SupplierInvoice,
    SupplierPayment,
)
from app.modules.audit.service import record_audit
from app.modules.auth.dependencies import CurrentUserContext, require_permissions

router = APIRouter(prefix="/finance", tags=["Finance & Accounting"])


class AccountCreate(BaseModel):
    account_code: str = Field(min_length=2, max_length=24)
    name: str = Field(min_length=2, max_length=150)
    account_type: AccountType


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_code: str
    name: str
    account_type: str
    is_active: bool


class JournalLineIn(BaseModel):
    account_id: UUID
    debit_amount: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    credit_amount: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    memo: str | None = None


class JournalEntryCreate(BaseModel):
    entry_number: str = Field(min_length=3, max_length=40)
    entry_date: date
    description: str = Field(min_length=3)
    branch_id: UUID | None = None
    reference_type: str | None = None
    reference_id: str | None = None
    lines: list[JournalLineIn] = Field(min_length=2)


class JournalLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID
    debit_amount: Decimal
    credit_amount: Decimal
    memo: str | None


class JournalEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    entry_number: str
    entry_date: date
    description: str
    status: str
    reverses_entry_id: UUID | None
    created_at: datetime
    lines: list[JournalLineOut]


class SupplierInvoiceCreate(BaseModel):
    supplier_id: UUID
    purchase_order_id: UUID | None = None
    invoice_number: str = Field(min_length=3, max_length=64)
    invoice_date: date
    due_date: date
    total_amount: Decimal = Field(gt=Decimal("0"))


class SupplierPaymentCreate(BaseModel):
    payment_date: date
    amount: Decimal = Field(gt=Decimal("0"))
    payment_method: str = Field(default="BANK_TRANSFER")
    reference_number: str | None = None


class ExpenseCreate(BaseModel):
    branch_id: UUID | None = None
    account_id: UUID | None = None
    category: str = Field(min_length=2, max_length=64)
    description: str = Field(min_length=3)
    expense_date: date
    amount: Decimal = Field(gt=Decimal("0"))


class BudgetLineIn(BaseModel):
    account_id: UUID
    allocated_amount: Decimal = Field(gt=Decimal("0"))


class BudgetCreate(BaseModel):
    branch_id: UUID | None = None
    fiscal_year: int = Field(ge=2020, le=2100)
    name: str = Field(min_length=3, max_length=150)
    lines: list[BudgetLineIn] = Field(min_length=1)


class ProfitAndLossOut(BaseModel):
    total_revenue: Decimal
    total_expenses: Decimal
    net_profit: Decimal
    total_assets_debit_net: Decimal
    total_liabilities_credit_net: Decimal
    journal_entries_count: int


@router.get("/accounts", response_model=list[AccountOut])
async def list_accounts(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("finance:ledger:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[AccountOut]:
    rows = (
        await session.execute(
            select(ChartOfAccount)
            .where(ChartOfAccount.company_id == ctx.company_id)
            .order_by(ChartOfAccount.account_code.asc())
        )
    ).scalars().all()
    return [AccountOut.model_validate(r) for r in rows]


@router.post("/accounts", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
async def create_account(
    payload: AccountCreate,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("finance:ledger:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AccountOut:
    code = payload.account_code.strip().upper()
    dup = (
        await session.execute(
            select(ChartOfAccount.id).where(
                ChartOfAccount.company_id == ctx.company_id,
                ChartOfAccount.account_code == code,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"Account code '{code}' already exists.")
    acct = ChartOfAccount(
        company_id=ctx.company_id,
        account_code=code,
        name=payload.name.strip(),
        account_type=payload.account_type.value,
    )
    session.add(acct)
    await session.commit()
    await session.refresh(acct)
    return AccountOut.model_validate(acct)


@router.get("/journal-entries", response_model=list[JournalEntryOut])
async def list_journal_entries(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("finance:ledger:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[JournalEntryOut]:
    rows = (
        await session.execute(
            select(JournalEntry)
            .where(JournalEntry.company_id == ctx.company_id)
            .options(selectinload(JournalEntry.lines))
            .order_by(JournalEntry.entry_date.desc(), JournalEntry.created_at.desc())
        )
    ).scalars().all()
    return [JournalEntryOut.model_validate(r) for r in rows]


@router.post("/journal-entries", response_model=JournalEntryOut, status_code=status.HTTP_201_CREATED)
async def post_journal_entry(
    payload: JournalEntryCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("finance:ledger:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> JournalEntryOut:
    """Post an immutable balanced double-entry journal entry (sum(debits) == sum(credits))."""
    total_debit = Decimal("0.0000")
    total_credit = Decimal("0.0000")
    for line in payload.lines:
        if line.debit_amount > 0 and line.credit_amount > 0:
            raise DomainValidationError("A journal line cannot have both debit and credit amounts.")
        if line.debit_amount == 0 and line.credit_amount == 0:
            raise DomainValidationError("A journal line must have a positive debit or credit amount.")
        total_debit += line.debit_amount
        total_credit += line.credit_amount

    if total_debit != total_credit:
        raise DomainValidationError(
            f"Unbalanced journal entry: total debits ({total_debit}) != total credits ({total_credit})."
        )

    entry = JournalEntry(
        company_id=ctx.company_id,
        branch_id=payload.branch_id,
        entry_number=payload.entry_number.strip().upper(),
        entry_date=payload.entry_date,
        description=payload.description.strip(),
        reference_type=payload.reference_type,
        reference_id=payload.reference_id,
        status="POSTED",
        posted_by_user_id=ctx.user.id,
    )
    session.add(entry)
    await session.flush()

    for line in payload.lines:
        session.add(
            JournalEntryLine(
                journal_entry_id=entry.id,
                account_id=line.account_id,
                debit_amount=line.debit_amount,
                credit_amount=line.credit_amount,
                memo=line.memo,
            )
        )

    await record_audit(
        session,
        action="JOURNAL_POSTED",
        entity_type="journal_entry",
        entity_id=entry.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"entry_number": entry.entry_number, "amount": str(total_debit)},
        request=request,
    )
    await session.commit()
    reloaded = (
        await session.execute(
            select(JournalEntry)
            .where(JournalEntry.id == entry.id)
            .options(selectinload(JournalEntry.lines))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return JournalEntryOut.model_validate(reloaded)


@router.post(
    "/journal-entries/{entry_id}/reverse",
    response_model=JournalEntryOut,
    status_code=status.HTTP_201_CREATED,
)
async def reverse_journal_entry(
    entry_id: UUID,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("finance:ledger:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> JournalEntryOut:
    """Correct a posted journal entry exclusively through a linked mirror reversal entry."""
    original = (
        await session.execute(
            select(JournalEntry)
            .where(JournalEntry.id == entry_id, JournalEntry.company_id == ctx.company_id)
            .options(selectinload(JournalEntry.lines))
        )
    ).scalar_one_or_none()
    if original is None:
        raise NotFoundError("Journal entry not found.")
    if original.status == "REVERSED":
        raise ConflictError("Journal entry has already been reversed.")

    rev = JournalEntry(
        company_id=ctx.company_id,
        branch_id=original.branch_id,
        entry_number=f"REV-{original.entry_number}",
        entry_date=date.today(),
        description=f"Controlled reversal of {original.entry_number}: {original.description}",
        status="POSTED",
        reverses_entry_id=original.id,
        posted_by_user_id=ctx.user.id,
    )
    session.add(rev)
    await session.flush()

    for line in original.lines:
        session.add(
            JournalEntryLine(
                journal_entry_id=rev.id,
                account_id=line.account_id,
                debit_amount=line.credit_amount,
                credit_amount=line.debit_amount,
                memo=f"Reversal: {line.memo or ''}",
            )
        )
    original.status = "REVERSED"

    await record_audit(
        session,
        action="JOURNAL_REVERSED",
        entity_type="journal_entry",
        entity_id=original.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"reversal_entry_number": rev.entry_number},
        request=request,
    )
    await session.commit()
    reloaded = (
        await session.execute(
            select(JournalEntry)
            .where(JournalEntry.id == rev.id)
            .options(selectinload(JournalEntry.lines))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return JournalEntryOut.model_validate(reloaded)


@router.post("/supplier-invoices", status_code=status.HTTP_201_CREATED)
async def create_supplier_invoice(
    payload: SupplierInvoiceCreate,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("finance:ledger:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict:
    inv = SupplierInvoice(
        company_id=ctx.company_id,
        supplier_id=payload.supplier_id,
        purchase_order_id=payload.purchase_order_id,
        invoice_number=payload.invoice_number.strip().upper(),
        invoice_date=payload.invoice_date,
        due_date=payload.due_date,
        total_amount=payload.total_amount,
    )
    session.add(inv)
    await session.commit()
    return {"id": str(inv.id), "invoice_number": inv.invoice_number, "status": inv.status}


@router.post("/supplier-invoices/{invoice_id}/payments", status_code=status.HTTP_201_CREATED)
async def record_supplier_payment(
    invoice_id: UUID,
    payload: SupplierPaymentCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("finance:ledger:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict:
    inv = (
        await session.execute(
            select(SupplierInvoice).where(
                SupplierInvoice.id == invoice_id, SupplierInvoice.company_id == ctx.company_id
            )
        )
    ).scalar_one_or_none()
    if inv is None:
        raise NotFoundError("Supplier invoice not found.")
    if inv.amount_paid + payload.amount > inv.total_amount:
        raise DomainValidationError("Payment amount exceeds remaining invoice balance.")

    pay = SupplierPayment(
        company_id=ctx.company_id,
        supplier_invoice_id=inv.id,
        payment_date=payload.payment_date,
        amount=payload.amount,
        payment_method=payload.payment_method.upper(),
        reference_number=payload.reference_number,
        authorized_by_user_id=ctx.user.id,
    )
    session.add(pay)
    inv.amount_paid += payload.amount
    inv.status = "PAID" if inv.amount_paid >= inv.total_amount else "PARTIALLY_PAID"

    await record_audit(
        session,
        action="SUPPLIER_PAYMENT",
        entity_type="supplier_invoice",
        entity_id=inv.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"amount": str(payload.amount), "status": inv.status},
        request=request,
    )
    await session.commit()
    return {"payment_id": str(pay.id), "invoice_status": inv.status, "amount_paid": str(inv.amount_paid)}


@router.post("/expenses", status_code=status.HTTP_201_CREATED)
async def record_expense(
    payload: ExpenseCreate,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("finance:ledger:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict:
    exp = Expense(
        company_id=ctx.company_id,
        branch_id=payload.branch_id,
        account_id=payload.account_id,
        category=payload.category.strip(),
        description=payload.description.strip(),
        expense_date=payload.expense_date,
        amount=payload.amount,
    )
    session.add(exp)
    await session.commit()
    return {"id": str(exp.id), "amount": str(exp.amount), "category": exp.category}


@router.post("/budgets", status_code=status.HTTP_201_CREATED)
async def create_budget(
    payload: BudgetCreate,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("finance:ledger:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict:
    total = sum((line.allocated_amount for line in payload.lines), Decimal("0.0000"))
    budget = Budget(
        company_id=ctx.company_id,
        branch_id=payload.branch_id,
        fiscal_year=payload.fiscal_year,
        name=payload.name.strip(),
        total_allocated=total,
    )
    session.add(budget)
    await session.flush()
    for line in payload.lines:
        session.add(
            BudgetLine(
                budget_id=budget.id,
                account_id=line.account_id,
                allocated_amount=line.allocated_amount,
            )
        )
    await session.commit()
    return {"id": str(budget.id), "total_allocated": str(budget.total_allocated)}


@router.get("/profit-and-loss", response_model=ProfitAndLossOut)
async def get_profit_and_loss(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("finance:ledger:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProfitAndLossOut:
    """Compute real Profit & Loss and key ledger balances directly from posted JournalEntryLines."""
    entries = (
        await session.execute(
            select(JournalEntry)
            .where(JournalEntry.company_id == ctx.company_id)
            .options(selectinload(JournalEntry.lines).selectinload(JournalEntryLine.account))
        )
    ).scalars().all()

    revenue = Decimal("0.0000")
    expenses = Decimal("0.0000")
    assets = Decimal("0.0000")
    liabilities = Decimal("0.0000")

    for je in entries:
        for line in je.lines:
            atype = line.account.account_type
            if atype == AccountType.REVENUE.value:
                revenue += line.credit_amount - line.debit_amount
            elif atype == AccountType.EXPENSE.value:
                expenses += line.debit_amount - line.credit_amount
            elif atype == AccountType.ASSET.value:
                assets += line.debit_amount - line.credit_amount
            elif atype == AccountType.LIABILITY.value:
                liabilities += line.credit_amount - line.debit_amount

    return ProfitAndLossOut(
        total_revenue=revenue.quantize(Decimal("0.0001")),
        total_expenses=expenses.quantize(Decimal("0.0001")),
        net_profit=(revenue - expenses).quantize(Decimal("0.0001")),
        total_assets_debit_net=assets.quantize(Decimal("0.0001")),
        total_liabilities_credit_net=liabilities.quantize(Decimal("0.0001")),
        journal_entries_count=len(entries),
    )
