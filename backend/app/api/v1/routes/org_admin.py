"""
Organization & Platform Admin API Routes — Modules 15 & 16
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_active_user, require_role
from app.models.user import User
from app.schemas.organization import (
    AdminOrgVerifyRequest,
    AdminOverviewResponse,
    AuditLogResponse,
    OrgAnalyticsResponse,
    OrganizationCreateRequest,
    OrganizationMemberAddRequest,
    OrganizationMemberResponse,
    OrganizationResponse,
)
from app.services.org_admin_service import OrgAdminService

orgs_router = APIRouter(prefix="/orgs", tags=["Organizations"])
admin_router = APIRouter(prefix="/admin", tags=["Platform Admin"])


# ─── Organizations ────────────────────────────────────────────────────────────

@orgs_router.post("", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
async def create_organization(
    req: OrganizationCreateRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> OrganizationResponse:
    org = await OrgAdminService.create_org(db, current_user, req)
    return OrganizationResponse.model_validate(org)


@orgs_router.get("/mine", response_model=list[OrganizationResponse])
async def list_my_organizations(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> list[OrganizationResponse]:
    orgs = await OrgAdminService.list_my_orgs(db, current_user.id)
    return [OrganizationResponse.model_validate(o) for o in orgs]


@orgs_router.get("/{org_id}/members", response_model=list[OrganizationMemberResponse])
async def list_org_members(
    org_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> list[OrganizationMemberResponse]:
    return await OrgAdminService.list_members(db, org_id, current_user)


@orgs_router.post(
    "/{org_id}/members",
    response_model=OrganizationMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_org_member(
    org_id: uuid.UUID,
    req: OrganizationMemberAddRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> OrganizationMemberResponse:
    return await OrgAdminService.add_member(db, org_id, current_user, req)


@orgs_router.delete("/{org_id}/members/{member_id}", status_code=status.HTTP_200_OK)
async def remove_org_member(
    org_id: uuid.UUID,
    member_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    await OrgAdminService.remove_member(db, org_id, current_user, member_id)
    return {"status": "removed", "message": "Organization member removed."}


@orgs_router.get("/{org_id}/analytics", response_model=OrgAnalyticsResponse)
async def get_org_analytics(
    org_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> OrgAnalyticsResponse:
    return await OrgAdminService.get_org_analytics(db, org_id, current_user)


# ─── Platform Admin ───────────────────────────────────────────────────────────

@admin_router.get(
    "/overview",
    response_model=AdminOverviewResponse,
    dependencies=[Depends(require_role("admin"))],
)
async def get_admin_overview(
    db: AsyncSession = Depends(get_db),
) -> AdminOverviewResponse:
    return await OrgAdminService.get_admin_overview(db)


@admin_router.post("/orgs/{org_id}/verify", response_model=OrganizationResponse)
async def verify_organization(
    org_id: uuid.UUID,
    req: AdminOrgVerifyRequest,
    admin_user: User = Depends(require_role("admin")),
    db: AsyncSession = Depends(get_db),
) -> OrganizationResponse:
    org = await OrgAdminService.verify_org(db, admin_user, org_id, req.reason)
    return OrganizationResponse.model_validate(org)


@admin_router.get(
    "/audit-logs",
    response_model=list[AuditLogResponse],
    dependencies=[Depends(require_role("admin"))],
)
async def list_audit_logs(
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    db: AsyncSession = Depends(get_db),
) -> list[AuditLogResponse]:
    logs = await OrgAdminService.list_audit_logs(db, limit=limit)
    return [AuditLogResponse.model_validate(a) for a in logs]
