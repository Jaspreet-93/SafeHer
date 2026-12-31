from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    app_name: str
    environment: str
    timestamp: datetime
    version: str
    integrations: dict[str, str]
    emergency_fallback_number: str


@router.get("/health", response_model=HealthResponse, tags=["Health"])
async def get_health() -> HealthResponse:
    """Liveness check endpoint providing system status and integration modes."""
    return HealthResponse(
        status="healthy",
        app_name=settings.APP_NAME,
        environment=settings.APP_ENV,
        timestamp=datetime.now(timezone.utc),
        version="0.1.0",
        integrations={
            "sms": f"[{settings.SMS_PROVIDER.upper()}]",
            "whatsapp": f"[{settings.WHATSAPP_PROVIDER.upper()}]",
            "push": f"[{settings.PUSH_PROVIDER.upper()}]",
            "email": f"[{settings.EMAIL_PROVIDER.upper()}]",
            "maps": f"[{settings.MAPS_PROVIDER.upper()}]",
            "payments": f"[{settings.PAYMENTS_PROVIDER.upper()}]",
            "llm": f"[{settings.LLM_PROVIDER.upper()}]",
        },
        emergency_fallback_number=settings.EMERGENCY_NUMBER_PRIMARY,
    )


@router.get("/ready", tags=["Health"])
async def get_ready(
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """
    Readiness probe executing real connectivity checks against the database
    and (when available) Redis. Never reports static success.
    """
    db_status = "ok"
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:
        db_status = f"unavailable: {type(exc).__name__}"

    redis_status = "not_configured"
    if settings.APP_ENV.lower() == "testing":
        redis_status = "skipped_in_testing"
    else:
        try:
            import redis.asyncio as aioredis  # type: ignore[import-not-found]

            client = aioredis.from_url(settings.REDIS_URL, socket_connect_timeout=1.5)
            try:
                pong = await client.ping()
                redis_status = "ok" if pong else "unavailable"
            finally:
                await client.aclose()
        except ImportError:
            redis_status = "client_not_installed"
        except Exception as exc:
            redis_status = f"unavailable: {type(exc).__name__}"

    is_ready = db_status == "ok" and (
        redis_status in ("ok", "skipped_in_testing", "client_not_installed")
        or settings.APP_ENV.lower() != "production"
    )
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {
        "status": "ready" if is_ready else "degraded",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "database": db_status,
        "redis": redis_status,
    }
