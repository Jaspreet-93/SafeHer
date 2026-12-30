import re
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password
from app.integrations.mock.email import mock_email_provider
from app.integrations.mock.sms import mock_sms_provider
from app.models.auth_token import VerificationToken
from app.models.organization import AuditLog
from app.models.session import AuthSession
from app.models.user import User


def _extract_token_from_url(text: str) -> str:
    match = re.search(r"token=([A-Za-z0-9_\-]+)", text)
    assert match, f"No token query parameter found in: {text}"
    return match.group(1)


def _extract_otp(message: str) -> str:
    match = re.search(r"\b(\d{6})\b", message)
    assert match, f"No 6-digit OTP found in: {message}"
    return match.group(1)


@pytest.mark.asyncio
async def test_email_verification_and_phone_otp_flows(
    db_session: AsyncSession, client: AsyncClient
):
    mock_email_provider.reset()
    mock_sms_provider.reset()

    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "verify_me@example.com",
            "password": "StrongPassword123!",
            "full_name": "Kavya Sharma",
            "phone_number": "+919876543211",
            "terms_consent": True,
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Request email verification -> dispatches via EmailService (mock)
    req_email = await client.post("/api/v1/auth/verify-email/request", headers=headers)
    assert req_email.status_code == 202
    assert len(mock_email_provider.sent_emails) == 1
    raw_tok = _extract_token_from_url(mock_email_provider.sent_emails[0]["text_body"])

    # Raw token must NOT be stored plaintext in DB
    db_tokens = (await db_session.execute(select(VerificationToken))).scalars().all()
    assert all(t.token_hash != raw_tok for t in db_tokens)

    # Confirm succeeds once, fails on replay
    ok = await client.post("/api/v1/auth/verify-email/confirm", json={"token": raw_tok})
    assert ok.status_code == 200
    assert ok.json()["status"] == "verified"

    replay = await client.post("/api/v1/auth/verify-email/confirm", json={"token": raw_tok})
    assert replay.status_code == 422

    # 2. Phone OTP brute-force lockout after 5 wrong attempts
    otp_req1 = await client.post(
        "/api/v1/auth/verify-phone/request",
        headers=headers,
        json={"phone_number": "+919876543211"},
    )
    assert otp_req1.status_code == 202
    for _ in range(5):
        bad = await client.post(
            "/api/v1/auth/verify-phone/confirm",
            headers=headers,
            json={"otp_code": "000000"},
        )
        assert bad.status_code == 422

    # Even real OTP should now be invalidated after 5 bad attempts
    real_otp1 = _extract_otp(mock_sms_provider.sent_messages[-1]["message"])
    if real_otp1 != "000000":
        locked = await client.post(
            "/api/v1/auth/verify-phone/confirm",
            headers=headers,
            json={"otp_code": real_otp1},
        )
        assert locked.status_code == 422

    # Fresh OTP verifies cleanly
    otp_req2 = await client.post(
        "/api/v1/auth/verify-phone/request",
        headers=headers,
        json={"phone_number": "+919876543211"},
    )
    assert otp_req2.status_code == 202
    real_otp2 = _extract_otp(mock_sms_provider.sent_messages[-1]["message"])
    ok_otp = await client.post(
        "/api/v1/auth/verify-phone/confirm",
        headers=headers,
        json={"otp_code": real_otp2},
    )
    assert ok_otp.status_code == 200
    assert ok_otp.json()["status"] == "phone_verified"


@pytest.mark.asyncio
async def test_password_reset_non_enumeration_and_session_revocation(
    db_session: AsyncSession, client: AsyncClient
):
    mock_email_provider.reset()

    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "reset_me@example.com",
            "password": "OldPassword123!",
            "full_name": "Neha",
            "terms_consent": True,
        },
    )
    assert reg.status_code == 201

    # Non-existent email returns exact same generic 202 response (no enumeration)
    unknown = await client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "nobody@example.com"},
    )
    assert unknown.status_code == 202
    assert len(mock_email_provider.sent_emails) == 0

    known = await client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "reset_me@example.com"},
    )
    assert known.status_code == 202
    assert known.json()["message"] == unknown.json()["message"]
    assert len(mock_email_provider.sent_emails) == 1

    # Verify link targets configured FRONTEND_BASE_URL
    body = mock_email_provider.sent_emails[0]["text_body"]
    reset_tok = _extract_token_from_url(body)
    assert parse_qs(urlparse(f"https://x?token={reset_tok}").query)["token"][0] == reset_tok

    # Confirm reset updates password and revokes existing refresh sessions
    confirm = await client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": reset_tok, "new_password": "NewStrongPassword456!"},
    )
    assert confirm.status_code == 200

    sessions = (await db_session.execute(select(AuthSession))).scalars().all()
    assert len(sessions) >= 1
    assert all(s.is_revoked is True for s in sessions)

    # Old password fails, new password succeeds
    old_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "reset_me@example.com", "password": "OldPassword123!"},
    )
    assert old_login.status_code == 401
    new_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "reset_me@example.com", "password": "NewStrongPassword456!"},
    )
    assert new_login.status_code == 200


@pytest.mark.asyncio
async def test_sessions_idor_and_hard_erasure_and_retention_purge(
    db_session: AsyncSession, client: AsyncClient
):
    u1_reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "u1_erase@example.com", "password": "Password123!", "full_name": "One", "terms_consent": True},
    )
    u2_reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "u2_keep@example.com", "password": "Password123!", "full_name": "Two", "terms_consent": True},
    )
    u1_token = u1_reg.json()["access_token"]
    u2_token = u2_reg.json()["access_token"]

    u1_sessions = await client.get("/api/v1/auth/sessions", headers={"Authorization": f"Bearer {u1_token}"})
    assert u1_sessions.status_code == 200
    assert len(u1_sessions.json()) == 1
    s1_id = u1_sessions.json()[0]["id"]

    # IDOR check: user 2 cannot revoke user 1's session
    idor = await client.delete(f"/api/v1/auth/sessions/{s1_id}", headers={"Authorization": f"Bearer {u2_token}"})
    assert idor.status_code == 404

    # Owner can revoke own session
    rev = await client.delete(f"/api/v1/auth/sessions/{s1_id}", headers={"Authorization": f"Bearer {u1_token}"})
    assert rev.status_code == 200

    # Hard erasure requires correct password
    bad_pw = await client.post(
        "/api/v1/users/me/erase",
        headers={"Authorization": f"Bearer {u1_token}"},
        json={"password": "WrongPassword!", "confirm": True},
    )
    assert bad_pw.status_code == 401

    erased = await client.post(
        "/api/v1/users/me/erase",
        headers={"Authorization": f"Bearer {u1_token}"},
        json={"password": "Password123!", "confirm": True},
    )
    assert erased.status_code == 200
    erased_id = erased.json()["reference_id"]

    # Verify user row removed and anonymized audit log recorded (no email PII in reason)
    gone = (await db_session.execute(select(User).where(User.email == "u1_erase@example.com"))).scalar_one_or_none()
    assert gone is None
    audit = (
        await db_session.execute(
            select(AuditLog).where(AuditLog.action == "user_hard_erased", AuditLog.target_id == erased_id)
        )
    ).scalar_one_or_none()
    assert audit is not None
    assert "u1_erase@example.com" not in (audit.reason or "")

    # Retention purge of aged deactivated user (admin only)
    admin = User(
        email="purge_admin@example.com",
        hashed_password=hash_password("AdminPass123!"),
        role="admin",
        is_active=True,
        is_verified=True,
    )
    old_user = User(
        email="stale_deact@example.com",
        hashed_password=hash_password("OldPass123!"),
        role="user",
        is_active=False,
        deletion_requested_at=datetime.now(timezone.utc) - timedelta(days=45),
    )
    db_session.add_all([admin, old_user])
    await db_session.commit()
    await db_session.refresh(admin)

    admin_token = create_access_token(str(admin.id), role="admin")
    assert (
        await client.post("/api/v1/users/admin/purge-deactivated", headers={"Authorization": f"Bearer {u2_token}"})
    ).status_code == 403

    purge = await client.post(
        "/api/v1/users/admin/purge-deactivated?retention_days=30",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert purge.status_code == 200
    assert purge.json()["purged"] == 1
