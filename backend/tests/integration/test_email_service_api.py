import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.integrations.base import BaseEmailProvider, EmailResult
from app.integrations.mock.email import MockEmailProvider
from app.models.contact import EmergencyContact
from app.models.email import EmailDeliveryLog, EmailSuppression
from app.models.incident import EmergencyIncident, EmergencyNotification
from app.models.organization import AuditLog
from app.models.user import User
from app.services.email_service import EmailService


def _sign(body: bytes) -> str:
    return hmac.new(
        settings.effective_email_webhook_secret.encode("utf-8"),
        body,
        hashlib.sha256,
    ).hexdigest()


class FlakyTransientProvider(BaseEmailProvider):
    provider_name = "FLAKY_TEMP"

    def __init__(self, fail_times: int = 1, retryable: bool = True):
        self.calls = 0
        self.fail_times = fail_times
        self.retryable = retryable

    async def send_email(self, to_email, subject, html_body, text_body=None, **_kwargs):  # noqa: ARG002
        self.calls += 1
        if self.calls <= self.fail_times:
            return EmailResult(
                success=False,
                provider=self.provider_name,
                status="failed",
                error_message="Temporary 429 throttle",
                retryable=self.retryable,
            )
        return EmailResult(
            success=True,
            provider=self.provider_name,
            message_id=f"flaky-msg-{self.calls}",
            status="accepted",
        )


@pytest.mark.asyncio
async def test_idempotency_rate_limit_and_sos_isolation(db_session: AsyncSession, monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_RATE_LIMIT_PER_HOUR", 2)
    mock = MockEmailProvider()

    # Same idempotency_key sends only once
    log1 = await EmailService.send_templated_email(
        db_session,
        to_email="Guardian@Example.com",
        template_key="auth_verification",
        context={"action_url": "https://safeher.test/v/1"},
        idempotency_key="idem-auth-1",
        provider=mock,
    )
    log2 = await EmailService.send_templated_email(
        db_session,
        to_email="guardian@example.com",
        template_key="auth_verification",
        context={"action_url": "https://safeher.test/v/1"},
        idempotency_key="idem-auth-1",
        provider=mock,
    )
    assert log1.id == log2.id
    assert len(mock.sent_emails) == 1
    assert log1.status == "sent"  # Honest status, never delivered

    # Second non-SOS allowed, third non-SOS rate limited
    await EmailService.send_templated_email(
        db_session,
        to_email="guardian@example.com",
        template_key="auth_verification",
        context={"action_url": "https://safeher.test/v/2"},
        idempotency_key="idem-auth-2",
        provider=mock,
    )
    limited = await EmailService.send_templated_email(
        db_session,
        to_email="guardian@example.com",
        template_key="auth_verification",
        context={"action_url": "https://safeher.test/v/3"},
        idempotency_key="idem-auth-3",
        provider=mock,
    )
    assert limited.status == "failed"
    assert "Rate limit" in (limited.last_error or "")

    # SOS alert must NEVER be starved by non-SOS rate limits
    sos = await EmailService.send_templated_email(
        db_session,
        to_email="guardian@example.com",
        template_key="sos_alert",
        context={"user_name": "Priya"},
        idempotency_key="idem-sos-1",
        language="hi",
        provider=mock,
    )
    assert sos.status == "sent"
    assert sos.language == "hi"


@pytest.mark.asyncio
async def test_retry_exponential_backoff_and_dead_letter(db_session: AsyncSession, monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_MAX_RETRIES", 2)
    t0 = datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc)
    provider = FlakyTransientProvider(fail_times=1, retryable=True)

    log = await EmailService.send_templated_email(
        db_session,
        to_email="retry@example.com",
        template_key="safety_timer_expired",
        context={"timer_label": "Run"},
        idempotency_key="idem-retry-1",
        provider=provider,
        now=t0,
    )
    assert log.status == "queued"
    assert log.retry_count == 1
    assert log.next_retry_at is not None

    # Not due yet -> 0 processed
    early = await EmailService.retry_due_emails(db_session, provider=provider, now=t0 + timedelta(seconds=30))
    assert early["processed"] == 0

    # Due after 60s -> succeeds and transitions to accepted (still not delivered)
    done = await EmailService.retry_due_emails(db_session, provider=provider, now=t0 + timedelta(seconds=61))
    assert done["sent"] == 1
    await db_session.refresh(log)
    assert log.status == "accepted"
    assert log.provider_message_id == "flaky-msg-2"

    # Non-retryable failure immediately dead-letters
    perm_fail = FlakyTransientProvider(fail_times=5, retryable=False)
    dead = await EmailService.send_templated_email(
        db_session,
        to_email="bad@example.com",
        template_key="safety_timer_expired",
        context={"timer_label": "Run"},
        idempotency_key="idem-dead-1",
        provider=perm_fail,
        now=t0,
    )
    assert dead.status == "failed"
    assert dead.next_retry_at is None


@pytest.mark.asyncio
async def test_email_webhook_hmac_idempotency_suppression_and_admin_rbac(
    db_session: AsyncSession, client: AsyncClient
):
    admin = User(
        email="email_admin@example.com",
        hashed_password=hash_password("StrongPass123!"),
        role="admin",
        is_active=True,
        is_verified=True,
    )
    member = User(
        email="email_member@example.com",
        hashed_password=hash_password("StrongPass123!"),
        role="user",
        is_active=True,
        is_verified=True,
    )
    db_session.add_all([admin, member])
    await db_session.commit()
    await db_session.refresh(admin)
    await db_session.refresh(member)

    contact = EmergencyContact(
        user_id=member.id,
        name="Sister",
        phone_number="+919876543210",
        email="sister@example.com",
        relationship="family",
        priority=1,
        is_verified=True,
    )
    db_session.add(contact)
    await db_session.commit()
    await db_session.refresh(contact)

    incident = EmergencyIncident(
        user_id=member.id,
        idempotency_key=f"email-sync-{uuid.uuid4()}",
        latitude=28.61,
        longitude=77.20,
        status="active",
    )
    db_session.add(incident)
    await db_session.commit()
    await db_session.refresh(incident)

    mock = MockEmailProvider()
    log = await EmailService.send_templated_email(
        db_session,
        to_email="sister@example.com",
        template_key="sos_alert",
        context={"user_name": "Ananya"},
        idempotency_key="idem-webhook-1",
        provider=mock,
    )
    notif = EmergencyNotification(
        incident_id=incident.id,
        contact_id=contact.id,
        channel="email",
        status="sent",
        recipient_address="sister@example.com",
        message_body="SOS",
        secure_ack_token=str(uuid.uuid4()),
        provider_message_id=log.provider_message_id,
    )
    db_session.add(notif)
    await db_session.commit()

    # 1. Missing/invalid signature -> 401
    delivered_body = json.dumps(
        {
            "provider": "mock",
            "event_id": "evt-delivered-1",
            "event_type": "delivered",
            "message_id": log.provider_message_id,
            "recipient_email": "sister@example.com",
        }
    ).encode("utf-8")
    assert (
        await client.post(
            "/api/v1/webhooks/email/events",
            content=delivered_body,
            headers={"Content-Type": "application/json"},
        )
    ).status_code == 401
    assert (
        await client.post(
            "/api/v1/webhooks/email/events",
            content=delivered_body,
            headers={"Content-Type": "application/json", "X-Webhook-Signature": "bad"},
        )
    ).status_code == 401

    # 2. Valid delivered webhook updates both EmailDeliveryLog & EmergencyNotification
    res_del = await client.post(
        "/api/v1/webhooks/email/events",
        content=delivered_body,
        headers={"Content-Type": "application/json", "X-Webhook-Signature": _sign(delivered_body)},
    )
    assert res_del.status_code == 200
    assert res_del.json()["new_status"] == "delivered"
    await db_session.refresh(log)
    await db_session.refresh(notif)
    assert log.status == "delivered"
    assert log.delivered_at is not None
    assert notif.status == "delivered"

    # 3. Duplicate event_id ignored idempotently
    dup = await client.post(
        "/api/v1/webhooks/email/events",
        content=delivered_body,
        headers={"Content-Type": "application/json", "X-Webhook-Signature": _sign(delivered_body)},
    )
    assert dup.status_code == 200
    assert dup.json()["status"] == "duplicate"

    # 4. Hard bounce auto-suppresses recipient
    bounce_body = json.dumps(
        {
            "provider": "mock",
            "event_id": "evt-bounce-1",
            "event_type": "hard_bounce",
            "recipient_email": "deadbox@example.com",
            "error_message": "550 User unknown",
        }
    ).encode("utf-8")
    res_b = await client.post(
        "/api/v1/webhooks/email/events",
        content=bounce_body,
        headers={"Content-Type": "application/json", "X-Webhook-Signature": _sign(bounce_body)},
    )
    assert res_b.status_code == 200
    assert res_b.json()["suppressed"] is True

    sup_send = await EmailService.send_templated_email(
        db_session,
        to_email="deadbox@example.com",
        template_key="auth_verification",
        context={"action_url": "https://safeher.test/v/x"},
        idempotency_key="idem-sup-1",
        provider=mock,
    )
    assert sup_send.status == "suppressed"

    # 5. Admin RBAC: regular user rejected (403), admin allowed & can lift suppression with audit log
    user_token = create_access_token(str(member.id), role=member.role)
    admin_token = create_access_token(str(admin.id), role=admin.role)

    assert (
        await client.get(
            "/api/v1/admin/email/health", headers={"Authorization": f"Bearer {user_token}"}
        )
    ).status_code == 403

    health = await client.get(
        "/api/v1/admin/email/health", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert health.status_code == 200
    assert health.json()["is_mock"] is True
    assert health.json()["active_suppressions"] == 1

    logs_res = await client.get(
        "/api/v1/admin/email/logs", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert logs_res.status_code == 200
    assert len(logs_res.json()) >= 2

    lift = await client.request(
        "DELETE",
        "/api/v1/admin/email/suppressions/deadbox@example.com",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"reason": "Mailbox restored"},
    )
    assert lift.status_code == 200
    audit_res = await db_session.execute(
        select(AuditLog).where(AuditLog.action == "email_suppression_lifted")
    )
    assert audit_res.scalar_one_or_none() is not None
    sup_res = await db_session.execute(
        select(EmailSuppression).where(EmailSuppression.email == "deadbox@example.com")
    )
    assert sup_res.scalar_one().lifted_at is not None

    # Confirm log row exists in DB
    db_log_res = await db_session.execute(select(EmailDeliveryLog))
    assert len(list(db_log_res.scalars().all())) >= 2
