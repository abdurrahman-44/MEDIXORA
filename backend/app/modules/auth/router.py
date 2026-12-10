"""Authentication REST API router (/api/v1/auth)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.rate_limit import rate_limit
from app.modules.auth.dependencies import (
    CurrentUserContext,
    get_current_user,
    get_request_settings,
)
from app.modules.auth.schemas import (
    AuthenticatedUserOut,
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    TokenPairResponse,
)
from app.modules.auth.service import (
    authenticate_user,
    change_user_password,
    logout_user,
    rotate_refresh_token,
    serialize_current_user,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/login",
    response_model=TokenPairResponse,
    dependencies=[Depends(rate_limit("auth_login", max_requests=25, window_seconds=60))],
    summary="Authenticate with email/username and Argon2-verified password",
)
async def login(
    payload: LoginRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TokenPairResponse:
    return await authenticate_user(
        session,
        identifier=payload.identifier,
        password=payload.password,
        settings=get_request_settings(request),
        request=request,
    )


@router.post(
    "/refresh",
    response_model=TokenPairResponse,
    dependencies=[Depends(rate_limit("auth_refresh", max_requests=40, window_seconds=60))],
    summary="Rotate refresh token and issue fresh access/refresh token pair",
)
async def refresh(
    payload: RefreshRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> TokenPairResponse:
    return await rotate_refresh_token(
        session,
        raw_refresh_token=payload.refresh_token,
        settings=get_request_settings(request),
        request=request,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke current session or all active refresh token sessions",
)
async def logout(
    payload: LogoutRequest,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    await logout_user(
        session,
        ctx=ctx,
        raw_refresh_token=payload.refresh_token,
        all_sessions=payload.all_sessions,
        request=request,
    )


@router.post(
    "/change-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change authenticated user's password and revoke existing refresh sessions",
)
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    ctx: Annotated[CurrentUserContext, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    await change_user_password(
        session,
        ctx=ctx,
        current_password=payload.current_password,
        new_password=payload.new_password,
        request=request,
    )


@router.get(
    "/me",
    response_model=AuthenticatedUserOut,
    summary="Return authenticated user profile, roles, permissions, and scope",
)
async def me(
    ctx: Annotated[CurrentUserContext, Depends(get_current_user)],
) -> AuthenticatedUserOut:
    return serialize_current_user(ctx)
