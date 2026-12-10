"""Module 03 — Quality Assurance, Quality Control, Batch Release, NCR/CAPA & Workflow E Product Recalls."""

from datetime import UTC, date, datetime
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
from app.models.inventory import (
    Batch,
    BatchStatus,
    InventoryBalance,
    StockTransactionType,
)
from app.models.quality import (
    ApprovalDecision,
    CapaRecord,
    InspectionStatus,
    NonConformance,
    ProductRecall,
    QualityApproval,
    QualityInspection,
    QualityTestResult,
    QuarantineRecord,
    RecallBatchItem,
    RecallStatus,
)
from app.modules.audit.service import record_audit
from app.modules.auth.dependencies import CurrentUserContext, require_permissions
from app.modules.inventory.service import post_stock_movement

router = APIRouter(prefix="/quality", tags=["Quality Assurance, QC & Recalls"])


# --- Schemas ---
class InspectionCreate(BaseModel):
    batch_id: UUID
    warehouse_id: UUID | None = None
    inspection_number: str = Field(min_length=3, max_length=40)
    inspection_type: str = Field(default="FINISHED_BATCH", max_length=32)
    summary_notes: str | None = None


class TestResultCreate(BaseModel):
    test_name: str = Field(min_length=2, max_length=120)
    specification_min: str | None = None
    specification_max: str | None = None
    observed_value: str = Field(min_length=1, max_length=120)
    unit: str | None = None
    passed: bool


class TestResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    test_name: str
    specification_min: str | None
    specification_max: str | None
    observed_value: str
    unit: str | None
    passed: bool
    recorded_at: datetime


class QualityDecisionIn(BaseModel):
    decision: ApprovalDecision
    rationale: str = Field(min_length=5, max_length=1000)


class QualityApprovalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    inspection_id: UUID
    batch_id: UUID
    decision: str
    approver_user_id: UUID
    rationale: str
    decided_at: datetime


class InspectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    batch_id: UUID
    warehouse_id: UUID | None
    inspection_number: str
    inspection_type: str
    status: str
    summary_notes: str | None
    created_at: datetime
    test_results: list[TestResultOut]
    approvals: list[QualityApprovalOut]


class NcrCreate(BaseModel):
    ncr_number: str = Field(min_length=3, max_length=40)
    batch_id: UUID | None = None
    inspection_id: UUID | None = None
    severity: str = Field(default="MAJOR")
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5)
    root_cause: str | None = None


class NcrOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    ncr_number: str
    batch_id: UUID | None
    severity: str
    title: str
    description: str
    root_cause: str | None
    status: str
    created_at: datetime


class CapaCreate(BaseModel):
    non_conformance_id: UUID
    capa_number: str = Field(min_length=3, max_length=40)
    action_type: str = Field(default="CORRECTIVE")
    action_plan: str = Field(min_length=5)
    due_date: date | None = None


class CapaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    non_conformance_id: UUID
    capa_number: str
    action_type: str
    action_plan: str
    due_date: date | None
    status: str
    verified_at: datetime | None


class RecallCreate(BaseModel):
    product_id: UUID
    recall_number: str = Field(min_length=3, max_length=40)
    severity_class: str = Field(default="CLASS_II")
    reason: str = Field(min_length=10)
    batch_ids: list[UUID] = Field(min_length=1)


class RecallReconcileIn(BaseModel):
    batch_id: UUID
    quantity_returned: Decimal = Field(ge=Decimal("0"))
    quantity_reconciled: Decimal = Field(ge=Decimal("0"))
    reconciliation_summary: str = Field(min_length=5)


class RecallBatchItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    batch_id: UUID
    quantity_blocked: Decimal
    quantity_returned: Decimal
    quantity_reconciled: Decimal
    affected_locations_json: list | None


class RecallOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    recall_number: str
    severity_class: str
    reason: str
    status: str
    initiated_at: datetime
    closed_at: datetime | None
    reconciliation_summary: str | None
    batch_items: list[RecallBatchItemOut]


# =============================================================================
# INSPECTIONS, LAB TESTS & AUTHORIZED BATCH RELEASE
# =============================================================================
@router.get("/inspections", response_model=list[InspectionOut])
async def list_inspections(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("quality:inspection:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[InspectionOut]:
    rows = (
        await session.execute(
            select(QualityInspection)
            .where(QualityInspection.company_id == ctx.company_id)
            .options(
                selectinload(QualityInspection.test_results),
                selectinload(QualityInspection.approvals),
            )
            .order_by(QualityInspection.created_at.desc())
        )
    ).scalars().all()
    return [InspectionOut.model_validate(r) for r in rows]


@router.post("/inspections", response_model=InspectionOut, status_code=status.HTTP_201_CREATED)
async def create_inspection(
    payload: InspectionCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("quality:inspection:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> InspectionOut:
    batch = (
        await session.execute(
            select(Batch).where(Batch.id == payload.batch_id, Batch.company_id == ctx.company_id)
        )
    ).scalar_one_or_none()
    if batch is None:
        raise NotFoundError("Batch not found.")

    insp_num = payload.inspection_number.strip().upper()
    dup = (
        await session.execute(
            select(QualityInspection.id).where(
                QualityInspection.company_id == ctx.company_id,
                QualityInspection.inspection_number == insp_num,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"Inspection '{insp_num}' already exists.")

    insp = QualityInspection(
        company_id=ctx.company_id,
        batch_id=batch.id,
        warehouse_id=payload.warehouse_id,
        inspection_number=insp_num,
        inspection_type=payload.inspection_type.upper(),
        status=InspectionStatus.IN_PROGRESS.value,
        inspector_user_id=ctx.user.id,
        summary_notes=payload.summary_notes,
    )
    session.add(insp)
    await session.flush()

    await record_audit(
        session,
        action="CREATE",
        entity_type="quality_inspection",
        entity_id=insp.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"inspection_number": insp.inspection_number, "batch_id": batch.id},
        request=request,
    )
    await session.commit()

    reloaded = (
        await session.execute(
            select(QualityInspection)
            .where(QualityInspection.id == insp.id)
            .options(
                selectinload(QualityInspection.test_results),
                selectinload(QualityInspection.approvals),
            )
        )
    ).scalar_one()
    return InspectionOut.model_validate(reloaded)


@router.post(
    "/inspections/{inspection_id}/tests",
    response_model=TestResultOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_lab_test_result(
    inspection_id: UUID,
    payload: TestResultCreate,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("quality:inspection:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TestResultOut:
    insp = (
        await session.execute(
            select(QualityInspection).where(
                QualityInspection.id == inspection_id,
                QualityInspection.company_id == ctx.company_id,
            )
        )
    ).scalar_one_or_none()
    if insp is None:
        raise NotFoundError("Quality inspection not found.")
    if insp.status in {InspectionStatus.PASSED.value, InspectionStatus.FAILED.value}:
        raise StateTransitionError("Cannot append lab tests to a finalized quality inspection.")

    test = QualityTestResult(
        inspection_id=insp.id,
        test_name=payload.test_name.strip(),
        specification_min=payload.specification_min,
        specification_max=payload.specification_max,
        observed_value=payload.observed_value.strip(),
        unit=payload.unit,
        passed=payload.passed,
        recorded_by_user_id=ctx.user.id,
    )
    session.add(test)
    await session.commit()
    await session.refresh(test)
    return TestResultOut.model_validate(test)


@router.post(
    "/inspections/{inspection_id}/decide",
    response_model=QualityApprovalOut,
    status_code=status.HTTP_201_CREATED,
)
async def decide_batch_quality_release(
    inspection_id: UUID,
    payload: QualityDecisionIn,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("quality:batch:release"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> QualityApprovalOut:
    """Authorized QA sign-off releasing an eligible batch from quarantine to saleable ON_HAND stock."""
    insp = (
        await session.execute(
            select(QualityInspection)
            .where(
                QualityInspection.id == inspection_id,
                QualityInspection.company_id == ctx.company_id,
            )
            .options(selectinload(QualityInspection.test_results))
        )
    ).scalar_one_or_none()
    if insp is None:
        raise NotFoundError("Quality inspection not found.")
    if insp.status in {InspectionStatus.PASSED.value, InspectionStatus.FAILED.value}:
        raise StateTransitionError("Inspection has already been decided.")

    batch = (
        await session.execute(
            select(Batch).where(Batch.id == insp.batch_id, Batch.company_id == ctx.company_id)
        )
    ).scalar_one()

    if batch.status == BatchStatus.RECALLED.value:
        raise StateTransitionError("Cannot release a recalled batch.")

    if payload.decision == ApprovalDecision.RELEASED:
        if not insp.test_results:
            raise DomainValidationError("At least one lab test result is required before releasing a batch.")
        if any(not t.passed for t in insp.test_results):
            raise ConflictError(
                "Cannot RELEASE batch when one or more laboratory tests failed.",
                error_code="QC_TESTS_FAILED",
            )
        insp.status = InspectionStatus.PASSED.value
        batch.status = BatchStatus.RELEASED.value
        batch.released_at = datetime.now(UTC)
        batch.released_by_user_id = ctx.user.id

        # Move all quarantined quantities of this batch to saleable ON_HAND atomically
        balances = (
            await session.execute(
                select(InventoryBalance)
                .where(
                    InventoryBalance.company_id == ctx.company_id,
                    InventoryBalance.batch_id == batch.id,
                    InventoryBalance.quantity_quarantined > 0,
                )
                .with_for_update()
            )
        ).scalars().all()
        for bal in balances:
            qty = bal.quantity_quarantined
            await post_stock_movement(
                session,
                company_id=ctx.company_id,
                product_id=batch.product_id,
                batch_id=batch.id,
                location_type=bal.location_type,
                location_id=bal.location_id,
                transaction_type=StockTransactionType.QC_RELEASE,
                quantity_delta=-qty,
                bucket="QUARANTINE",
                unit_cost=batch.unit_cost,
                reference_type="quality_inspection",
                reference_id=insp.id,
                actor_user_id=ctx.user.id,
                reason=f"QA release approval {insp.inspection_number}",
            )
            await post_stock_movement(
                session,
                company_id=ctx.company_id,
                product_id=batch.product_id,
                batch_id=batch.id,
                location_type=bal.location_type,
                location_id=bal.location_id,
                transaction_type=StockTransactionType.QC_RELEASE,
                quantity_delta=qty,
                bucket="ON_HAND",
                unit_cost=batch.unit_cost,
                reference_type="quality_inspection",
                reference_id=insp.id,
                actor_user_id=ctx.user.id,
                reason=f"QA release approval {insp.inspection_number}",
            )
    elif payload.decision == ApprovalDecision.REJECTED:
        insp.status = InspectionStatus.FAILED.value
        batch.status = BatchStatus.REJECTED.value
        session.add(
            QuarantineRecord(
                company_id=ctx.company_id,
                batch_id=batch.id,
                warehouse_id=insp.warehouse_id,
                quantity=batch.initial_quantity,
                reason=payload.rationale,
                status="ACTIVE",
                created_by_user_id=ctx.user.id,
            )
        )
    else:
        batch.status = BatchStatus.QUARANTINE.value

    approval = QualityApproval(
        company_id=ctx.company_id,
        inspection_id=insp.id,
        batch_id=batch.id,
        decision=payload.decision.value,
        approver_user_id=ctx.user.id,
        rationale=payload.rationale,
    )
    session.add(approval)
    await session.flush()

    await record_audit(
        session,
        action="QA_BATCH_DECISION",
        entity_type="batch",
        entity_id=batch.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"decision": payload.decision.value, "batch_status": batch.status},
        request=request,
    )
    await session.commit()
    await session.refresh(approval)
    return QualityApprovalOut.model_validate(approval)


# =============================================================================
# NON-CONFORMANCES & CAPA
# =============================================================================
@router.get("/non-conformances", response_model=list[NcrOut])
async def list_ncrs(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("quality:inspection:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[NcrOut]:
    rows = (
        await session.execute(
            select(NonConformance)
            .where(NonConformance.company_id == ctx.company_id)
            .order_by(NonConformance.created_at.desc())
        )
    ).scalars().all()
    return [NcrOut.model_validate(r) for r in rows]


@router.post("/non-conformances", response_model=NcrOut, status_code=status.HTTP_201_CREATED)
async def create_ncr(
    payload: NcrCreate,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("quality:inspection:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> NcrOut:
    ncr = NonConformance(
        company_id=ctx.company_id,
        batch_id=payload.batch_id,
        inspection_id=payload.inspection_id,
        ncr_number=payload.ncr_number.strip().upper(),
        severity=payload.severity.upper(),
        title=payload.title.strip(),
        description=payload.description,
        root_cause=payload.root_cause,
        reported_by_user_id=ctx.user.id,
    )
    session.add(ncr)
    await session.commit()
    await session.refresh(ncr)
    return NcrOut.model_validate(ncr)


@router.post("/capas", response_model=CapaOut, status_code=status.HTTP_201_CREATED)
async def create_capa(
    payload: CapaCreate,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("quality:inspection:write"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CapaOut:
    ncr = (
        await session.execute(
            select(NonConformance).where(
                NonConformance.id == payload.non_conformance_id,
                NonConformance.company_id == ctx.company_id,
            )
        )
    ).scalar_one_or_none()
    if ncr is None:
        raise NotFoundError("Non-conformance report not found.")
    ncr.status = "CAPA_ASSIGNED"
    capa = CapaRecord(
        company_id=ctx.company_id,
        non_conformance_id=ncr.id,
        capa_number=payload.capa_number.strip().upper(),
        action_type=payload.action_type.upper(),
        action_plan=payload.action_plan,
        owner_user_id=ctx.user.id,
        due_date=payload.due_date,
    )
    session.add(capa)
    await session.commit()
    await session.refresh(capa)
    return CapaOut.model_validate(capa)


# =============================================================================
# WORKFLOW E — PRODUCT RECALL MANAGEMENT (IMMEDIATE ENTERPRISE BLOCKING)
# =============================================================================
@router.get("/recalls", response_model=list[RecallOut])
async def list_recalls(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("quality:inspection:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[RecallOut]:
    rows = (
        await session.execute(
            select(ProductRecall)
            .where(ProductRecall.company_id == ctx.company_id)
            .options(selectinload(ProductRecall.batch_items))
            .order_by(ProductRecall.initiated_at.desc())
        )
    ).scalars().all()
    return [RecallOut.model_validate(r) for r in rows]


@router.post("/recalls", response_model=RecallOut, status_code=status.HTTP_201_CREATED)
async def initiate_product_recall(
    payload: RecallCreate,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("quality:recall:manage"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> RecallOut:
    """Initiate Workflow E: immediately mark batches RECALLED and block all stock across all sites."""
    recall_num = payload.recall_number.strip().upper()
    dup = (
        await session.execute(
            select(ProductRecall.id).where(
                ProductRecall.company_id == ctx.company_id,
                ProductRecall.recall_number == recall_num,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise ConflictError(f"Recall '{recall_num}' already exists.")

    recall = ProductRecall(
        company_id=ctx.company_id,
        product_id=payload.product_id,
        recall_number=recall_num,
        severity_class=payload.severity_class.upper(),
        reason=payload.reason,
        status=RecallStatus.ACTIVE.value,
        initiated_by_user_id=ctx.user.id,
    )
    session.add(recall)
    await session.flush()

    for bid in payload.batch_ids:
        batch = (
            await session.execute(
                select(Batch).where(
                    Batch.id == bid,
                    Batch.company_id == ctx.company_id,
                    Batch.product_id == payload.product_id,
                )
            )
        ).scalar_one_or_none()
        if batch is None:
            raise NotFoundError(f"Batch '{bid}' not found for product.")

        batch.status = BatchStatus.RECALLED.value

        # Block ALL on-hand & quarantined balances across every warehouse and pharmacy branch
        balances = (
            await session.execute(
                select(InventoryBalance)
                .where(
                    InventoryBalance.company_id == ctx.company_id,
                    InventoryBalance.batch_id == batch.id,
                )
                .with_for_update()
            )
        ).scalars().all()

        total_blocked = Decimal("0.0000")
        affected_locations: list[dict] = []
        for bal in balances:
            loc_blocked = Decimal("0.0000")
            # Clear reservations so recall immediately blocks all on-hand stock
            bal.quantity_reserved = Decimal("0.0000")
            if bal.quantity_on_hand > 0:
                qty = bal.quantity_on_hand
                await post_stock_movement(
                    session,
                    company_id=ctx.company_id,
                    product_id=batch.product_id,
                    batch_id=batch.id,
                    location_type=bal.location_type,
                    location_id=bal.location_id,
                    transaction_type=StockTransactionType.RECALL_BLOCK,
                    quantity_delta=-qty,
                    bucket="ON_HAND",
                    unit_cost=batch.unit_cost,
                    reference_type="product_recall",
                    reference_id=recall.id,
                    actor_user_id=ctx.user.id,
                    reason=f"Recall {recall.recall_number}: {payload.reason}",
                )
                await post_stock_movement(
                    session,
                    company_id=ctx.company_id,
                    product_id=batch.product_id,
                    batch_id=batch.id,
                    location_type=bal.location_type,
                    location_id=bal.location_id,
                    transaction_type=StockTransactionType.RECALL_BLOCK,
                    quantity_delta=qty,
                    bucket="RECALLED",
                    unit_cost=batch.unit_cost,
                    reference_type="product_recall",
                    reference_id=recall.id,
                    actor_user_id=ctx.user.id,
                    reason=f"Recall {recall.recall_number}",
                )
                loc_blocked += qty
            if bal.quantity_quarantined > 0:
                q_qty = bal.quantity_quarantined
                await post_stock_movement(
                    session,
                    company_id=ctx.company_id,
                    product_id=batch.product_id,
                    batch_id=batch.id,
                    location_type=bal.location_type,
                    location_id=bal.location_id,
                    transaction_type=StockTransactionType.RECALL_BLOCK,
                    quantity_delta=-q_qty,
                    bucket="QUARANTINE",
                    unit_cost=batch.unit_cost,
                    reference_type="product_recall",
                    reference_id=recall.id,
                    actor_user_id=ctx.user.id,
                    reason=f"Recall {recall.recall_number}",
                )
                await post_stock_movement(
                    session,
                    company_id=ctx.company_id,
                    product_id=batch.product_id,
                    batch_id=batch.id,
                    location_type=bal.location_type,
                    location_id=bal.location_id,
                    transaction_type=StockTransactionType.RECALL_BLOCK,
                    quantity_delta=q_qty,
                    bucket="RECALLED",
                    unit_cost=batch.unit_cost,
                    reference_type="product_recall",
                    reference_id=recall.id,
                    actor_user_id=ctx.user.id,
                    reason=f"Recall {recall.recall_number}",
                )
                loc_blocked += q_qty

            if loc_blocked > 0:
                total_blocked += loc_blocked
                affected_locations.append(
                    {
                        "location_type": bal.location_type,
                        "location_id": str(bal.location_id),
                        "quantity_blocked": str(loc_blocked),
                    }
                )

        session.add(
            RecallBatchItem(
                recall_id=recall.id,
                batch_id=batch.id,
                quantity_blocked=total_blocked,
                affected_locations_json=affected_locations,
            )
        )

    await record_audit(
        session,
        action="RECALL_INITIATED",
        entity_type="product_recall",
        entity_id=recall.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"recall_number": recall.recall_number, "batch_count": len(payload.batch_ids)},
        request=request,
    )
    await session.commit()

    reloaded = (
        await session.execute(
            select(ProductRecall)
            .where(ProductRecall.id == recall.id)
            .options(selectinload(ProductRecall.batch_items))
        )
    ).scalar_one()
    return RecallOut.model_validate(reloaded)


@router.post("/recalls/{recall_id}/reconcile", response_model=RecallOut)
async def reconcile_recall(
    recall_id: UUID,
    payload: RecallReconcileIn,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("quality:recall:manage"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> RecallOut:
    recall = (
        await session.execute(
            select(ProductRecall)
            .where(ProductRecall.id == recall_id, ProductRecall.company_id == ctx.company_id)
            .options(selectinload(ProductRecall.batch_items))
        )
    ).scalar_one_or_none()
    if recall is None:
        raise NotFoundError("Product recall not found.")
    if recall.status == RecallStatus.CLOSED.value:
        raise StateTransitionError("Recall is already closed.")

    item = next((i for i in recall.batch_items if i.batch_id == payload.batch_id), None)
    if item is None:
        raise NotFoundError("Batch is not part of this recall.")

    item.quantity_returned = payload.quantity_returned
    item.quantity_reconciled = payload.quantity_reconciled
    recall.reconciliation_summary = payload.reconciliation_summary
    recall.status = RecallStatus.RECONCILED.value

    await record_audit(
        session,
        action="RECALL_RECONCILED",
        entity_type="product_recall",
        entity_id=recall.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"status": recall.status, "reconciled": str(payload.quantity_reconciled)},
        request=request,
    )
    await session.commit()
    await session.refresh(recall)
    return RecallOut.model_validate(recall)


@router.post("/recalls/{recall_id}/close", response_model=RecallOut)
async def close_recall(
    recall_id: UUID,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("quality:recall:manage"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> RecallOut:
    recall = (
        await session.execute(
            select(ProductRecall)
            .where(ProductRecall.id == recall_id, ProductRecall.company_id == ctx.company_id)
            .options(selectinload(ProductRecall.batch_items))
        )
    ).scalar_one_or_none()
    if recall is None:
        raise NotFoundError("Product recall not found.")
    if recall.status != RecallStatus.RECONCILED.value:
        raise StateTransitionError("Recall must be RECONCILED before authorized closure.")

    recall.status = RecallStatus.CLOSED.value
    recall.closed_by_user_id = ctx.user.id
    recall.closed_at = datetime.now(UTC)
    await record_audit(
        session,
        action="RECALL_CLOSED",
        entity_type="product_recall",
        entity_id=recall.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        after_data={"status": recall.status},
        request=request,
    )
    await session.commit()
    await session.refresh(recall)
    return RecallOut.model_validate(recall)
