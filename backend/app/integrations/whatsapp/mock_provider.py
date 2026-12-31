import uuid

from app.core.logging import logger
from app.integrations.base import BaseWhatsAppProvider, WhatsAppResult


class MockWhatsAppProvider(BaseWhatsAppProvider):
    """
    Development mock WhatsApp provider.
    Never contacts Meta or delivers real WhatsApp messages — strictly logs `[MOCK WHATSAPP]`.
    """

    provider_name = "MOCK_WHATSAPP_PROVIDER"

    async def send_message(
        self,
        to_phone: str,
        message: str,
        *,
        template_params: list[str] | None = None,  # noqa: ARG002
    ) -> WhatsAppResult:
        fake_id = f"mock-wa-{uuid.uuid4().hex[:12]}"
        logger.info(
            f"[MOCK WHATSAPP] Not actually sent — To: {to_phone} | ID: {fake_id} | "
            f"Preview: {message[:100]!r}"
        )
        return WhatsAppResult(
            success=True,
            provider=self.provider_name,
            message_id=fake_id,
            status="sent",
            retryable=False,
        )
