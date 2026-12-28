"""Integration tests for Journey Guardian & Safety Timer (Modules 5 & 6)."""

import uuid
from datetime import datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.mock.sms import mock_sms_provider
from app.models.contact import EmergencyContact
from app.models.user import User
from app.services.guardian_service import GuardianService


def _parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


async def _register(client: AsyncClient, email: str) -> tuple[str, uuid.UUID]:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Guardian Tester",
            "terms_consent": True,
        },
    )
    assert res.status_code == 201, res.text
    data = res.json()
    return data["access_token"], uuid.UUID(data["user_id"])


async def _add_verified_contact(
    db: AsyncSession,
    user_id: uuid.UUID,
    name: str,
    phone: str,
    permission: str,
) -> EmergencyContact:
    contact = EmergencyContact(
        user_id=user_id,
        name=name,
        phone_number=phone,
        email=f"{name.lower()}@example.com",
        location_permission=permission,
        is_verified=True,
        is_active=True,
    )
    db.add(contact)
    await db.commit()
    await db.refresh(contact)
    return contact


@pytest.mark.asyncio
async def test_journey_prompt_first_and_single_shot_escalation_with_scope(
    client: AsyncClient, db_session: AsyncSession
):
    mock_sms_provider.reset()
    token, user_id = await _register(client, "j_user@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Contact A permits journey location; Contact B permits sos_only (no coords in journey alert!)
    c_journeys = await _add_verified_contact(db_session, user_id, "Priya", "+919876543210", "journeys")
    c_sos_only = await _add_verified_contact(db_session, user_id, "Meera", "+919876543211", "sos_only")

    create_res = await client.post(
        "/api/v1/journeys",
        json={
            "title": "Evening commute",
            "origin_label": "Office",
            "origin_lat": 28.6139,
            "origin_lng": 77.2090,
            "destination_label": "Home",
            "eta_minutes": 40,
            "checkin_interval_minutes": 10,
            "grace_window_minutes": 5,
            "contact_ids": [str(c_journeys.id), str(c_sos_only.id)],
        },
        headers=headers,
    )
    assert create_res.status_code == 201, create_res.text
    journey_id = create_res.json()["id"]
    due_at = _parse_iso(create_res.json()["next_checkin_due_at"])

    # 1. Tick right when check-in is due -> prompts FIRST, zero SMS dispatched
    tick1 = await GuardianService.process_due_events(db_session, now=due_at + timedelta(seconds=5))
    assert tick1.journey_prompts_sent == 1
    assert tick1.journeys_escalated == 0
    assert len(mock_sms_provider.sent_messages) == 0

    j_after_prompt = await client.get(f"/api/v1/journeys/{journey_id}", headers=headers)
    assert j_after_prompt.json()["status"] == "awaiting_checkin_response"
    grace_until = _parse_iso(j_after_prompt.json()["grace_expires_at"])

    # 2. Tick after grace expires -> single-shot escalation fires once
    tick2 = await GuardianService.process_due_events(db_session, now=grace_until + timedelta(seconds=5))
    assert tick2.journeys_escalated == 1
    assert len(mock_sms_provider.sent_messages) == 2

    # 3. Verify location permission scoping on dispatched messages
    priya_msg = next(m["message"] for m in mock_sms_provider.sent_messages if m["to_phone"] == "+919876543210")
    meera_msg = next(m["message"] for m in mock_sms_provider.sent_messages if m["to_phone"] == "+919876543211")
    assert "28.6139" in priya_msg
    assert "28.6139" not in meera_msg

    # 4. Repeated processor ticks MUST NOT dispatch duplicate escalations
    tick3 = await GuardianService.process_due_events(db_session, now=grace_until + timedelta(minutes=10))
    assert tick3.journeys_escalated == 0
    assert len(mock_sms_provider.sent_messages) == 2


@pytest.mark.asyncio
async def test_journey_checkin_prevents_escalation(
    client: AsyncClient, db_session: AsyncSession
):
    mock_sms_provider.reset()
    token, user_id = await _register(client, "j_ok@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    contact = await _add_verified_contact(db_session, user_id, "Kavya", "+919876543212", "journeys")

    res = await client.post(
        "/api/v1/journeys",
        json={
            "title": "Metro ride",
            "destination_label": "Campus",
            "checkin_interval_minutes": 10,
            "grace_window_minutes": 5,
            "contact_ids": [str(contact.id)],
        },
        headers=headers,
    )
    journey_id = res.json()["id"]
    due_at = _parse_iso(res.json()["next_checkin_due_at"])

    # Trigger prompt
    await GuardianService.process_due_events(db_session, now=due_at + timedelta(seconds=10))

    # User replies "I'm OK" during grace window
    chk = await client.post(
        f"/api/v1/journeys/{journey_id}/checkin",
        json={"note": "Stuck in traffic, all good", "latitude": 28.62, "longitude": 77.21, "accuracy_m": 12.0},
        headers=headers,
    )
    assert chk.status_code == 200
    assert chk.json()["status"] == "active"

    # Zero alerts fired even after original grace time passes
    await GuardianService.process_due_events(db_session, now=due_at + timedelta(minutes=6))
    assert len(mock_sms_provider.sent_messages) == 0


@pytest.mark.asyncio
async def test_safety_timer_reminder_grace_and_single_shot_escalation(
    client: AsyncClient, db_session: AsyncSession
):
    mock_sms_provider.reset()
    token, user_id = await _register(client, "t_user@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    contact = await _add_verified_contact(db_session, user_id, "Neha", "+919876543213", "sos_only")

    res = await client.post(
        "/api/v1/timers",
        json={
            "label": "Walk to station",
            "duration_minutes": 15,
            "reminder_minutes_before": 5,
            "grace_window_minutes": 3,
            "contact_ids": [str(contact.id)],
        },
        headers=headers,
    )
    assert res.status_code == 201, res.text
    timer_id = res.json()["id"]
    expires_at = _parse_iso(res.json()["expires_at"])

    # 1. Reminder window
    t1 = await GuardianService.process_due_events(db_session, now=expires_at - timedelta(minutes=4))
    assert t1.timer_reminders_sent == 1
    assert len(mock_sms_provider.sent_messages) == 0

    # 2. Expiry enters prompt-first expired_grace (still zero contact alert!)
    t2 = await GuardianService.process_due_events(db_session, now=expires_at + timedelta(seconds=5))
    assert t2.timers_prompted == 1
    assert len(mock_sms_provider.sent_messages) == 0

    detail = await client.get(f"/api/v1/timers/{timer_id}", headers=headers)
    assert detail.json()["status"] == "expired_grace"
    grace_until = _parse_iso(detail.json()["grace_expires_at"])

    # 3. Past grace -> single-shot escalation
    t3 = await GuardianService.process_due_events(db_session, now=grace_until + timedelta(seconds=5))
    assert t3.timers_escalated == 1
    assert len(mock_sms_provider.sent_messages) == 1

    # 4. Duplicate tick sends nothing
    t4 = await GuardianService.process_due_events(db_session, now=grace_until + timedelta(minutes=10))
    assert t4.timers_escalated == 0
    assert len(mock_sms_provider.sent_messages) == 1


@pytest.mark.asyncio
async def test_timer_provider_failure_fails_loudly(
    client: AsyncClient, db_session: AsyncSession
):
    mock_sms_provider.reset()
    mock_sms_provider.simulate_failure = True
    token, user_id = await _register(client, "t_fail@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    contact = await _add_verified_contact(db_session, user_id, "Riya", "+919876543214", "sos_only")
    # Remove email so Tier 3 email fallback cannot mask the simulated SMS outage
    contact.email = None
    await db_session.commit()

    res = await client.post(
        "/api/v1/timers",
        json={"label": "Late cab", "duration_minutes": 10, "grace_window_minutes": 2, "contact_ids": [str(contact.id)]},
        headers=headers,
    )
    timer_id = res.json()["id"]
    expires_at = _parse_iso(res.json()["expires_at"])

    await GuardianService.process_due_events(db_session, now=expires_at + timedelta(seconds=5))
    tick = await GuardianService.process_due_events(db_session, now=expires_at + timedelta(minutes=3))
    assert tick.dispatch_failures == 1

    detail = await client.get(f"/api/v1/timers/{timer_id}", headers=headers)
    assert detail.json()["escalation_dispatch_status"] == "all_failed"
    assert detail.json()["contacts"][0]["delivery_status"] == "failed"
    mock_sms_provider.reset()


@pytest.mark.asyncio
async def test_guardian_idor_and_admin_authorization(
    client: AsyncClient, db_session: AsyncSession
):
    token_a, _ = await _register(client, "owner_a@example.com")
    token_b, user_b_id = await _register(client, "other_b@example.com")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    j_res = await client.post(
        "/api/v1/journeys",
        json={"title": "Private trip", "destination_label": "Home"},
        headers=headers_a,
    )
    t_res = await client.post(
        "/api/v1/timers",
        json={"label": "Private timer", "duration_minutes": 20},
        headers=headers_a,
    )
    j_id = j_res.json()["id"]
    t_id = t_res.json()["id"]

    # User B cannot read or mutate User A's records
    assert (await client.get(f"/api/v1/journeys/{j_id}", headers=headers_b)).status_code == 404
    assert (await client.post(f"/api/v1/journeys/{j_id}/cancel", headers=headers_b)).status_code == 404
    assert (await client.get(f"/api/v1/timers/{t_id}", headers=headers_b)).status_code == 404
    assert (await client.post(f"/api/v1/timers/{t_id}/confirm", headers=headers_b)).status_code == 404

    # Regular user cannot invoke server-side processor hook
    assert (await client.post("/api/v1/guardian/process-due", headers=headers_b)).status_code == 403

    # Admin can invoke processor hook
    res_u = await db_session.execute(select(User).where(User.id == user_b_id))
    user_b = res_u.scalar_one()
    user_b.role = "admin"
    await db_session.commit()
    assert (await client.post("/api/v1/guardian/process-due", headers=headers_b)).status_code == 200
