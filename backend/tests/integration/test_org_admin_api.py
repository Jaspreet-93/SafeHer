"""Integration tests for Phase 10 Organization tenant isolation, cohort suppression & Admin RBAC."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


async def _register(client: AsyncClient, email: str) -> tuple[str, uuid.UUID]:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Org Tester",
            "terms_consent": True,
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    return data["access_token"], uuid.UUID(data["user_id"])


@pytest.mark.asyncio
async def test_cross_tenant_isolation_enforced(
    client: AsyncClient, db_session: AsyncSession  # noqa: ARG001
):
    tok_a, _ = await _register(client, "org_a_admin@example.com")
    tok_b, _ = await _register(client, "org_b_admin@example.com")
    headers_a = {"Authorization": f"Bearer {tok_a}"}
    headers_b = {"Authorization": f"Bearer {tok_b}"}

    org_a = (
        await client.post(
            "/api/v1/orgs",
            json={"name": "Alpha College", "slug": "alpha-college", "org_type": "college"},
            headers=headers_a,
        )
    ).json()
    org_b = (
        await client.post(
            "/api/v1/orgs",
            json={"name": "Beta Corp", "slug": "beta-corp", "org_type": "company"},
            headers=headers_b,
        )
    ).json()

    # Org A admin CANNOT read/modify Org B's members or analytics
    assert (await client.get(f"/api/v1/orgs/{org_b['id']}/members", headers=headers_a)).status_code == 403
    assert (await client.get(f"/api/v1/orgs/{org_b['id']}/analytics", headers=headers_a)).status_code == 403
    assert (
        await client.post(
            f"/api/v1/orgs/{org_b['id']}/members",
            json={"email": "org_a_admin@example.com", "org_role": "member"},
            headers=headers_a,
        )
    ).status_code == 403
    # Org A admin CAN read own org
    assert (await client.get(f"/api/v1/orgs/{org_a['id']}/members", headers=headers_a)).status_code == 200


@pytest.mark.asyncio
async def test_cohort_suppression_below_5_and_aggregate_at_5(
    client: AsyncClient, db_session: AsyncSession  # noqa: ARG001
):
    tok_admin, _ = await _register(client, "cohort_admin@example.com")
    headers = {"Authorization": f"Bearer {tok_admin}"}

    org_res = await client.post(
        "/api/v1/orgs",
        json={"name": "Cohort Uni", "slug": "cohort-uni", "org_type": "university"},
        headers=headers,
    )
    org_id = org_res.json()["id"]

    # 1 member (< 5) -> suppressed
    small_stats = (await client.get(f"/api/v1/orgs/{org_id}/analytics", headers=headers)).json()
    assert small_stats["cohort_suppressed"] is True
    assert small_stats["active_member_count"] is None
    assert small_stats["sos_incident_count"] is None

    # Add 4 more members (total 5) -> aggregate stats visible (still zero locations/PII)
    for i in range(4):
        email = f"member_{i}@example.com"
        await _register(client, email)
        add_res = await client.post(
            f"/api/v1/orgs/{org_id}/members",
            json={"email": email, "org_role": "member"},
            headers=headers,
        )
        assert add_res.status_code == 201

    big_stats = (await client.get(f"/api/v1/orgs/{org_id}/analytics", headers=headers)).json()
    assert big_stats["cohort_suppressed"] is False
    assert big_stats["active_member_count"] == 5
    assert "latitude" not in big_stats
    assert "members" not in big_stats


@pytest.mark.asyncio
async def test_platform_admin_rbac_and_audit_log(
    client: AsyncClient, db_session: AsyncSession
):
    tok_user, user_id = await _register(client, "plat_user@example.com")
    headers_user = {"Authorization": f"Bearer {tok_user}"}

    org = (
        await client.post(
            "/api/v1/orgs",
            json={"name": "NGO Safe", "slug": "ngo-safe", "org_type": "ngo"},
            headers=headers_user,
        )
    ).json()

    # Non-admin denied on all platform admin routes
    assert (await client.get("/api/v1/admin/overview", headers=headers_user)).status_code == 403
    assert (await client.get("/api/v1/admin/audit-logs", headers=headers_user)).status_code == 403
    assert (
        await client.post(
            f"/api/v1/admin/orgs/{org['id']}/verify",
            json={"reason": "Attempted unauthorized verify"},
            headers=headers_user,
        )
    ).status_code == 403

    # Promote to admin and verify org + audit log
    u_res = await db_session.execute(select(User).where(User.id == user_id))
    user = u_res.scalar_one()
    user.role = "admin"
    await db_session.commit()

    overview = await client.get("/api/v1/admin/overview", headers=headers_user)
    assert overview.status_code == 200
    assert overview.json()["total_organizations"] == 1

    verify = await client.post(
        f"/api/v1/admin/orgs/{org['id']}/verify",
        json={"reason": "Verified registration documents manually"},
        headers=headers_user,
    )
    assert verify.status_code == 200
    assert verify.json()["is_verified"] is True

    logs = await client.get("/api/v1/admin/audit-logs", headers=headers_user)
    assert logs.status_code == 200
    actions = {row["action"] for row in logs.json()}
    assert {"org.created", "admin.org_verified"}.issubset(actions)
