"""Phase 2 comprehensive tests: Auth (Argon2 + rotating refresh), RBAC, Scope Isolation, Audit & Seed."""

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password, verify_password
from app.models.auth import AuditLog
from app.models.organization import Branch, Employee, Warehouse
from app.seeds.seed_phase2 import DEFAULT_DEV_PASSWORD, seed_phase2_demo_data


async def _login_headers(
    client: AsyncClient, identifier: str, password: str = DEFAULT_DEV_PASSWORD
) -> tuple[dict[str, str], dict]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": identifier, "password": password},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data


def test_argon2_password_hashing_and_verification() -> None:
    hashed = hash_password("SuperSecurePharma!99")
    assert hashed.startswith("$argon2id$")
    assert verify_password("SuperSecurePharma!99", hashed) is True
    assert verify_password("WrongPassword!99", hashed) is False


@pytest.mark.asyncio
async def test_seed_phase2_demo_data_is_realistic_and_idempotent(
    db_session: AsyncSession,
) -> None:
    summary1 = await seed_phase2_demo_data(db_session)
    assert summary1["branches"] == 7  # 1 HQ + 1 Manufacturing + 5 Pharmacies
    assert summary1["warehouses"] == 3
    assert summary1["departments"] == 8
    assert summary1["employees"] >= 50
    assert summary1["roles"] == 9
    assert summary1["demo_users"] == 6

    # Running a second time must be idempotent without duplicating records
    await seed_phase2_demo_data(db_session)
    emp_count = (await db_session.execute(select(func.count(Employee.id)))).scalar_one()
    branch_count = (await db_session.execute(select(func.count(Branch.id)))).scalar_one()
    wh_count = (await db_session.execute(select(func.count(Warehouse.id)))).scalar_one()
    assert emp_count == summary1["employees"]
    assert branch_count == 7
    assert wh_count == 3


@pytest.mark.asyncio
async def test_login_refresh_rotation_and_reuse_detection_revokes_family(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await seed_phase2_demo_data(db_session)

    # Wrong password rejected and audited
    bad = await async_client.post(
        "/api/v1/auth/login",
        json={"identifier": "admin", "password": "WrongPassword123!"},
    )
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # Successful login
    headers, login_data = await _login_headers(async_client, "admin@medixora-demo.example")
    rt1 = login_data["refresh_token"]

    # /auth/me works with access token
    me = await async_client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == "admin"
    assert me.json()["has_company_scope"] is True

    # Rotate refresh token (rt1 -> rt2)
    r_rot = await async_client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert r_rot.status_code == 200
    rt2 = r_rot.json()["refresh_token"]
    assert rt2 != rt1

    # Replay revoked rt1 -> MUST detect reuse and revoke entire family (including rt2!)
    replay = await async_client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "REFRESH_TOKEN_REUSE_DETECTED"

    # Now rt2 must ALSO be revoked!
    after_family_revoke = await async_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": rt2}
    )
    assert after_family_revoke.status_code == 401

    # Verify TOKEN_REUSE_DETECTED was recorded in immutable audit_logs
    reuse_logs = (
        await db_session.execute(
            select(AuditLog).where(AuditLog.action == "TOKEN_REUSE_DETECTED")
        )
    ).scalars().all()
    assert len(reuse_logs) >= 1


@pytest.mark.asyncio
async def test_logout_and_change_password_revoke_sessions(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await seed_phase2_demo_data(db_session)
    headers, login_data = await _login_headers(async_client, "finance")
    rt = login_data["refresh_token"]

    # Change password
    cp = await async_client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={
            "current_password": DEFAULT_DEV_PASSWORD,
            "new_password": "NewPharmaPassword!2027",
        },
    )
    assert cp.status_code == 204

    # Old refresh token must no longer work
    r_old = await async_client.post("/api/v1/auth/refresh", json={"refresh_token": rt})
    assert r_old.status_code == 401

    # Login with new password works, then logout revokes it
    headers2, login2 = await _login_headers(async_client, "finance", "NewPharmaPassword!2027")
    lo = await async_client.post(
        "/api/v1/auth/logout",
        headers=headers2,
        json={"refresh_token": login2["refresh_token"]},
    )
    assert lo.status_code == 204

    r_after_logout = await async_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": login2["refresh_token"]}
    )
    assert r_after_logout.status_code == 401


@pytest.mark.asyncio
async def test_branch_level_isolation_and_rbac_enforcement(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await seed_phase2_demo_data(db_session)

    # Admin sees all 7 branches
    admin_headers, _ = await _login_headers(async_client, "admin")
    all_branches = (await async_client.get("/api/v1/branches", headers=admin_headers)).json()
    assert len(all_branches) == 7
    ph001 = next(b for b in all_branches if b["code"] == "PH-001")
    ph002 = next(b for b in all_branches if b["code"] == "PH-002")

    # pharm01 is scoped strictly to PH-001
    pharm_headers, pharm_data = await _login_headers(async_client, "pharm01")
    assert pharm_data["user"]["has_company_scope"] is False
    assert pharm_data["user"]["allowed_branch_ids"] == [ph001["id"]]

    # List returns ONLY PH-001
    visible = (await async_client.get("/api/v1/branches", headers=pharm_headers)).json()
    assert len(visible) == 1
    assert visible[0]["code"] == "PH-001"

    # Direct read of PH-001 succeeds
    own = await async_client.get(f"/api/v1/branches/{ph001['id']}", headers=pharm_headers)
    assert own.status_code == 200

    # IDOR attempt against PH-002 MUST return 403 BRANCH_SCOPE_FORBIDDEN
    other = await async_client.get(f"/api/v1/branches/{ph002['id']}", headers=pharm_headers)
    assert other.status_code == 403
    assert other.json()["error"]["code"] == "BRANCH_SCOPE_FORBIDDEN"

    # RBAC check: pharm01 cannot access /api/v1/audit or create branches
    denied_audit = await async_client.get("/api/v1/audit", headers=pharm_headers)
    assert denied_audit.status_code == 403
    assert denied_audit.json()["error"]["code"] == "PERMISSION_DENIED"

    denied_create = await async_client.post(
        "/api/v1/branches",
        headers=pharm_headers,
        json={"code": "PH-999", "name": "Unauthorized Branch", "branch_type": "PHARMACY"},
    )
    assert denied_create.status_code == 403


@pytest.mark.asyncio
async def test_warehouse_level_isolation(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await seed_phase2_demo_data(db_session)

    admin_headers, _ = await _login_headers(async_client, "admin")
    all_wh = (await async_client.get("/api/v1/warehouses", headers=admin_headers)).json()
    assert len(all_wh) == 3
    wh_fg = next(w for w in all_wh if w["code"] == "WH-FG-01")
    wh_cld = next(w for w in all_wh if w["code"] == "WH-CLD-01")

    # whfg is scoped strictly to WH-FG-01
    wh_headers, _ = await _login_headers(async_client, "whfg")
    visible = (await async_client.get("/api/v1/warehouses", headers=wh_headers)).json()
    assert len(visible) == 1
    assert visible[0]["code"] == "WH-FG-01"

    # Own warehouse read & update works
    own_update = await async_client.patch(
        f"/api/v1/warehouses/{wh_fg['id']}",
        headers=wh_headers,
        json={"address": "Dock 12, Central Distribution Park"},
    )
    assert own_update.status_code == 200
    assert own_update.json()["address"] == "Dock 12, Central Distribution Park"

    # IDOR attempt on cold-chain warehouse MUST fail with 403 WAREHOUSE_SCOPE_FORBIDDEN
    other = await async_client.get(f"/api/v1/warehouses/{wh_cld['id']}", headers=wh_headers)
    assert other.status_code == 403
    assert other.json()["error"]["code"] == "WAREHOUSE_SCOPE_FORBIDDEN"


@pytest.mark.asyncio
async def test_enterprise_crud_settings_roles_users_and_audit_trail(
    async_client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await seed_phase2_demo_data(db_session)
    headers, _ = await _login_headers(async_client, "admin")

    # 1. Company profile read & update
    comp = await async_client.get("/api/v1/companies/current", headers=headers)
    assert comp.status_code == 200
    assert comp.json()["code"] == "MEDX-DEMO"

    upd_comp = await async_client.patch(
        "/api/v1/companies/current",
        headers=headers,
        json={"phone": "+1-555-0199"},
    )
    assert upd_comp.status_code == 200
    assert upd_comp.json()["phone"] == "+1-555-0199"

    # 2. Company setting upsert
    set_resp = await async_client.put(
        "/api/v1/companies/settings/pos.max_discount_pct",
        headers=headers,
        json={"category": "pos", "value_json": {"max_pct": 10}, "description": "Max cashier discount"},
    )
    assert set_resp.status_code == 200
    assert set_resp.json()["value_json"] == {"max_pct": 10}

    # 3. Create Branch + Warehouse + Department + Employee
    br = await async_client.post(
        "/api/v1/branches",
        headers=headers,
        json={"code": "PH-006", "name": "Westside Pharmacy [DEMO]", "branch_type": "PHARMACY"},
    )
    assert br.status_code == 201
    branch_id = br.json()["id"]

    wh = await async_client.post(
        "/api/v1/warehouses",
        headers=headers,
        json={
            "code": "WH-QRT-01",
            "name": "Dedicated Quarantine Vault [DEMO]",
            "warehouse_type": "QUARANTINE",
            "temperature_controlled": True,
            "min_temp_c": "15.00",
            "max_temp_c": "22.00",
        },
    )
    assert wh.status_code == 201

    dept = await async_client.post(
        "/api/v1/departments",
        headers=headers,
        json={"code": "REG", "name": "Regulatory Affairs"},
    )
    assert dept.status_code == 201

    emp = await async_client.post(
        "/api/v1/employees",
        headers=headers,
        json={
            "employee_code": "EMP-9001",
            "first_name": "Jordan",
            "last_name": "Kerr",
            "email": "jordan.kerr@medixora-demo.example",
            "job_title": "Regulatory Compliance Officer",
            "branch_id": branch_id,
            "department_id": dept.json()["id"],
        },
    )
    assert emp.status_code == 201

    # Paginated employee list & search
    emp_list = await async_client.get(
        "/api/v1/employees?page=1&page_size=10&search=Jordan", headers=headers
    )
    assert emp_list.status_code == 200
    assert emp_list.json()["meta"]["total_items"] == 1

    # 4. Create Custom Role & Provision User with Scoped Role
    role = await async_client.post(
        "/api/v1/roles",
        headers=headers,
        json={
            "code": "REG_AUDITOR",
            "name": "Regulatory Auditor",
            "scope_level": "COMPANY",
            "permission_codes": ["audit:log:read", "enterprise:branch:read"],
        },
    )
    assert role.status_code == 201

    new_user = await async_client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "email": "auditor@medixora-demo.example",
            "username": "reg_auditor",
            "full_name": "Jordan Kerr",
            "password": "AuditorPassword!2026",
            "employee_id": emp.json()["id"],
            "role_assignments": [{"role_id": role.json()["id"]}],
        },
    )
    assert new_user.status_code == 201

    # New auditor can log in and read immutable audit trail
    aud_headers, _ = await _login_headers(async_client, "reg_auditor", "AuditorPassword!2026")
    audit_resp = await async_client.get("/api/v1/audit?page=1&page_size=50", headers=aud_headers)
    assert audit_resp.status_code == 200
    actions = {item["action"] for item in audit_resp.json()["items"]}
    assert "CREATE" in actions
    assert "UPDATE" in actions
    assert "LOGIN" in actions
