"""Pydantic schemas for authentication endpoints."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    identifier: str = Field(
        min_length=3,
        max_length=255,
        description="User email address or username",
    )
    password: str = Field(min_length=6, max_length=256)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=512)


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=20, max_length=512)
    all_sessions: bool = False


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=6, max_length=256)
    new_password: str = Field(min_length=10, max_length=256)


class AuthenticatedUserOut(BaseModel):
    id: UUID
    company_id: UUID
    email: EmailStr
    username: str
    full_name: str
    is_superuser: bool
    must_change_password: bool
    default_branch_id: UUID | None
    default_warehouse_id: UUID | None
    last_login_at: datetime | None
    roles: list[str]
    permissions: list[str]
    has_company_scope: bool
    allowed_branch_ids: list[UUID]
    allowed_warehouse_ids: list[UUID]


class TokenPairResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: AuthenticatedUserOut
