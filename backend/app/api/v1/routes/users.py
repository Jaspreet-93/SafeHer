from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_active_user, require_role
from app.models.user import User
from app.schemas.auth import HardEraseAccountRequest
from app.schemas.user import (
    ProfileResponse,
    UserProfileUpdate,
    UserWithProfileResponse,
)
from app.services.auth_hardening_service import AuthHardeningService
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["Users & Profiles"])


@router.get("/me", response_model=UserWithProfileResponse)
async def get_my_profile(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> UserWithProfileResponse:
    """Returns the authenticated user's account details and profile."""
    user = await UserService.get_user_with_profile(db, current_user.id)
    return user


@router.put("/me/profile", response_model=ProfileResponse)
async def update_my_profile(
    req: UserProfileUpdate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> ProfileResponse:
    """Updates voluntary emergency contact notes and profile preferences."""
    profile = await UserService.update_profile(db, current_user.id, req)
    return profile


@router.delete("/me", status_code=status.HTTP_200_OK)
async def delete_my_account(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Initiates user-requested account deactivation and cascades session revocation."""
    await UserService.deactivate_account(db, current_user.id)
    return {
        "status": "deactivated",
        "message": "Account has been deactivated. Data retention and erasure workflow initiated.",
    }


@router.post("/me/erase", status_code=status.HTTP_200_OK)
async def permanently_erase_my_account(
    req: HardEraseAccountRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Permanently deletes the user's account and cascades all personal data."""
    if not req.confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirm=true is required for permanent account erasure.",
        )
    erased_id = await AuthHardeningService.permanently_erase_user(
        db, current_user, password=req.password
    )
    return {
        "status": "erased",
        "reference_id": erased_id,
        "message": "Your account and associated personal data have been permanently erased.",
    }


@router.post("/admin/purge-deactivated", status_code=status.HTTP_200_OK)
async def purge_deactivated_accounts(
    retention_days: int = Query(30, ge=0, le=365),
    admin: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """Purges accounts deactivated longer than retention_days (admin only)."""
    return await AuthHardeningService.purge_deactivated_users(
        db, retention_days=retention_days, actor_id=admin.id
    )


@router.get("/admin/overview", dependencies=[Depends(require_role("admin"))])
async def admin_only_overview() -> dict[str, str]:
    """Protected endpoint for verifying Role-Based Access Control (RBAC). Only accessible by admins."""
    return {"status": "authorized", "scope": "platform_admin"}
