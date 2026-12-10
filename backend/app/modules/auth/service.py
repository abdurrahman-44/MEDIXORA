"""Authentication business logic: Argon2 login, rotating refresh tokens, reuse detection."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import Request
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import DomainValidationError, UnauthorizedError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    password_needs_rehash,
    verify_password,
)
from app.models.auth import RefreshToken, User
from app.modules.audit.service import record_audit
from app.modules.auth.dependencies import CurrentUserContext, resolve_user_context
from app.modules.auth.schemas import AuthenticatedUserOut, TokenPairResponse


def _build_user_out(ctx: CurrentUserContext) -> AuthenticatedUserOut:
    return AuthenticatedUserOut(
        id=ctx.user.id,
        company_id=ctx.company_id,
        email=ctx.user.email,
        username=ctx.user.username,
        full_name=ctx.user.full_name,
        is_superuser=ctx.is_superuser,
        must_change_password=ctx.user.must_change_password,
        default_branch_id=ctx.user.default_branch_id,
        default_warehouse_id=ctx.user.default_warehouse_id,
        last_login_at=ctx.user.last_login_at,
        roles=sorted(ctx.role_codes),
        permissions=sorted(ctx.permissions),
        has_company_scope=ctx.has_company_scope,
        allowed_branch_ids=sorted(ctx.allowed_branch_ids, key=str),
        allowed_warehouse_ids=sorted(ctx.allowed_warehouse_ids, key=str),
    )


async def authenticate_user(
    session: AsyncSession,
    *,
    identifier: str,
    password: str,
    settings: Settings,
    request: Request | None = None,
) -> TokenPairResponse:
    """Authenticate user via email or username + Argon2 password and issue token pair."""
    normalized = identifier.strip().lower()
    stmt = select(User).where(
        or_(User.email == normalized, User.username == normalized),
        User.deleted_at.is_(None),
    )
    user = (await session.execute(stmt)).scalar_one_or_none()

    if user is None or not verify_password(password, user.password_hash):
        await record_audit(
            session,
            action="LOGIN_FAILED",
            entity_type="user",
            entity_id=str(user.id) if user else None,
            company_id=user.company_id if user else None,
            actor_email=normalized,
            metadata={"reason": "invalid_credentials"},
            request=request,
        )
        await session.commit()
        raise UnauthorizedError("Invalid credentials.", error_code="INVALID_CREDENTIALS")

    if not user.is_active:
        await record_audit(
            session,
            action="LOGIN_BLOCKED",
            entity_type="user",
            entity_id=user.id,
            company_id=user.company_id,
            actor_user_id=user.id,
            actor_email=user.email,
            metadata={"reason": "account_inactive"},
            request=request,
        )
        await session.commit()
        raise UnauthorizedError("User account is inactive.", error_code="ACCOUNT_INACTIVE")

    # Opportunistic Argon2 parameter upgrade
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    now = datetime.now(UTC)
    user.last_login_at = now

    raw_refresh, token_hash = generate_refresh_token()
    refresh_row = RefreshToken(
        user_id=user.id,
        token_hash=token_hash,
        token_family_id=uuid4(),
        expires_at=now + timedelta(days=settings.refresh_token_expire_days),
        ip_address=request.client.host if (request and request.client) else None,
        user_agent=request.headers.get("User-Agent")[:512] if request and request.headers.get("User-Agent") else None,
    )
    session.add(refresh_row)

    await record_audit(
        session,
        action="LOGIN",
        entity_type="user",
        entity_id=user.id,
        company_id=user.company_id,
        actor_user_id=user.id,
        actor_email=user.email,
        request=request,
    )
    await session.commit()

    ctx = await resolve_user_context(session, user)
    access_token, expires_in = create_access_token(
        user_id=user.id, company_id=user.company_id, settings=settings
    )
    return TokenPairResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=expires_in,
        user=_build_user_out(ctx),
    )


async def rotate_refresh_token(
    session: AsyncSession,
    *,
    raw_refresh_token: str,
    settings: Settings,
    request: Request | None = None,
) -> TokenPairResponse:
    """Rotate refresh token; detect replay of revoked tokens and revoke the entire family."""
    token_hash = hash_refresh_token(raw_refresh_token)
    existing = (
        await session.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    ).scalar_one_or_none()

    if existing is None:
        raise UnauthorizedError("Invalid refresh token.", error_code="INVALID_REFRESH_TOKEN")

    now = datetime.now(UTC)
    user = (
        await session.execute(
            select(User).where(User.id == existing.user_id, User.deleted_at.is_(None))
        )
    ).scalar_one_or_none()

    # Reuse attack detection: presenting an already-revoked token invalidates the entire family
    if existing.revoked_at is not None:
        await session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.token_family_id == existing.token_family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await record_audit(
            session,
            action="TOKEN_REUSE_DETECTED",
            entity_type="refresh_token",
            entity_id=existing.id,
            company_id=user.company_id if user else None,
            actor_user_id=existing.user_id,
            actor_email=user.email if user else None,
            metadata={"token_family_id": str(existing.token_family_id)},
            request=request,
        )
        await session.commit()
        raise UnauthorizedError(
            "Refresh token reuse detected. All sessions in this family have been revoked.",
            error_code="REFRESH_TOKEN_REUSE_DETECTED",
        )

    expires_at = existing.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= now:
        existing.revoked_at = now
        await session.commit()
        raise UnauthorizedError("Refresh token has expired.", error_code="REFRESH_TOKEN_EXPIRED")

    if user is None or not user.is_active:
        existing.revoked_at = now
        await session.commit()
        raise UnauthorizedError("User account is inactive.", error_code="ACCOUNT_INACTIVE")

    new_raw, new_hash = generate_refresh_token()
    replacement = RefreshToken(
        user_id=user.id,
        token_hash=new_hash,
        token_family_id=existing.token_family_id,
        expires_at=now + timedelta(days=settings.refresh_token_expire_days),
        ip_address=request.client.host if (request and request.client) else None,
        user_agent=request.headers.get("User-Agent")[:512] if request and request.headers.get("User-Agent") else None,
    )
    session.add(replacement)
    await session.flush()

    existing.revoked_at = now
    existing.replaced_by_token_id = replacement.id

    await record_audit(
        session,
        action="TOKEN_REFRESH",
        entity_type="refresh_token",
        entity_id=replacement.id,
        company_id=user.company_id,
        actor_user_id=user.id,
        actor_email=user.email,
        request=request,
    )
    await session.commit()

    ctx = await resolve_user_context(session, user)
    access_token, expires_in = create_access_token(
        user_id=user.id, company_id=user.company_id, settings=settings
    )
    return TokenPairResponse(
        access_token=access_token,
        refresh_token=new_raw,
        expires_in=expires_in,
        user=_build_user_out(ctx),
    )


async def logout_user(
    session: AsyncSession,
    *,
    ctx: CurrentUserContext,
    raw_refresh_token: str | None,
    all_sessions: bool,
    request: Request | None = None,
) -> None:
    """Revoke current refresh token or all active sessions for the user."""
    now = datetime.now(UTC)
    if all_sessions:
        await session.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == ctx.user.id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
    elif raw_refresh_token:
        token_hash = hash_refresh_token(raw_refresh_token)
        await session.execute(
            update(RefreshToken)
            .where(
                RefreshToken.token_hash == token_hash,
                RefreshToken.user_id == ctx.user.id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

    await record_audit(
        session,
        action="LOGOUT",
        entity_type="user",
        entity_id=ctx.user.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        metadata={"all_sessions": all_sessions},
        request=request,
    )
    await session.commit()


async def change_user_password(
    session: AsyncSession,
    *,
    ctx: CurrentUserContext,
    current_password: str,
    new_password: str,
    request: Request | None = None,
) -> None:
    """Verify current password, store new Argon2id hash, and revoke prior refresh tokens."""
    if not verify_password(current_password, ctx.user.password_hash):
        raise DomainValidationError("Current password is incorrect.")
    if current_password == new_password:
        raise DomainValidationError("New password must differ from current password.")

    now = datetime.now(UTC)
    ctx.user.password_hash = hash_password(new_password)
    ctx.user.must_change_password = False

    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == ctx.user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await record_audit(
        session,
        action="PASSWORD_CHANGED",
        entity_type="user",
        entity_id=ctx.user.id,
        company_id=ctx.company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        request=request,
    )
    await session.commit()


def serialize_current_user(ctx: CurrentUserContext) -> AuthenticatedUserOut:
    """Serialize resolved CurrentUserContext for /auth/me."""
    return _build_user_out(ctx)
