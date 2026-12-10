"""Immutable compliance audit logging service."""

from typing import Any
from uuid import UUID

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth import AuditLog

REDACTED_KEYS = frozenset({"password", "password_hash", "refresh_token", "access_token", "secret"})


def _sanitize_snapshot(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if data is None:
        return None
    sanitized: dict[str, Any] = {}
    for key, value in data.items():
        if key.lower() in REDACTED_KEYS:
            sanitized[key] = "[REDACTED]"
        elif isinstance(value, UUID):
            sanitized[key] = str(value)
        elif hasattr(value, "isoformat"):
            sanitized[key] = value.isoformat()
        elif isinstance(value, dict):
            sanitized[key] = _sanitize_snapshot(value)
        else:
            sanitized[key] = value
    return sanitized


async def record_audit(
    session: AsyncSession,
    *,
    action: str,
    entity_type: str,
    entity_id: str | UUID | None = None,
    company_id: UUID | None = None,
    actor_user_id: UUID | None = None,
    actor_email: str | None = None,
    branch_id: UUID | None = None,
    warehouse_id: UUID | None = None,
    before_data: dict[str, Any] | None = None,
    after_data: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
    request: Request | None = None,
) -> AuditLog:
    """Append an immutable audit log entry within the current database transaction."""
    ip_address: str | None = None
    request_id: str | None = None
    if request is not None:
        ip_address = request.client.host if request.client else None
        request_id = getattr(request.state, "request_id", None)

    entry = AuditLog(
        company_id=company_id,
        actor_user_id=actor_user_id,
        actor_email=actor_email,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        branch_id=branch_id,
        warehouse_id=warehouse_id,
        before_data=_sanitize_snapshot(before_data),
        after_data=_sanitize_snapshot(after_data),
        metadata_json=_sanitize_snapshot(metadata),
        ip_address=ip_address,
        request_id=request_id,
    )
    session.add(entry)
    return entry
