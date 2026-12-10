"""Immutable audit log read-only API (/api/v1/audit)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.pagination import PaginatedResponse
from app.models.auth import AuditLog
from app.modules.auth.dependencies import CurrentUserContext, require_permissions

router = APIRouter(prefix="/audit", tags=["Audit Logs"])


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    company_id: UUID | None
    actor_user_id: UUID | None
    actor_email: str | None
    action: str
    entity_type: str
    entity_id: str | None
    branch_id: UUID | None
    warehouse_id: UUID | None
    before_data: dict | None
    after_data: dict | None
    metadata_json: dict | None
    ip_address: str | None
    request_id: str | None
    created_at: datetime


@router.get(
    "",
    response_model=PaginatedResponse[AuditLogOut],
    summary="List immutable audit log records for the current company",
)
async def list_audit_logs(
    ctx: Annotated[CurrentUserContext, Depends(require_permissions("audit:log:read"))],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    action: str | None = Query(default=None, max_length=64),
    entity_type: str | None = Query(default=None, max_length=80),
    actor_email: str | None = Query(default=None, max_length=255),
) -> PaginatedResponse[AuditLogOut]:
    base_filter = [AuditLog.company_id == ctx.company_id]
    if action:
        base_filter.append(AuditLog.action == action.strip().upper())
    if entity_type:
        base_filter.append(AuditLog.entity_type == entity_type.strip().lower())
    if actor_email:
        base_filter.append(AuditLog.actor_email.ilike(f"%{actor_email.strip()}%"))

    total = int(
        (await session.execute(select(func.count(AuditLog.id)).where(*base_filter))).scalar_one()
    )
    rows = (
        await session.execute(
            select(AuditLog)
            .where(*base_filter)
            .order_by(AuditLog.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()

    return PaginatedResponse[AuditLogOut].build(
        items=[AuditLogOut.model_validate(row) for row in rows],
        total_items=total,
        page=page,
        page_size=page_size,
    )
