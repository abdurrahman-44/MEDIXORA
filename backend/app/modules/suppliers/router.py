"""Supplier registration, profile, and compliance verification API (/api/v1/suppliers)."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db_session
from app.core.exceptions import ConflictError, NotFoundError, StateTransitionError
from app.core.pagination import PaginatedResponse
from app.models.suppliers import (
    Supplier,
    SupplierVerification,
    SupplierVerificationStatus,
    VerificationOutcome,
)
from app.modules.audit.service import record_audit
from app.modules.auth.dependencies import CurrentUserContext, require_permissions
from app.modules.suppliers.schemas import (
    SupplierCreate,
    SupplierOut,
    SupplierStatusTransition,
    SupplierUpdate,
    SupplierVerificationCreate,
    SupplierVerificationOut,
)

router = APIRouter(prefix="/suppliers", tags=["Suppliers & Verification"])

ALLOWED_SUPPLIER_TRANSITIONS: dict[str, set[str]] = {
    SupplierVerificationStatus.PENDING.value: {
        SupplierVerificationStatus.VERIFIED.value,
        SupplierVerificationStatus.REJECTED.value,
        SupplierVerificationStatus.SUSPENDED.value,
    },
    SupplierVerificationStatus.VERIFIED.value: {
        SupplierVerificationStatus.SUSPENDED.value,
    },
    SupplierVerificationStatus.SUSPENDED.value: {
        SupplierVerificationStatus.VERIFIED.value,
        SupplierVerificationStatus.REJECTED.value,
    },
    SupplierVerificationStatus.REJECTED.value: {
        SupplierVerificationStatus.PENDING.value,
    },
}


@router.get("", response_model=PaginatedResponse[SupplierOut])
async def list_suppliers(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("procurement:supplier:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    supplier_type: Annotated[str | None, Query()] = None,
    verification_status: Annotated[str | None, Query()] = None,
    is_active: Annotated[bool | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
) -> PaginatedResponse[SupplierOut]:
    filters = [Supplier.company_id == ctx.company_id, Supplier.deleted_at.is_(None)]
    if supplier_type:
        filters.append(Supplier.supplier_type == supplier_type.upper())
    if verification_status:
        filters.append(Supplier.verification_status == verification_status.upper())
    if is_active is not None:
        filters.append(Supplier.is_active == is_active)
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                Supplier.code.ilike(pattern),
                Supplier.name.ilike(pattern),
                Supplier.legal_name.ilike(pattern),
                Supplier.license_number.ilike(pattern),
                Supplier.city.ilike(pattern),
            )
        )

    total = int((await session.execute(select(func.count(Supplier.id)).where(*filters))).scalar_one())
    rows = (
        await session.execute(
            select(Supplier)
            .where(*filters)
            .options(selectinload(Supplier.verifications))
            .order_by(Supplier.code.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    return PaginatedResponse[SupplierOut].build(
        items=[SupplierOut.model_validate(r) for r in rows],
        total_items=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=SupplierOut, status_code=status.HTTP_201_CREATED)
async def create_supplier(
    payload: SupplierCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("procurement:supplier:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SupplierOut:
    code = payload.code.strip().upper()
    dup = (
        await session.execute(
            select(Supplier.id).where(Supplier.company_id == ctx.company_id, Supplier.code == code)
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"Supplier code '{code}' already exists.")

    supplier = Supplier(
        company_id=ctx.company_id,
        code=code,
        name=payload.name.strip(),
        legal_name=payload.legal_name.strip(),
        supplier_type=payload.supplier_type.value,
        tax_id=payload.tax_id,
        license_number=payload.license_number,
        contact_name=payload.contact_name,
        email=str(payload.email) if payload.email else None,
        phone=payload.phone,
        address=payload.address,
        city=payload.city,
        country=payload.country,
        payment_terms_days=payload.payment_terms_days,
        currency_code=payload.currency_code.upper(),
        verification_status=SupplierVerificationStatus.PENDING.value,
        notes=payload.notes,
    )
    session.add(supplier)
    await session.flush()

    await record_audit(
        session,
        action="CREATE",
        entity_type="supplier",
        entity_id=supplier.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={
            "code": supplier.code,
            "name": supplier.name,
            "verification_status": supplier.verification_status,
        },
        request=request,
    )
    await session.commit()

    reloaded = (
        await session.execute(
            select(Supplier)
            .where(Supplier.id == supplier.id)
            .options(selectinload(Supplier.verifications))
        )
    ).scalar_one()
    return SupplierOut.model_validate(reloaded)


@router.get("/{supplier_id}", response_model=SupplierOut)
async def get_supplier(
    supplier_id: UUID,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("procurement:supplier:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SupplierOut:
    supplier = (
        await session.execute(
            select(Supplier)
            .where(
                Supplier.id == supplier_id,
                Supplier.company_id == ctx.company_id,
                Supplier.deleted_at.is_(None),
            )
            .options(selectinload(Supplier.verifications))
        )
    ).scalar_one_or_none()
    if supplier is None:
        raise NotFoundError("Supplier not found.")
    return SupplierOut.model_validate(supplier)


@router.patch("/{supplier_id}", response_model=SupplierOut)
async def update_supplier(
    supplier_id: UUID,
    payload: SupplierUpdate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("procurement:supplier:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SupplierOut:
    supplier = (
        await session.execute(
            select(Supplier)
            .where(
                Supplier.id == supplier_id,
                Supplier.company_id == ctx.company_id,
                Supplier.deleted_at.is_(None),
            )
            .options(selectinload(Supplier.verifications))
        )
    ).scalar_one_or_none()
    if supplier is None:
        raise NotFoundError("Supplier not found.")

    updates = payload.model_dump(exclude_unset=True)
    if "supplier_type" in updates and updates["supplier_type"] is not None:
        updates["supplier_type"] = updates["supplier_type"].value
    if "currency_code" in updates and updates["currency_code"] is not None:
        updates["currency_code"] = updates["currency_code"].upper()

    before = {k: str(getattr(supplier, k)) for k in updates}
    for field, value in updates.items():
        setattr(supplier, field, value)

    await record_audit(
        session,
        action="UPDATE",
        entity_type="supplier",
        entity_id=supplier.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data=before,
        after_data={k: str(v) for k, v in updates.items()},
        request=request,
    )
    await session.commit()
    await session.refresh(supplier)
    return SupplierOut.model_validate(supplier)


@router.post(
    "/{supplier_id}/verifications",
    response_model=SupplierVerificationOut,
    status_code=status.HTTP_201_CREATED,
)
async def record_supplier_verification(
    supplier_id: UUID,
    payload: SupplierVerificationCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("procurement:supplier:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SupplierVerificationOut:
    supplier = (
        await session.execute(
            select(Supplier).where(
                Supplier.id == supplier_id,
                Supplier.company_id == ctx.company_id,
                Supplier.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if supplier is None:
        raise NotFoundError("Supplier not found.")

    record = SupplierVerification(
        company_id=ctx.company_id,
        supplier_id=supplier.id,
        verification_type=payload.verification_type.value,
        certificate_number=payload.certificate_number,
        issuing_authority=payload.issuing_authority,
        outcome=payload.outcome.value,
        verified_by_user_id=ctx.user.id,
        expires_at=payload.expires_at,
        document_key=payload.document_key,
        findings=payload.findings,
    )
    session.add(record)

    prev_status = supplier.verification_status
    if payload.outcome == VerificationOutcome.PASSED:
        supplier.verification_status = SupplierVerificationStatus.VERIFIED.value
    elif payload.outcome == VerificationOutcome.FAILED:
        supplier.verification_status = (
            SupplierVerificationStatus.SUSPENDED.value
            if prev_status == SupplierVerificationStatus.VERIFIED.value
            else SupplierVerificationStatus.REJECTED.value
        )

    await session.flush()
    await record_audit(
        session,
        action="SUPPLIER_VERIFICATION",
        entity_type="supplier",
        entity_id=supplier.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data={"verification_status": prev_status},
        after_data={
            "verification_status": supplier.verification_status,
            "verification_type": record.verification_type,
            "outcome": record.outcome,
        },
        request=request,
    )
    await session.commit()
    await session.refresh(record)
    return SupplierVerificationOut.model_validate(record)


@router.patch("/{supplier_id}/status", response_model=SupplierOut)
async def transition_supplier_status(
    supplier_id: UUID,
    payload: SupplierStatusTransition,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("procurement:supplier:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SupplierOut:
    supplier = (
        await session.execute(
            select(Supplier)
            .where(
                Supplier.id == supplier_id,
                Supplier.company_id == ctx.company_id,
                Supplier.deleted_at.is_(None),
            )
            .options(selectinload(Supplier.verifications))
        )
    ).scalar_one_or_none()
    if supplier is None:
        raise NotFoundError("Supplier not found.")

    current = supplier.verification_status
    target = payload.verification_status.value
    if target not in ALLOWED_SUPPLIER_TRANSITIONS.get(current, set()):
        raise StateTransitionError(
            f"Invalid supplier verification transition from '{current}' to '{target}'.",
            details={"current_status": current, "target_status": target},
        )

    supplier.verification_status = target
    await record_audit(
        session,
        action="STATUS_TRANSITION",
        entity_type="supplier",
        entity_id=supplier.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data={"verification_status": current},
        after_data={"verification_status": target, "reason": payload.reason},
        request=request,
    )
    await session.commit()
    await session.refresh(supplier)
    return SupplierOut.model_validate(supplier)


@router.delete("/{supplier_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_supplier(
    supplier_id: UUID,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("procurement:supplier:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    supplier = (
        await session.execute(
            select(Supplier).where(
                Supplier.id == supplier_id,
                Supplier.company_id == ctx.company_id,
                Supplier.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if supplier is None:
        raise NotFoundError("Supplier not found.")
    supplier.deleted_at = datetime.now(UTC)
    supplier.is_active = False
    await record_audit(
        session,
        action="DELETE",
        entity_type="supplier",
        entity_id=supplier.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        before_data={"code": supplier.code},
        request=request,
    )
    await session.commit()
