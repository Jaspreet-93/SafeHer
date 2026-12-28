"""Integration tests for Phase 8 Private Incident Reporting & Attachment Validation."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.storage.mock_storage import mock_storage_provider


async def _register(client: AsyncClient, email: str) -> str:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Vault Tester",
            "terms_consent": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_private_report_crud_attachment_honesty_and_cascade_delete(
    client: AsyncClient, db_session: AsyncSession  # noqa: ARG001
):
    token = await _register(client, "vault_owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Create private report
    create_res = await client.post(
        "/api/v1/incident-reports",
        json={
            "category": "stalking",
            "title": "Followed near metro exit",
            "description": "Same individual followed me on two consecutive evenings.",
            "incident_occurred_at": "2026-12-28T18:30:00Z",
            "location_label": "Rajiv Chowk Gate 3",
            "retention_days": 90,
        },
        headers=headers,
    )
    assert create_res.status_code == 201, create_res.text
    report_id = create_res.json()["id"]
    assert create_res.json()["retention_delete_after"] is not None

    # 2. Add valid attachment metadata (traversal filename gets sanitized)
    att_res = await client.post(
        f"/api/v1/incident-reports/{report_id}/attachments",
        json={
            "filename": "../../evidence/photo.png",
            "content_type": "image/png",
            "size_bytes": 102400,
        },
        headers=headers,
    )
    assert att_res.status_code == 201, att_res.text
    att = att_res.json()
    assert att["original_filename"] == "photo.png"
    assert att["is_mock_storage"] is True
    assert att["exif_stripped"] is False
    assert att["malware_scan_status"] == "not_configured"
    storage_key = att["storage_key"]

    # 3. Reject disallowed MIME type and oversized attachment
    bad_mime = await client.post(
        f"/api/v1/incident-reports/{report_id}/attachments",
        json={"filename": "malware.exe", "content_type": "application/x-msdownload", "size_bytes": 1024},
        headers=headers,
    )
    assert bad_mime.status_code == 422

    too_big = await client.post(
        f"/api/v1/incident-reports/{report_id}/attachments",
        json={"filename": "huge.pdf", "content_type": "application/pdf", "size_bytes": 10 * 1024 * 1024},
        headers=headers,
    )
    assert too_big.status_code == 422

    # 4. Delete report cascades storage cleanup
    del_res = await client.delete(f"/api/v1/incident-reports/{report_id}", headers=headers)
    assert del_res.status_code == 200
    assert storage_key in mock_storage_provider.deleted_keys

    get_after = await client.get(f"/api/v1/incident-reports/{report_id}", headers=headers)
    assert get_after.status_code == 404


@pytest.mark.asyncio
async def test_private_report_idor_isolation(
    client: AsyncClient, db_session: AsyncSession  # noqa: ARG001
):
    token_a = await _register(client, "vault_a@example.com")
    token_b = await _register(client, "vault_b@example.com")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    res = await client.post(
        "/api/v1/incident-reports",
        json={
            "category": "harassment",
            "title": "Strictly private entry",
            "description": "Must never be visible to any other user.",
            "incident_occurred_at": "2026-12-28T19:00:00Z",
        },
        headers=headers_a,
    )
    report_id = res.json()["id"]

    # User B sees empty list and 404 on every mutation/read
    assert (await client.get("/api/v1/incident-reports", headers=headers_b)).json() == []
    assert (await client.get(f"/api/v1/incident-reports/{report_id}", headers=headers_b)).status_code == 404
    assert (
        await client.post(
            f"/api/v1/incident-reports/{report_id}/attachments",
            json={"filename": "x.png", "content_type": "image/png", "size_bytes": 100},
            headers=headers_b,
        )
    ).status_code == 404
    assert (await client.delete(f"/api/v1/incident-reports/{report_id}", headers=headers_b)).status_code == 404
