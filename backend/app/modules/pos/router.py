"""Module 09, 10 & 11 — Prescriptions, Pharmacist Review & Pharmacy POS Checkout (Workflow D)."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db_session
from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    NotFoundError,
    StateTransitionError,
)
from app.models.inventory import LocationType, StockTransactionType
from app.models.pharmacy import (
    CashierShift,
    DispensingRecord,
    Payment,
    Prescription,
    PrescriptionItem,
    PrescriptionStatus,
    Sale,
    SaleItem,
    SalesReturn,
    SalesReturnItem,
    SaleStatus,
)
from app.models.products import Product
from app.modules.audit.service import record_audit
from app.modules.auth.dependencies import (
    CurrentUserContext,
    assert_branch_access,
    require_permissions,
)
from app.modules.inventory.service import allocate_fefo, post_stock_movement

prescriptions_router = APIRouter(prefix="/prescriptions", tags=["Prescriptions & Dispensing"])
pos_router = APIRouter(prefix="/pos", tags=["Pharmacy POS & Sales"])


class RxItemIn(BaseModel):
    product_id: UUID
    quantity_prescribed: Decimal = Field(gt=Decimal("0"))


class PrescriptionCreate(BaseModel):
    branch_id: UUID
    prescription_number: str = Field(min_length=3, max_length=40)
    patient_reference_code: str = Field(min_length=3, max_length=64)
    prescriber_name: str = Field(min_length=2, max_length=150)
    prescriber_license: str = Field(min_length=3, max_length=80)
    document_key: str | None = None
    items: list[RxItemIn] = Field(min_length=1)


class RxReviewIn(BaseModel):
    approved: bool
    review_notes: str = Field(min_length=3, max_length=500)


class PrescriptionItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    quantity_prescribed: Decimal
    quantity_dispensed: Decimal


class PrescriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    branch_id: UUID
    prescription_number: str
    patient_reference_code: str
    prescriber_name: str
    prescriber_license: str
    status: str
    reviewed_at: datetime | None
    review_notes: str | None
    items: list[PrescriptionItemOut]


class ShiftOpenIn(BaseModel):
    branch_id: UUID
    opening_cash: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))


class ShiftCloseIn(BaseModel):
    counted_cash: Decimal = Field(ge=Decimal("0"))


class ShiftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    branch_id: UUID
    opening_cash: Decimal
    expected_cash: Decimal
    counted_cash: Decimal | None
    status: str
    opened_at: datetime
    closed_at: datetime | None


class PosCartLineIn(BaseModel):
    product_id: UUID
    quantity: Decimal = Field(gt=Decimal("0"))
    unit_price_override: Decimal | None = Field(default=None, ge=Decimal("0"))


class PosCheckoutIn(BaseModel):
    branch_id: UUID
    invoice_number: str = Field(min_length=3, max_length=40)
    cashier_shift_id: UUID | None = None
    prescription_id: UUID | None = None
    discount_amount: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))
    tax_rate_pct: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("30"))
    payment_method: str = Field(default="CARD")
    payment_reference: str | None = None
    items: list[PosCartLineIn] = Field(min_length=1)


class SaleItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    batch_id: UUID
    quantity: Decimal
    unit_price: Decimal
    unit_cost: Decimal
    line_total: Decimal


class SaleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    branch_id: UUID
    prescription_id: UUID | None
    invoice_number: str
    subtotal_amount: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    status: str
    created_at: datetime
    items: list[SaleItemOut]


class SalesReturnIn(BaseModel):
    return_number: str = Field(min_length=3, max_length=40)
    reason: str = Field(min_length=5, max_length=500)


# =============================================================================
# PRESCRIPTIONS (Pharmacist Controlled Review — Zero Autonomous Clinical Advice)
# =============================================================================
@prescriptions_router.get("", response_model=list[PrescriptionOut])
async def list_prescriptions(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("prescription:record:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[PrescriptionOut]:
    filters = [Prescription.company_id == ctx.company_id]
    if not ctx.has_company_scope and ctx.allowed_branch_ids:
        filters.append(Prescription.branch_id.in_(ctx.allowed_branch_ids))
    rows = (
        await session.execute(
            select(Prescription)
            .where(*filters)
            .options(selectinload(Prescription.items))
            .order_by(Prescription.created_at.desc())
        )
    ).scalars().all()
    return [PrescriptionOut.model_validate(r) for r in rows]


@prescriptions_router.post("", response_model=PrescriptionOut, status_code=status.HTTP_201_CREATED)
async def register_prescription(
    payload: PrescriptionCreate,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("prescription:record:dispense"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PrescriptionOut:
    assert_branch_access(ctx, payload.branch_id)
    rx = Prescription(
        company_id=ctx.company_id,
        branch_id=payload.branch_id,
        prescription_number=payload.prescription_number.strip().upper(),
        patient_reference_code=payload.patient_reference_code.strip(),
        prescriber_name=payload.prescriber_name.strip(),
        prescriber_license=payload.prescriber_license.strip(),
        document_key=payload.document_key,
        status=PrescriptionStatus.PENDING_REVIEW.value,
    )
    session.add(rx)
    await session.flush()
    for item in payload.items:
        session.add(
            PrescriptionItem(
                prescription_id=rx.id,
                product_id=item.product_id,
                quantity_prescribed=item.quantity_prescribed,
            )
        )
    await session.commit()
    reloaded = (
        await session.execute(
            select(Prescription)
            .where(Prescription.id == rx.id)
            .options(selectinload(Prescription.items))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return PrescriptionOut.model_validate(reloaded)


@prescriptions_router.post("/{prescription_id}/review", response_model=PrescriptionOut)
async def review_prescription(
    prescription_id: UUID,
    payload: RxReviewIn,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("prescription:record:dispense"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> PrescriptionOut:
    """Licensed pharmacist reviews and authorizes or rejects prescription dispensing."""
    rx = (
        await session.execute(
            select(Prescription)
            .where(Prescription.id == prescription_id, Prescription.company_id == ctx.company_id)
            .options(selectinload(Prescription.items))
        )
    ).scalar_one_or_none()
    if rx is None:
        raise NotFoundError("Prescription not found.")
    assert_branch_access(ctx, rx.branch_id)
    if rx.status != PrescriptionStatus.PENDING_REVIEW.value:
        raise StateTransitionError(f"Prescription already reviewed (status: '{rx.status}').")

    rx.status = PrescriptionStatus.APPROVED.value if payload.approved else PrescriptionStatus.REJECTED.value
    rx.reviewed_by_user_id = ctx.user.id
    rx.reviewed_at = datetime.now(UTC)
    rx.review_notes = payload.review_notes

    await record_audit(
        session,
        action="PRESCRIPTION_REVIEW",
        entity_type="prescription",
        entity_id=rx.id,
        company_id=ctx.company_id,
        branch_id=rx.branch_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"status": rx.status},
        request=request,
    )
    await session.commit()
    return PrescriptionOut.model_validate(rx)


# =============================================================================
# PHARMACY POS — SHIFTS, WORKFLOW D CHECKOUT & REFUNDS
# =============================================================================
@pos_router.post("/shifts/open", response_model=ShiftOut, status_code=status.HTTP_201_CREATED)
async def open_cashier_shift(
    payload: ShiftOpenIn,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("pos:sale:create"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ShiftOut:
    assert_branch_access(ctx, payload.branch_id)
    shift = CashierShift(
        company_id=ctx.company_id,
        branch_id=payload.branch_id,
        cashier_user_id=ctx.user.id,
        opening_cash=payload.opening_cash,
        expected_cash=payload.opening_cash,
        status="OPEN",
    )
    session.add(shift)
    await session.commit()
    await session.refresh(shift)
    return ShiftOut.model_validate(shift)


@pos_router.post("/shifts/{shift_id}/close", response_model=ShiftOut)
async def close_cashier_shift(
    shift_id: UUID,
    payload: ShiftCloseIn,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("pos:sale:create"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ShiftOut:
    shift = (
        await session.execute(
            select(CashierShift).where(
                CashierShift.id == shift_id, CashierShift.company_id == ctx.company_id
            )
        )
    ).scalar_one_or_none()
    if shift is None:
        raise NotFoundError("Cashier shift not found.")
    assert_branch_access(ctx, shift.branch_id)
    if shift.status != "OPEN":
        raise StateTransitionError("Cashier shift is already closed.")
    shift.counted_cash = payload.counted_cash
    shift.status = "CLOSED"
    shift.closed_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(shift)
    return ShiftOut.model_validate(shift)


@pos_router.get("/sales", response_model=list[SaleOut])
async def list_sales(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("pos:sale:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[SaleOut]:
    filters = [Sale.company_id == ctx.company_id]
    if not ctx.has_company_scope and ctx.allowed_branch_ids:
        filters.append(Sale.branch_id.in_(ctx.allowed_branch_ids))
    rows = (
        await session.execute(
            select(Sale)
            .where(*filters)
            .options(selectinload(Sale.items))
            .order_by(Sale.created_at.desc())
            .limit(100)
        )
    ).scalars().all()
    return [SaleOut.model_validate(r) for r in rows]


@pos_router.post("/sales", response_model=SaleOut, status_code=status.HTTP_201_CREATED)
async def checkout_pos_sale(
    payload: PosCheckoutIn,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("pos:sale:create"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SaleOut:
    """Workflow D: Atomic pharmacy POS sale with FEFO allocation, Rx gate & ledger deduction."""
    assert_branch_access(ctx, payload.branch_id)

    rx: Prescription | None = None
    if payload.prescription_id is not None:
        rx = (
            await session.execute(
                select(Prescription)
                .where(
                    Prescription.id == payload.prescription_id,
                    Prescription.company_id == ctx.company_id,
                    Prescription.branch_id == payload.branch_id,
                )
                .options(selectinload(Prescription.items))
            )
        ).scalar_one_or_none()
        if rx is None:
            raise NotFoundError("Prescription not found at this branch.")
        if rx.status != PrescriptionStatus.APPROVED.value:
            raise ConflictError(
                "Prescription must be APPROVED by a licensed pharmacist before dispensing.",
                error_code="PRESCRIPTION_NOT_APPROVED",
            )

    if payload.discount_amount > Decimal("0") and not ctx.has_permission("pos:sale:refund"):
        raise ConflictError(
            "Discount authorization permission (pos:sale:refund) is required.",
            error_code="DISCOUNT_UNAUTHORIZED",
        )

    sale = Sale(
        company_id=ctx.company_id,
        branch_id=payload.branch_id,
        cashier_shift_id=payload.cashier_shift_id,
        prescription_id=rx.id if rx else None,
        invoice_number=payload.invoice_number.strip().upper(),
        subtotal_amount=Decimal("0.0000"),
        discount_amount=payload.discount_amount,
        tax_amount=Decimal("0.0000"),
        total_amount=Decimal("0.0000"),
        status=SaleStatus.COMPLETED.value,
        cashier_user_id=ctx.user.id,
    )
    session.add(sale)
    await session.flush()

    subtotal = Decimal("0.0000")
    for line in payload.items:
        prod = (
            await session.execute(
                select(Product).where(
                    Product.id == line.product_id,
                    Product.company_id == ctx.company_id,
                    Product.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if prod is None:
            raise NotFoundError(f"Product '{line.product_id}' not found.")

        # Enforce strict prescription gate for Rx / Controlled medicines
        if prod.requires_prescription or prod.is_controlled_substance:
            if rx is None:
                raise ConflictError(
                    f"Product '{prod.sku}' requires a pharmacist-approved prescription.",
                    error_code="PRESCRIPTION_REQUIRED",
                )
            rx_item = next((ri for ri in rx.items if ri.product_id == prod.id), None)
            if rx_item is None or (rx_item.quantity_dispensed + line.quantity) > rx_item.quantity_prescribed:
                raise ConflictError(
                    f"Quantity exceeds prescribed allowance for '{prod.sku}'.",
                    error_code="PRESCRIPTION_LIMIT_EXCEEDED",
                )
            rx_item.quantity_dispensed += line.quantity

        unit_price = line.unit_price_override if line.unit_price_override is not None else prod.unit_sell_price
        slices = await allocate_fefo(
            session,
            company_id=ctx.company_id,
            product_id=prod.id,
            location_type=LocationType.BRANCH,
            location_id=payload.branch_id,
            quantity_needed=line.quantity,
        )
        for sl in slices:
            line_total = (sl.quantity * unit_price).quantize(Decimal("0.0001"))
            subtotal += line_total
            await post_stock_movement(
                session,
                company_id=ctx.company_id,
                product_id=prod.id,
                batch_id=sl.batch_id,
                location_type=LocationType.BRANCH,
                location_id=payload.branch_id,
                transaction_type=StockTransactionType.POS_SALE,
                quantity_delta=-sl.quantity,
                bucket="ON_HAND",
                unit_cost=sl.unit_cost,
                reference_type="pos_sale",
                reference_id=sale.id,
                actor_user_id=ctx.user.id,
                reason=f"POS Invoice {sale.invoice_number}",
            )
            session.add(
                SaleItem(
                    sale_id=sale.id,
                    product_id=prod.id,
                    batch_id=sl.batch_id,
                    quantity=sl.quantity,
                    unit_price=unit_price,
                    unit_cost=sl.unit_cost,
                    line_total=line_total,
                )
            )
            if rx is not None and (prod.requires_prescription or prod.is_controlled_substance):
                session.add(
                    DispensingRecord(
                        company_id=ctx.company_id,
                        branch_id=payload.branch_id,
                        prescription_id=rx.id,
                        sale_id=sale.id,
                        product_id=prod.id,
                        batch_id=sl.batch_id,
                        quantity_dispensed=sl.quantity,
                        pharmacist_user_id=ctx.user.id,
                    )
                )

    if payload.discount_amount > subtotal:
        raise DomainValidationError("Discount cannot exceed sale subtotal.")

    taxable = subtotal - payload.discount_amount
    tax_amount = (taxable * (payload.tax_rate_pct / Decimal("100"))).quantize(Decimal("0.0001"))
    total_amount = (taxable + tax_amount).quantize(Decimal("0.0001"))

    sale.subtotal_amount = subtotal
    sale.tax_amount = tax_amount
    sale.total_amount = total_amount

    session.add(
        Payment(
            company_id=ctx.company_id,
            sale_id=sale.id,
            payment_method=payload.payment_method.upper(),
            amount=total_amount,
            reference_number=payload.payment_reference,
        )
    )

    if payload.cashier_shift_id is not None and payload.payment_method.upper() == "CASH":
        shift = (
            await session.execute(
                select(CashierShift).where(CashierShift.id == payload.cashier_shift_id)
            )
        ).scalar_one_or_none()
        if shift is not None and shift.status == "OPEN":
            shift.expected_cash += total_amount

    if rx is not None and all(ri.quantity_dispensed >= ri.quantity_prescribed for ri in rx.items):
        rx.status = PrescriptionStatus.DISPENSED.value

    await record_audit(
        session,
        action="POS_SALE",
        entity_type="sale",
        entity_id=sale.id,
        company_id=ctx.company_id,
        branch_id=payload.branch_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"invoice_number": sale.invoice_number, "total_amount": str(total_amount)},
        request=request,
    )
    await session.commit()

    reloaded = (
        await session.execute(
            select(Sale)
            .where(Sale.id == sale.id)
            .options(selectinload(Sale.items))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return SaleOut.model_validate(reloaded)


@pos_router.post("/sales/{sale_id}/return", status_code=status.HTTP_201_CREATED)
async def refund_pos_sale(
    sale_id: UUID,
    payload: SalesReturnIn,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("pos:sale:refund"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> dict:
    """Process full pharmacy sales return placing returned pharmaceutical items into QUARANTINE."""
    sale = (
        await session.execute(
            select(Sale)
            .where(Sale.id == sale_id, Sale.company_id == ctx.company_id)
            .options(selectinload(Sale.items))
        )
    ).scalar_one_or_none()
    if sale is None:
        raise NotFoundError("Sale invoice not found.")
    assert_branch_access(ctx, sale.branch_id)
    if sale.status == SaleStatus.REFUNDED.value:
        raise StateTransitionError("Sale has already been refunded.")

    ret = SalesReturn(
        company_id=ctx.company_id,
        branch_id=sale.branch_id,
        sale_id=sale.id,
        return_number=payload.return_number.strip().upper(),
        refund_amount=sale.total_amount,
        reason=payload.reason,
        authorized_by_user_id=ctx.user.id,
    )
    session.add(ret)
    await session.flush()

    for item in sale.items:
        session.add(
            SalesReturnItem(
                sales_return_id=ret.id,
                product_id=item.product_id,
                batch_id=item.batch_id,
                quantity=item.quantity,
                refund_line_amount=item.line_total,
            )
        )
        # Returned medicines enter QUARANTINE for pharmaceutical safety inspection
        await post_stock_movement(
            session,
            company_id=ctx.company_id,
            product_id=item.product_id,
            batch_id=item.batch_id,
            location_type=LocationType.BRANCH,
            location_id=sale.branch_id,
            transaction_type=StockTransactionType.POS_RETURN,
            quantity_delta=item.quantity,
            bucket="QUARANTINE",
            unit_cost=item.unit_cost,
            reference_type="sales_return",
            reference_id=ret.id,
            actor_user_id=ctx.user.id,
            reason=f"Sales return {ret.return_number}: {payload.reason}",
        )

    sale.status = SaleStatus.REFUNDED.value
    await record_audit(
        session,
        action="POS_RETURN",
        entity_type="sales_return",
        entity_id=ret.id,
        company_id=ctx.company_id,
        branch_id=sale.branch_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"return_number": ret.return_number, "refund_amount": str(ret.refund_amount)},
        request=request,
    )
    await session.commit()
    return {"id": str(ret.id), "return_number": ret.return_number, "refund_amount": str(ret.refund_amount)}
