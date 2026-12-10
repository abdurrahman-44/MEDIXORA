"""FastAPI authentication, RBAC permission, and branch/warehouse scope dependencies."""

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import Settings, get_settings
from app.core.database import get_db_session
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.models.auth import Role, RolePermission, RoleScopeLevel, User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


def get_request_settings(request: Request) -> Settings:
    return getattr(request.app.state, "settings", get_settings())


@dataclass
class CurrentUserContext:
    """Resolved authenticated user identity, effective permissions, and location scope."""

    user: User
    company_id: UUID
    is_superuser: bool
    role_codes: set[str]
    permissions: set[str]
    has_company_scope: bool
    allowed_branch_ids: set[UUID]
    allowed_warehouse_ids: set[UUID]

    def has_permission(self, permission_code: str) -> bool:
        return self.is_superuser or permission_code in self.permissions

    def can_access_branch(self, branch_id: UUID) -> bool:
        return self.is_superuser or self.has_company_scope or branch_id in self.allowed_branch_ids

    def can_access_warehouse(self, warehouse_id: UUID) -> bool:
        return (
            self.is_superuser
            or self.has_company_scope
            or warehouse_id in self.allowed_warehouse_ids
        )


def assert_branch_access(ctx: CurrentUserContext, branch_id: UUID) -> None:
    """Enforce branch-level isolation at the service/endpoint boundary."""
    if not ctx.can_access_branch(branch_id):
        raise ForbiddenError(
            "You do not have access to this branch.",
            error_code="BRANCH_SCOPE_FORBIDDEN",
        )


def assert_warehouse_access(ctx: CurrentUserContext, warehouse_id: UUID) -> None:
    """Enforce warehouse-level isolation at the service/endpoint boundary."""
    if not ctx.can_access_warehouse(warehouse_id):
        raise ForbiddenError(
            "You do not have access to this warehouse.",
            error_code="WAREHOUSE_SCOPE_FORBIDDEN",
        )


async def resolve_user_context(session: AsyncSession, user: User) -> CurrentUserContext:
    """Load user's active roles, permissions, and company/branch/warehouse scopes."""
    stmt = (
        select(UserRole)
        .where(UserRole.user_id == user.id)
        .options(
            selectinload(UserRole.role)
            .selectinload(Role.role_permissions)
            .selectinload(RolePermission.permission)
        )
    )
    assignments = (await session.execute(stmt)).scalars().all()

    role_codes: set[str] = set()
    permissions: set[str] = set()
    allowed_branch_ids: set[UUID] = set()
    allowed_warehouse_ids: set[UUID] = set()
    has_company_scope = user.is_superuser

    for assignment in assignments:
        role = assignment.role
        if role is None or not role.is_active or role.deleted_at is not None:
            continue
        role_codes.add(role.code)
        for rp in role.role_permissions:
            if rp.permission is not None:
                permissions.add(rp.permission.code)

        if (
            role.scope_level == RoleScopeLevel.COMPANY
            and assignment.branch_id is None
            and assignment.warehouse_id is None
        ):
            has_company_scope = True
        if assignment.branch_id is not None:
            allowed_branch_ids.add(assignment.branch_id)
        if assignment.warehouse_id is not None:
            allowed_warehouse_ids.add(assignment.warehouse_id)

    return CurrentUserContext(
        user=user,
        company_id=user.company_id,
        is_superuser=user.is_superuser,
        role_codes=role_codes,
        permissions=permissions,
        has_company_scope=has_company_scope,
        allowed_branch_ids=allowed_branch_ids,
        allowed_warehouse_ids=allowed_warehouse_ids,
    )


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CurrentUserContext:
    """Authenticate Bearer JWT access token and build CurrentUserContext."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Authentication credentials were not provided.")

    payload = decode_access_token(
        credentials.credentials, settings=get_request_settings(request)
    )
    try:
        user_id = UUID(payload["sub"])
        token_company_id = UUID(payload["cid"])
    except (ValueError, KeyError) as exc:
        raise UnauthorizedError("Invalid token subject claims.") from exc

    user = (
        await session.execute(
            select(User).where(
                User.id == user_id,
                User.company_id == token_company_id,
                User.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()

    if user is None or not user.is_active:
        raise UnauthorizedError("User account is inactive or no longer exists.")

    return await resolve_user_context(session, user)


def require_permissions(*required: str):
    """FastAPI dependency enforcing that the authenticated user holds all required permissions."""

    async def _checker(
        ctx: Annotated[CurrentUserContext, Depends(get_current_user)],
    ) -> CurrentUserContext:
        missing = [perm for perm in required if not ctx.has_permission(perm)]
        if missing:
            raise ForbiddenError(
                "You lack the required permission(s) for this operation.",
                error_code="PERMISSION_DENIED",
                details={"missing_permissions": missing},
            )
        return ctx

    return _checker
