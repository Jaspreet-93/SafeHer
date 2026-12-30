import json
import smtplib
from unittest.mock import patch

import httpx
import pytest

from app.integrations.email import (
    ResendEmailProvider,
    SesEmailProvider,
    SmtpEmailProvider,
    get_email_provider,
)
from app.integrations.email.ses_provider import sign_aws_sigv4
from app.integrations.mock.email import MockEmailProvider


def test_factory_selects_expected_providers():
    assert isinstance(get_email_provider("mock"), MockEmailProvider)
    assert isinstance(get_email_provider("smtp"), SmtpEmailProvider)
    assert isinstance(get_email_provider("resend"), ResendEmailProvider)
    assert isinstance(get_email_provider("ses"), SesEmailProvider)
    with pytest.raises(ValueError):
        get_email_provider("unknown_provider")


@pytest.mark.asyncio
async def test_providers_fail_loudly_when_credentials_missing():
    smtp = SmtpEmailProvider(host="")
    res_smtp = await smtp.send_email("a@example.com", "Sub", "<p>Hi</p>")
    assert res_smtp.success is False
    assert res_smtp.error_code == "MISSING_CONFIG"
    assert res_smtp.retryable is False

    resend = ResendEmailProvider(api_key="")
    res_resend = await resend.send_email("a@example.com", "Sub", "<p>Hi</p>")
    assert res_resend.success is False
    assert res_resend.error_code == "MISSING_CONFIG"
    assert res_resend.retryable is False

    ses = SesEmailProvider(region="", access_key="", secret_key="")
    res_ses = await ses.send_email("a@example.com", "Sub", "<p>Hi</p>")
    assert res_ses.success is False
    assert res_ses.error_code == "MISSING_CONFIG"
    assert res_ses.retryable is False


@pytest.mark.asyncio
async def test_smtp_send_and_error_classification():
    provider = SmtpEmailProvider(host="smtp.example.test", port=587, use_tls=True)
    with patch.object(SmtpEmailProvider, "_send_sync", return_value=None):
        res = await provider.send_email("g@example.com", "Alert", "<p>SOS</p>", "SOS")
    assert res.success is True
    assert res.status == "sent"
    assert res.message_id is not None

    with patch.object(
        SmtpEmailProvider,
        "_send_sync",
        side_effect=smtplib.SMTPRecipientsRefused({"g@example.com": (550, b"No such user")}),
    ):
        refused = await provider.send_email("g@example.com", "Alert", "<p>SOS</p>")
    assert refused.success is False
    assert refused.retryable is False
    assert refused.error_code == "RECIPIENT_REFUSED"

    with patch.object(SmtpEmailProvider, "_send_sync", side_effect=TimeoutError("timed out")):
        timeout_res = await provider.send_email("g@example.com", "Alert", "<p>SOS</p>")
    assert timeout_res.success is False
    assert timeout_res.retryable is True


@pytest.mark.asyncio
async def test_resend_provider_mock_transport():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["auth"] = request.headers.get("Authorization")
        captured["idem"] = request.headers.get("Idempotency-Key")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json={"id": "re_msg_123"})

    provider = ResendEmailProvider(
        api_key="re_test_key",
        from_email="emergency@alerts.test",
        transport=httpx.MockTransport(handler),
    )
    res = await provider.send_email(
        "guardian@example.com",
        "SOS",
        "<p>Help</p>",
        "Help",
        idempotency_key="idem-abc",
    )
    assert res.success is True
    assert res.status == "accepted"
    assert res.message_id == "re_msg_123"
    assert captured["auth"] == "Bearer re_test_key"
    assert captured["idem"] == "idem-abc"
    assert captured["body"]["to"] == ["guardian@example.com"]


@pytest.mark.asyncio
async def test_ses_sigv4_and_mock_transport():
    headers = sign_aws_sigv4(
        method="POST",
        host="email.ap-south-1.amazonaws.com",
        canonical_uri="/v2/email/outbound-emails",
        payload_bytes=b"{}",
        region="ap-south-1",
        service="ses",
        access_key="AKIA_TEST",
        secret_key="SECRET_TEST",
        amz_date="20261230T120000Z",
    )
    assert headers["Authorization"].startswith(
        "AWS4-HMAC-SHA256 Credential=AKIA_TEST/20261230/ap-south-1/ses/aws4_request"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Authorization", "").startswith("AWS4-HMAC-SHA256")
        return httpx.Response(200, json={"MessageId": "ses-msg-999"})

    provider = SesEmailProvider(
        region="ap-south-1",
        access_key="AKIA_TEST",
        secret_key="SECRET_TEST",
        from_email="emergency@alerts.test",
        transport=httpx.MockTransport(handler),
    )
    res = await provider.send_email("g@example.com", "SOS", "<p>Help</p>", "Help")
    assert res.success is True
    assert res.status == "accepted"
    assert res.message_id == "ses-msg-999"
