"""System health, readiness, and platform metadata endpoints."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import check_database_connectivity, get_db_session
from app.models.system import SystemSetting

router = APIRouter(tags=["System & Health"])


class ModuleRolloutItem(BaseModel):
    code: str
    name: str
    phase: int
    status: str
    api_prefix: str


MODULE_REGISTRY: list[ModuleRolloutItem] = [
    ModuleRolloutItem(code="SYSTEM", name="Platform Foundation & System Config", phase=1, status="active", api_prefix="/api/v1/system"),
    ModuleRolloutItem(code="ENTERPRISE_ADMIN", name="Enterprise Administration & RBAC", phase=2, status="active", api_prefix="/api/v1/auth"),
    ModuleRolloutItem(code="PRODUCTS_SUPPLIERS", name="Medicine Catalog & Supplier Management", phase=3, status="active", api_prefix="/api/v1/products"),
    ModuleRolloutItem(code="PROCUREMENT_INVENTORY", name="Procurement, Inventory & Batch Management", phase=4, status="active", api_prefix="/api/v1/inventory"),
    ModuleRolloutItem(code="MANUFACTURING", name="Manufacturing, Formulations & BOM", phase=5, status="active", api_prefix="/api/v1/manufacturing"),
    ModuleRolloutItem(code="QUALITY", name="Quality Assurance, QC & Recalls", phase=6, status="active", api_prefix="/api/v1/quality"),
    ModuleRolloutItem(code="WAREHOUSE_DISTRIBUTION", name="Multi-Warehouse Transfers & Distribution", phase=7, status="active", api_prefix="/api/v1/transfers"),
    ModuleRolloutItem(code="PHARMACY_POS", name="Pharmacy Branches, POS & Prescriptions", phase=8, status="active", api_prefix="/api/v1/pos"),
    ModuleRolloutItem(code="FINANCE_HR", name="Finance, Accounting & HR Management", phase=9, status="active", api_prefix="/api/v1/finance"),
    ModuleRolloutItem(code="AI_INTELLIGENCE", name="AI Predictive Intelligence (Advisory)", phase=10, status="active", api_prefix="/api/v1/ai"),
    ModuleRolloutItem(code="NOTIFICATIONS_REPORTS", name="Notifications, Audit & Reporting", phase=11, status="active", api_prefix="/api/v1/reports"),
]


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    environment: str
    timestamp_utc: datetime


class ReadinessResponse(BaseModel):
    status: str
    database: str
    storage_backend: str
    timestamp_utc: datetime


class SystemInfoResponse(BaseModel):
    service: str
    full_name: str
    version: str
    environment: str
    architecture: str
    current_phase: int
    total_phases: int
    database_connected: bool
    system_settings_count: int | None
    modules: list[ModuleRolloutItem]
    timestamp_utc: datetime


@router.get("/health", response_model=HealthResponse, summary="Liveness health check")
async def health_check(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp_utc=datetime.now(UTC),
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Readiness check including live database verification",
)
async def readiness_check(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    now = datetime.now(UTC)
    try:
        is_db_ok = await check_database_connectivity(session)
    except (SQLAlchemyError, OSError):
        is_db_ok = False

    if not is_db_ok:
        payload = ReadinessResponse(
            status="degraded",
            database="unreachable",
            storage_backend=settings.storage_backend,
            timestamp_utc=now,
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(mode="json"),
        )

    return ReadinessResponse(
        status="ready",
        database="connected",
        storage_backend=settings.storage_backend,
        timestamp_utc=now,
    )


@router.get(
    "/system/info",
    response_model=SystemInfoResponse,
    summary="Platform architecture and live database status",
)
async def system_info(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SystemInfoResponse:
    database_connected = False
    settings_count: int | None = None
    try:
        result = await session.execute(select(func.count(SystemSetting.id)))
        settings_count = int(result.scalar_one())
        database_connected = True
    except (SQLAlchemyError, OSError):
        database_connected = False
        settings_count = None

    return SystemInfoResponse(
        service=settings.app_name,
        full_name="Pharmaceutical Enterprise Management System",
        version=settings.app_version,
        environment=settings.app_env,
        architecture="Modular Monolith (FastAPI + PostgreSQL + React)",
        current_phase=12,
        total_phases=12,
        database_connected=database_connected,
        system_settings_count=settings_count,
        modules=MODULE_REGISTRY,
        timestamp_utc=datetime.now(UTC),
    )
