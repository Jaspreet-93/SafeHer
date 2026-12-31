from app.core.config import settings
from app.integrations.base import BaseWhatsAppProvider
from app.integrations.whatsapp.meta_cloud_provider import MetaWhatsAppCloudProvider
from app.integrations.whatsapp.mock_provider import MockWhatsAppProvider


def get_whatsapp_provider() -> BaseWhatsAppProvider:
    """Returns the configured WhatsApp provider (defaults to honest [MOCK] adapter)."""
    if settings.WHATSAPP_PROVIDER.lower() == "meta_cloud":
        return MetaWhatsAppCloudProvider()
    return MockWhatsAppProvider()
