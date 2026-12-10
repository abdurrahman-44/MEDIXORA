"""Phase 1 Foundation & Infrastructure test suite."""

from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import DomainValidationError, NotFoundError, StateTransitionError
from app.core.pagination import PageParams, PaginatedResponse
from app.core.storage import StorageService
from app.main import create_app
from app.models.system import SystemSetting


@pytest.mark.asyncio
async def test_health_endpoint_returns_ok(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "MEDIXORA"
    assert "version" in body
    assert "timestamp_utc" in body
    assert "X-Request-ID" in response.headers
    assert "X-Process-Time-Ms" in response.headers


@pytest.mark.asyncio
async def test_request_id_echoes_caller_header(async_client: AsyncClient) -> None:
    custom_id = "medixora-trace-phase1-001"
    response = await async_client.get(
        "/api/v1/health",
        headers={"X-Request-ID": custom_id},
    )
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == custom_id


@pytest.mark.asyncio
async def test_readiness_endpoint_verifies_database(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/v1/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["database"] == "connected"


@pytest.mark.asyncio
async def test_system_info_reflects_real_database_settings_count(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    # Initially 0 settings in clean DB
    initial = await async_client.get("/api/v1/system/info")
    assert initial.status_code == 200
    initial_data = initial.json()
    assert initial_data["database_connected"] is True
    assert initial_data["system_settings_count"] == 0
    assert initial_data["current_phase"] == 12
    assert initial_data["total_phases"] == 12
    assert len(initial_data["modules"]) == 11

    # Persist a real SystemSetting record and verify the count updates dynamically
    setting = SystemSetting(
        setting_key="enterprise.currency",
        category="finance",
        value_json={"currency": "USD", "precision": 4},
        description="Default reporting currency",
        is_public=True,
    )
    db_session.add(setting)
    await db_session.commit()

    persisted = await db_session.execute(
        select(SystemSetting).where(SystemSetting.setting_key == "enterprise.currency")
    )
    assert persisted.scalar_one().value_json["currency"] == "USD"

    updated = await async_client.get("/api/v1/system/info")
    assert updated.status_code == 200
    assert updated.json()["system_settings_count"] == 1


@pytest.mark.asyncio
async def test_openapi_schema_generated_at_versioned_path(
    async_client: AsyncClient,
) -> None:
    response = await async_client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"].startswith("MEDIXORA")
    assert "/api/v1/health" in schema["paths"]
    assert "/api/v1/health/ready" in schema["paths"]
    assert "/api/v1/system/info" in schema["paths"]


@pytest.mark.asyncio
async def test_domain_exception_envelope_format() -> None:
    app = create_app(
        settings_override=Settings(
            app_env="test",
            secret_key="test-secret-key-for-exception-handler-verification-32chars",
        )
    )

    @app.get("/_test/not-found")
    async def trigger_not_found():
        raise NotFoundError("Batch B-001 was not found.", details={"batch": "B-001"})

    @app.get("/_test/transition")
    async def trigger_transition():
        raise StateTransitionError("Cannot release batch without QA approval.")

    from httpx import ASGITransport

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        r1 = await client.get("/_test/not-found")
        assert r1.status_code == 404
        assert r1.json()["error"]["code"] == "RESOURCE_NOT_FOUND"
        assert r1.json()["error"]["details"] == {"batch": "B-001"}
        assert "request_id" in r1.json()

        r2 = await client.get("/_test/transition")
        assert r2.status_code == 409
        assert r2.json()["error"]["code"] == "INVALID_STATE_TRANSITION"


def test_production_rejects_default_secret_key() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            secret_key="dev-only-insecure-secret-key-change-before-production-32chars",
        )


def test_pagination_contract_calculates_pages() -> None:
    params = PageParams(page=2, page_size=10)
    assert params.offset == 10
    envelope = PaginatedResponse[str].build(
        items=["a", "b"], total_items=25, page=2, page_size=10
    )
    assert envelope.meta.total_pages == 3
    assert envelope.meta.total_items == 25


def test_storage_service_local_roundtrip_and_extension_guard(tmp_path: Path) -> None:
    service = StorageService()
    service.settings = Settings(
        app_env="test",
        secret_key="test-secret-key-for-storage-service-verification-32chars",
        storage_backend="local",
        local_storage_path=str(tmp_path),
    )

    key = service.save_bytes("prescriptions", "rx-sample.pdf", b"%PDF-1.4 test")
    assert key.startswith("prescriptions/")
    assert service.read_bytes(key) == b"%PDF-1.4 test"

    with pytest.raises(DomainValidationError):
        service.save_bytes("prescriptions", "malicious.exe", b"MZ")


def test_alembic_migration_graph_is_valid_single_head() -> None:
    backend_root = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_root / "alembic"))
    script_dir = ScriptDirectory.from_config(alembic_cfg)
    heads = script_dir.get_heads()
    assert len(heads) == 1
    assert heads[0] == "0010_phase10_11_ai_notifications"
