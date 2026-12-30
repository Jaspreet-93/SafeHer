from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_role
from app.models.user import User
from app.services.maintenance_service import MaintenanceService

maintenance_router = APIRouter(prefix="/admin/maintenance", tags=["Admin Maintenance"])


@maintenance_router.post("/run")
async def trigger_maintenance_cycle(
    retention_days: int = Query(30, ge=0, le=365),
    admin: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Runs guardian ticks, email retries, retention purge, and expired share cleanup."""
    return await MaintenanceService.run_cycle(
        db, retention_days=retention_days, actor_id=admin.id
    )
