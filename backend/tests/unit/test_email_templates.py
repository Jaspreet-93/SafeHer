import pytest

from app.services.email_templates import render_email_template

ALL_TEMPLATES = [
    ("sos_alert", {"user_name": "Priya", "maps_url": "https://maps.google.com/?q=28.6,77.2", "tracking_url": "https://safeher.example/track?i=1", "ack_url": "https://safeher.example/ack/tok", "location_timestamp": "2026-12-30T10:00:00Z", "accuracy_meters": 18, "is_stale": True}),
    ("journey_missed_checkin", {"journey_title": "Evening Commute", "destination_label": "Home", "maps_url": "https://maps.google.com/?q=28.6,77.2", "last_location_at": "2026-12-30T10:00:00Z"}),
    ("safety_timer_expired", {"timer_label": "Walk to hostel"}),
    ("contact_verification", {"inviter_name": "Ananya", "verify_url": "https://safeher.example/contact/verify/abc", "expires_in": "24 hours"}),
    ("auth_verification", {"action_url": "https://safeher.example/verify?t=abc", "expires_in": "30 minutes"}),
    ("password_reset", {"action_url": "https://safeher.example/reset?t=xyz", "expires_in": "15 minutes"}),
    ("incident_confirmation", {"report_reference": "INC-2026-0001"}),
    ("sos_safe_update", {"user_name": "Jaspreet", "incident_id": "6fb66a2f-6fd6-431b-8c15-9217ab74f10f", "timestamp": "2026-12-30T17:29:07.523867+00:00", "notes": "User verified safety.", "outcome": "marked_safe"}),
    ("location_share", {"user_name": "Jaspreet", "label": "Auto ride home", "message": "Heading home now", "share_url": "https://safeher.example/shared/abc", "expires_at": "2026-12-30T18:30:00Z", "last_location_at": "2026-12-30T18:00:00Z", "accuracy_m": 15}),
]


@pytest.mark.parametrize("lang", ["en", "hi", "pa"])
@pytest.mark.parametrize("template_key,context", ALL_TEMPLATES)
def test_all_templates_render_in_en_hi_pa_without_tracking_pixels(template_key, context, lang):
    rendered = render_email_template(template_key, context, language=lang)
    assert rendered.language == lang
    assert rendered.subject.strip()
    assert rendered.html_body.strip()
    assert rendered.text_body.strip()
    # Zero external images or tracking pixels
    assert "<img" not in rendered.html_body.lower()
    # Must explicitly disclaim personal Gmail usage
    assert "Gmail" in rendered.html_body


def test_unsupported_language_falls_back_to_english():
    rendered = render_email_template("safety_timer_expired", {"timer_label": "Test"}, language="fr")
    assert rendered.language == "en"
    assert "warning signal, not proof of an emergency" in rendered.html_body.lower()


def test_sos_template_has_112_and_stale_warning():
    rendered = render_email_template(
        "sos_alert",
        {"user_name": "Meera", "is_stale": True, "accuracy_meters": 45},
        language="en",
    )
    assert 'href="tel:112"' in rendered.html_body
    assert "stale" in rendered.html_body.lower()
    assert "±45m" in rendered.html_body


def test_html_xss_escaping_and_unsafe_url_blocked():
    rendered = render_email_template(
        "sos_alert",
        {
            "user_name": "<script>alert(1)</script>",
            "ack_url": "javascript:alert(1)",
            "maps_url": "https://maps.google.com/?q=1,2",
        },
        language="en",
    )
    assert "<script>" not in rendered.html_body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered.html_body
    assert "javascript:" not in rendered.html_body


def test_journey_and_timer_explicit_warning_wording():
    j = render_email_template("journey_missed_checkin", {"journey_title": "Cab"}, language="en")
    t = render_email_template("safety_timer_expired", {"timer_label": "Walk"}, language="en")
    assert "warning signal, not proof of an emergency" in j.html_body.lower()
    assert "warning signal, not proof of an emergency" in t.html_body.lower()


def test_sos_safe_update_formats_ref_id_and_readable_ist_timestamp():
    safe = render_email_template(
        "sos_safe_update",
        {
            "user_name": "Jaspreet",
            "incident_id": "6fb66a2f-6fd6-431b-8c15-9217ab74f10f",
            "timestamp": "2026-12-30T17:29:07.523867+00:00",
            "notes": "User verified safety.",
            "outcome": "marked_safe",
        },
        language="en",
    )
    assert "#6FB66A2F" in safe.html_body
    assert "6fb66a2f-6fd6-431b-8c15-9217ab74f10f" in safe.html_body
    assert "30 Dec 2026, 10:59 PM IST" in safe.html_body
    assert "17:29 UTC" in safe.html_body
    assert "RESOLVED · MARKED SAFE" in safe.html_body
    assert "#6FB66A2F" in safe.text_body
    assert "30 Dec 2026, 10:59 PM IST" in safe.text_body

    cancelled = render_email_template(
        "sos_safe_update",
        {
            "user_name": "Jaspreet",
            "incident_id": "6fb66a2f-6fd6-431b-8c15-9217ab74f10f",
            "timestamp": "2026-12-30T17:29:07+00:00",
            "outcome": "cancelled",
        },
        language="en",
    )
    assert "CANCELLED · FALSE ALARM" in cancelled.html_body
