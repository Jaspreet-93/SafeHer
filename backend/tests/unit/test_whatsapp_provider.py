from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.integrations.whatsapp.meta_cloud_provider import (
    MetaWhatsAppCloudProvider,
    normalize_e164_digits,
)
from app.integrations.whatsapp.mock_provider import MockWhatsAppProvider


def test_normalize_e164_digits():
    assert normalize_e164_digits("7707951440") == "917707951440"
    assert normalize_e164_digits("+91 77079-51440") == "917707951440"
    assert normalize_e164_digits("441234567890") == "441234567890"


@pytest.mark.asyncio
async def test_meta_cloud_missing_credentials_fails_loudly():
    provider = MetaWhatsAppCloudProvider(access_token="", phone_number_id="")
    result = await provider.send_message("9876543210", "SOS test")
    assert result.success is False
    assert result.status == "failed"
    assert result.error_code == "MISSING_CONFIG"
    assert result.retryable is False


@pytest.mark.asyncio
async def test_meta_cloud_accepts_message_as_sent_not_delivered():
    fake_res = MagicMock()
    fake_res.status_code = 200
    fake_res.content = b'{"messages":[{"id":"wamid.HBgMOTE="}]}'
    fake_res.json.return_value = {"messages": [{"id": "wamid.HBgMOTE="}]}

    fake_client = AsyncMock()
    fake_client.post = AsyncMock(return_value=fake_res)
    fake_client.__aenter__ = AsyncMock(return_value=fake_client)
    fake_client.__aexit__ = AsyncMock(return_value=False)

    provider = MetaWhatsAppCloudProvider(
        access_token="tok_test",
        phone_number_id="1234567890",
        template_name=None,
    )
    with patch("app.integrations.whatsapp.meta_cloud_provider.httpx.AsyncClient", return_value=fake_client):
        result = await provider.send_message("9876543210", "EMERGENCY SOS")

    assert result.success is True
    assert result.status == "sent"
    assert result.message_id == "wamid.HBgMOTE="
    _, kwargs = fake_client.post.call_args
    assert kwargs["json"]["to"] == "919876543210"
    assert kwargs["json"]["type"] == "text"


@pytest.mark.asyncio
async def test_meta_cloud_template_mode_and_error_handling():
    fake_res = MagicMock()
    fake_res.status_code = 401
    fake_res.content = b'{"error":{"code":190,"message":"Invalid OAuth access token."}}'
    fake_res.json.return_value = {
        "error": {"code": 190, "message": "Invalid OAuth access token."}
    }

    fake_client = AsyncMock()
    fake_client.post = AsyncMock(return_value=fake_res)
    fake_client.__aenter__ = AsyncMock(return_value=fake_client)
    fake_client.__aexit__ = AsyncMock(return_value=False)

    provider = MetaWhatsAppCloudProvider(
        access_token="expired",
        phone_number_id="1234567890",
        template_name="safeher_sos_alert",
    )
    with patch("app.integrations.whatsapp.meta_cloud_provider.httpx.AsyncClient", return_value=fake_client):
        result = await provider.send_message("9876543210", "Ignored", template_params=["Priya"])

    assert result.success is False
    assert result.status == "failed"
    assert result.error_code == "190"
    _, kwargs = fake_client.post.call_args
    assert kwargs["json"]["type"] == "template"
    assert kwargs["json"]["template"]["name"] == "safeher_sos_alert"


@pytest.mark.asyncio
async def test_mock_whatsapp_provider_clearly_labeled():
    provider = MockWhatsAppProvider()
    res = await provider.send_message("9876543210", "SOS")
    assert res.provider == "MOCK_WHATSAPP_PROVIDER"
    assert res.message_id is not None and res.message_id.startswith("mock-wa-")
