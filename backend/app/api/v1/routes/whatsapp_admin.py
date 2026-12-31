from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.logging import logger
from app.core.security import require_role
from app.integrations.whatsapp.meta_cloud_provider import MetaWhatsAppCloudProvider
from app.models.organization import AuditLog
from app.models.user import User

whatsapp_admin_router = APIRouter(prefix="/admin/whatsapp", tags=["admin-whatsapp"])


def _clean_env_value(value: str) -> str:
    return value.replace("\r", "").replace("\n", "").strip()


def _upsert_env_vars(updates: dict[str, str | None]) -> bool:
    """
    Persists WhatsApp configuration into gitignored backend/.env (skipped during testing).
    Returns True if the file was updated, False otherwise.
    """
    if settings.APP_ENV.lower() == "testing":
        return False

    env_path = Path(__file__).resolve().parents[4] / ".env"
    existing_lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    new_lines: list[str] = []
    seen: set[str] = set()

    for line in existing_lines:
        if "=" in line and not line.strip().startswith("#"):
            key = line.split("=", 1)[0].strip()
            if key in updates:
                seen.add(key)
                val = updates[key]
                if val is not None and val != "":
                    new_lines.append(f"{key}={_clean_env_value(val)}")
                continue
        new_lines.append(line)

    for key, val in updates.items():
        if key not in seen and val is not None and val != "":
            new_lines.append(f"{key}={_clean_env_value(val)}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    return True


def _build_status_payload() -> dict:
    provider = settings.WHATSAPP_PROVIDER.lower()
    token_configured = bool(settings.WHATSAPP_ACCESS_TOKEN)
    phone_configured = bool(settings.WHATSAPP_PHONE_NUMBER_ID)
    return {
        "provider": settings.WHATSAPP_PROVIDER,
        "connected": provider == "meta_cloud" and token_configured and phone_configured,
        "phone_number_id": settings.WHATSAPP_PHONE_NUMBER_ID or "",
        "token_configured": token_configured,
        "app_secret_configured": bool(settings.WHATSAPP_APP_SECRET),
        "verify_token_configured": bool(settings.WHATSAPP_WEBHOOK_VERIFY_TOKEN),
        "template_name": settings.WHATSAPP_TEMPLATE_NAME or "",
        "template_lang": settings.WHATSAPP_TEMPLATE_LANG or "en",
        "api_version": settings.WHATSAPP_API_VERSION or "v21.0",
        "webhook_path": "/api/v1/webhooks/whatsapp",
    }


class WhatsAppConfigureRequest(BaseModel):
    phone_number_id: str = Field(min_length=4, max_length=64)
    access_token: str | None = Field(default=None, max_length=1024)
    template_name: str | None = Field(default=None, max_length=120)
    template_lang: str = Field(default="en", min_length=2, max_length=16)
    api_version: str = Field(default="v21.0", min_length=3, max_length=16)
    verify_token: str | None = Field(default=None, max_length=256)
    app_secret: str | None = Field(default=None, max_length=256)


class WhatsAppTestRequest(BaseModel):
    to_phone: str = Field(min_length=10, max_length=24)
    message: str = Field(
        default="SafeHer Admin Test: Official Meta WhatsApp Cloud API connection verified.",
        min_length=2,
        max_length=1000,
    )


@whatsapp_admin_router.get("/status")
async def get_whatsapp_status(
    _admin: User = Depends(require_role("admin")),
) -> dict:
    """Returns honest WhatsApp Cloud API status without ever exposing secrets."""
    return _build_status_payload()


@whatsapp_admin_router.post("/configure")
async def configure_whatsapp(
    req: WhatsAppConfigureRequest,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> dict:
    """
    Attaches official Meta WhatsApp Business Cloud API credentials for automated SOS alerts.
    Secrets stay strictly backend-only and are never returned to the browser or logged.
    """
    clean_phone_id = _clean_env_value(req.phone_number_id)
    clean_token = _clean_env_value(req.access_token) if req.access_token else None
    clean_template = _clean_env_value(req.template_name) if req.template_name else None
    clean_lang = _clean_env_value(req.template_lang) or "en"
    clean_version = _clean_env_value(req.api_version) or "v21.0"
    clean_verify = _clean_env_value(req.verify_token) if req.verify_token else None
    clean_secret = _clean_env_value(req.app_secret) if req.app_secret else None

    effective_token = clean_token or settings.WHATSAPP_ACCESS_TOKEN
    if not effective_token:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Access Token is required the first time you attach WhatsApp.",
        )

    settings.WHATSAPP_PROVIDER = "meta_cloud"
    settings.WHATSAPP_PHONE_NUMBER_ID = clean_phone_id
    settings.WHATSAPP_ACCESS_TOKEN = effective_token
    settings.WHATSAPP_TEMPLATE_NAME = clean_template
    settings.WHATSAPP_TEMPLATE_LANG = clean_lang
    settings.WHATSAPP_API_VERSION = clean_version
    if clean_verify:
        settings.WHATSAPP_WEBHOOK_VERIFY_TOKEN = clean_verify
    if clean_secret:
        settings.WHATSAPP_APP_SECRET = clean_secret

    persisted = _upsert_env_vars(
        {
            "WHATSAPP_PROVIDER": "meta_cloud",
            "WHATSAPP_PHONE_NUMBER_ID": clean_phone_id,
            "WHATSAPP_ACCESS_TOKEN": effective_token,
            "WHATSAPP_TEMPLATE_NAME": clean_template,
            "WHATSAPP_TEMPLATE_LANG": clean_lang,
            "WHATSAPP_API_VERSION": clean_version,
            "WHATSAPP_WEBHOOK_VERIFY_TOKEN": settings.WHATSAPP_WEBHOOK_VERIFY_TOKEN,
            "WHATSAPP_APP_SECRET": settings.WHATSAPP_APP_SECRET,
        }
    )

    db.add(
        AuditLog(
            actor_id=admin.id,
            action="whatsapp.configured",
            target_type="integration",
            reason=f"Attached Meta WhatsApp Cloud API (phone_number_id={clean_phone_id}, persisted_env={persisted})",
        )
    )
    await db.commit()
    logger.info(f"[WHATSAPP CONFIGURED] Admin {admin.id} attached Meta Cloud API.")
    return {**_build_status_payload(), "persisted_env": persisted}


@whatsapp_admin_router.post("/disconnect")
async def disconnect_whatsapp(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role("admin")),
) -> dict:
    """Disconnects Meta WhatsApp Cloud API and reverts cleanly to honest [MOCK] mode."""
    settings.WHATSAPP_PROVIDER = "mock"
    settings.WHATSAPP_ACCESS_TOKEN = None
    settings.WHATSAPP_PHONE_NUMBER_ID = None
    settings.WHATSAPP_TEMPLATE_NAME = None
    settings.WHATSAPP_WEBHOOK_VERIFY_TOKEN = None
    settings.WHATSAPP_APP_SECRET = None

    persisted = _upsert_env_vars(
        {
            "WHATSAPP_PROVIDER": "mock",
            "WHATSAPP_ACCESS_TOKEN": None,
            "WHATSAPP_PHONE_NUMBER_ID": None,
            "WHATSAPP_TEMPLATE_NAME": None,
            "WHATSAPP_WEBHOOK_VERIFY_TOKEN": None,
            "WHATSAPP_APP_SECRET": None,
        }
    )

    db.add(
        AuditLog(
            actor_id=admin.id,
            action="whatsapp.disconnected",
            target_type="integration",
            reason="Disconnected Meta WhatsApp Cloud API and reverted to mock mode.",
        )
    )
    await db.commit()
    return {**_build_status_payload(), "persisted_env": persisted}


@whatsapp_admin_router.post("/test")
async def send_whatsapp_test(
    req: WhatsAppTestRequest,
    _admin: User = Depends(require_role("admin")),
) -> dict:
    """Sends a real test message through Meta Cloud API and returns the honest result."""
    if settings.WHATSAPP_PROVIDER.lower() != "meta_cloud":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Attach Meta WhatsApp Cloud API credentials first before sending a live test.",
        )
    provider = MetaWhatsAppCloudProvider()
    res = await provider.send_message(to_phone=req.to_phone, message=req.message)
    return {
        "success": res.success,
        "provider": res.provider,
        "status": res.status,
        "message_id": res.message_id,
        "error_code": res.error_code,
        "error_message": res.error_message,
    }
