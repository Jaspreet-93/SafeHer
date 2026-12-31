import re

import httpx

from app.core.config import settings
from app.core.logging import logger
from app.integrations.base import BaseWhatsAppProvider, WhatsAppResult


def normalize_e164_digits(phone: str, default_country_code: str = "91") -> str:
    """Normalizes a phone number to digits-only E.164 format required by Meta Cloud API."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 10:
        return f"{default_country_code}{digits}"
    return digits


class MetaWhatsAppCloudProvider(BaseWhatsAppProvider):
    """
    Official Meta WhatsApp Business Cloud API adapter.
    - Reads credentials strictly from backend environment settings (never frontend).
    - Fails loudly when credentials are missing or Meta rejects the request.
    - Reports status='sent' upon API acceptance; true 'delivered'/'read' arrives via webhook.
    - Supports pre-approved templates (required by Meta policy outside the 24h window).
    """

    provider_name = "META_WHATSAPP_CLOUD"

    def __init__(
        self,
        access_token: str | None = None,
        phone_number_id: str | None = None,
        api_version: str | None = None,
        template_name: str | None = None,
        template_lang: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.access_token = (
            access_token if access_token is not None else settings.WHATSAPP_ACCESS_TOKEN
        )
        self.phone_number_id = (
            phone_number_id if phone_number_id is not None else settings.WHATSAPP_PHONE_NUMBER_ID
        )
        self.api_version = api_version or settings.WHATSAPP_API_VERSION
        self.template_name = (
            template_name if template_name is not None else settings.WHATSAPP_TEMPLATE_NAME
        )
        self.template_lang = template_lang or settings.WHATSAPP_TEMPLATE_LANG
        self.timeout = timeout

    async def send_message(
        self,
        to_phone: str,
        message: str,
        *,
        template_params: list[str] | None = None,
    ) -> WhatsAppResult:
        if not self.access_token or not self.phone_number_id:
            return WhatsAppResult(
                success=False,
                provider=self.provider_name,
                status="failed",
                error_code="MISSING_CONFIG",
                error_message=(
                    "WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID are required "
                    "when WHATSAPP_PROVIDER=meta_cloud."
                ),
                retryable=False,
            )

        to_digits = normalize_e164_digits(to_phone)
        if not to_digits or len(to_digits) < 10:
            return WhatsAppResult(
                success=False,
                provider=self.provider_name,
                status="failed",
                error_code="INVALID_PHONE",
                error_message=f"Invalid recipient phone number: '{to_phone}'.",
                retryable=False,
            )

        url = f"https://graph.facebook.com/{self.api_version}/{self.phone_number_id}/messages"
        if self.template_name:
            components = []
            if template_params:
                components.append(
                    {
                        "type": "body",
                        "parameters": [{"type": "text", "text": p} for p in template_params],
                    }
                )
            payload: dict = {
                "messaging_product": "whatsapp",
                "to": to_digits,
                "type": "template",
                "template": {
                    "name": self.template_name,
                    "language": {"code": self.template_lang},
                    **({"components": components} if components else {}),
                },
            }
        else:
            payload = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": to_digits,
                "type": "text",
                "text": {"preview_url": True, "body": message[:4096]},
            }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {self.access_token}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
            data = res.json() if res.content else {}
            if res.status_code >= 400:
                err_obj = data.get("error", {}) if isinstance(data, dict) else {}
                err_msg = err_obj.get("message") or f"Meta Cloud API HTTP {res.status_code}"
                err_code = str(err_obj.get("code") or res.status_code)
                logger.warning(f"[WHATSAPP CLOUD ERROR] to={to_digits} code={err_code} msg={err_msg}")
                return WhatsAppResult(
                    success=False,
                    provider=self.provider_name,
                    status="failed",
                    error_code=err_code,
                    error_message=err_msg,
                    retryable=res.status_code >= 500 or res.status_code == 429,
                )

            messages = data.get("messages") or []
            wa_msg_id = messages[0].get("id") if messages and isinstance(messages[0], dict) else None
            logger.info(f"[WHATSAPP CLOUD ACCEPTED] to={to_digits} id={wa_msg_id}")
            return WhatsAppResult(
                success=True,
                provider=self.provider_name,
                message_id=wa_msg_id,
                # API acceptance != recipient delivery; webhook confirms delivered/read
                status="sent",
            )
        except Exception as exc:
            logger.warning(f"[WHATSAPP CLOUD EXCEPTION] to={to_digits} err={exc}")
            return WhatsAppResult(
                success=False,
                provider=self.provider_name,
                status="failed",
                error_code="NETWORK_ERROR",
                error_message=str(exc),
                retryable=True,
            )
