from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import logger
from app.models.location_share import LocationSharingSession
from app.services.auth_hardening_service import AuthHardeningService
from app.services.email_service import EmailService
from app.services.guardian_service import GuardianService


class MaintenanceService:
    """
    Unified background maintenance runner for recurring safety & privacy jobs.
    Each job runs in its own isolated try/except so a single failure never starves others.
    """

    @staticmethod
    async def expire_stale_shares(
        db: AsyncSession, *, now: datetime | None = None
    ) -> dict[str, int]:
        ts = now or datetime.now(timezone.utc)
        res = await db.execute(
            select(LocationSharingSession).where(
                LocationSharingSession.revoked_at.is_(None),
                LocationSharingSession.expires_at.is_not(None),
                LocationSharingSession.expires_at <= ts,
            )
        )
        expired = list(res.scalars().all())
        for session in expired:
            session.revoked_at = ts
        await db.commit()
        return {"expired_revoked": len(expired)}

    @staticmethod
    async def run_cycle(
        db: AsyncSession,
        *,
        retention_days: int = 30,
        actor_id: Any = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        ts = now or datetime.now(timezone.utc)
        results: dict[str, Any] = {"ran_at": ts.isoformat(), "jobs": {}}
        errors: list[str] = []

        async def _run(name: str, coro_fn) -> None:
            try:
                results["jobs"][name] = {"ok": True, "result": await coro_fn()}
            except Exception as exc:
                logger.error(f"[MAINTENANCE JOB FAILED] job={name} error={exc}")
                results["jobs"][name] = {"ok": False, "error": str(exc)[:300]}
                errors.append(name)

        await _run("guardian", lambda: GuardianService.process_due_events(db, now=ts))
        await _run("email_retries", lambda: EmailService.retry_due_emails(db, now=ts))
        await _run(
            "retention_purge",
            lambda: AuthHardeningService.purge_deactivated_users(
                db, retention_days=retention_days, actor_id=actor_id, now=ts
            ),
        )
        await _run("expired_shares", lambda: MaintenanceService.expire_stale_shares(db, now=ts))

        results["all_ok"] = len(errors) == 0
        results["failed_jobs"] = errors
        return results
