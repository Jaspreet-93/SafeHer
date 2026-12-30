"""
Organization & Platform Admin Service — Modules 15 & 16

Guarantees:
  • Strict tenant isolation: every org-level query scopes to `org_id` and
    verifies active membership + required `org_role` inside THAT org.
  • Aggregate-only analytics suppress counts below `MIN_COHORT_SIZE` (5).
  • Organizations NEVER see members' live locations or private journeys.
  • Append-only `AuditLog` entry recorded for every sensitive mutation.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import set_rls_org_context
from app.core.errors import ForbiddenException, NotFoundException, ValidationException
from app.models.community import CommunityReport
from app.models.guardian import Journey
from app.models.incident import EmergencyIncident, EmergencyNotification
from app.models.organization import AuditLog, Organization, OrganizationMember
from app.models.user import User
from app.schemas.organization import (
    AdminOverviewResponse,
    OrgAnalyticsResponse,
    OrganizationCreateRequest,
    OrganizationMemberAddRequest,
    OrganizationMemberResponse,
    OrganizationResponse,
)

MIN_COHORT_SIZE = 5


class OrgAdminService:
    @staticmethod
    async def _require_org_role(
        db: AsyncSession,
        org_id: uuid.UUID,
        user_id: uuid.UUID,
        allowed_roles: set[str],
    ) -> OrganizationMember:
        await set_rls_org_context(db, org_id)
        res = await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.org_id == org_id,
                OrganizationMember.user_id == user_id,
                OrganizationMember.status == "active",
            )
        )
        member = res.scalar_one_or_none()
        if not member or member.org_role not in allowed_roles:
            raise ForbiddenException("Insufficient permissions for this organization.")
        return member

    @staticmethod
    async def create_org(
        db: AsyncSession, creator: User, req: OrganizationCreateRequest
    ) -> Organization:
        existing = await db.execute(
            select(Organization).where(Organization.slug == req.slug.lower())
        )
        if existing.scalar_one_or_none():
            raise ValidationException(f"Organization slug '{req.slug}' is already taken.")

        now = datetime.now(timezone.utc)
        org = Organization(
            name=req.name.strip(),
            slug=req.slug.lower().strip(),
            org_type=req.org_type,
            domain=req.domain.strip().lower() if req.domain else None,
            is_verified=False,
            created_at=now,
            updated_at=now,
        )
        db.add(org)
        await db.flush()

        db.add(
            OrganizationMember(
                org_id=org.id,
                user_id=creator.id,
                org_role="org_admin",
                status="active",
                joined_at=now,
            )
        )
        db.add(
            AuditLog(
                actor_id=creator.id,
                org_id=org.id,
                action="org.created",
                target_type="organization",
                target_id=str(org.id),
                reason=f"Created organization '{org.name}'",
                created_at=now,
            )
        )
        await db.commit()
        await db.refresh(org)
        return org

    @staticmethod
    async def list_my_orgs(db: AsyncSession, user_id: uuid.UUID) -> list[Organization]:
        res = await db.execute(
            select(Organization)
            .join(OrganizationMember, OrganizationMember.org_id == Organization.id)
            .where(
                OrganizationMember.user_id == user_id,
                OrganizationMember.status == "active",
            )
            .order_by(Organization.created_at.desc())
        )
        return list(res.scalars().all())

    @staticmethod
    async def list_members(
        db: AsyncSession, org_id: uuid.UUID, actor: User
    ) -> list[OrganizationMemberResponse]:
        await OrgAdminService._require_org_role(
            db, org_id, actor.id, {"org_admin", "coordinator"}
        )
        res = await db.execute(
            select(OrganizationMember, User.email)
            .join(User, User.id == OrganizationMember.user_id)
            .where(
                OrganizationMember.org_id == org_id,
                OrganizationMember.status == "active",
            )
            .order_by(OrganizationMember.joined_at.asc())
        )
        return [
            OrganizationMemberResponse(
                id=m.id,
                org_id=m.org_id,
                user_id=m.user_id,
                email=email,
                org_role=m.org_role,
                status=m.status,
                joined_at=m.joined_at,
            )
            for m, email in res.all()
        ]

    @staticmethod
    async def add_member(
        db: AsyncSession,
        org_id: uuid.UUID,
        actor: User,
        req: OrganizationMemberAddRequest,
    ) -> OrganizationMemberResponse:
        await OrgAdminService._require_org_role(db, org_id, actor.id, {"org_admin"})

        user_res = await db.execute(select(User).where(User.email == req.email.lower()))
        target_user = user_res.scalar_one_or_none()
        if not target_user:
            raise NotFoundException("User account with that email was not found.")

        existing_res = await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.org_id == org_id,
                OrganizationMember.user_id == target_user.id,
            )
        )
        existing = existing_res.scalar_one_or_none()
        now = datetime.now(timezone.utc)
        if existing:
            if existing.status == "active":
                raise ValidationException("User is already an active member of this organization.")
            existing.status = "active"
            existing.org_role = req.org_role
            existing.joined_at = now
            member = existing
        else:
            member = OrganizationMember(
                org_id=org_id,
                user_id=target_user.id,
                org_role=req.org_role,
                status="active",
                joined_at=now,
            )
            db.add(member)
            await db.flush()

        db.add(
            AuditLog(
                actor_id=actor.id,
                org_id=org_id,
                action="org.member_added",
                target_type="organization_member",
                target_id=str(member.id),
                reason=f"Added member with role '{req.org_role}'",
                created_at=now,
            )
        )
        await db.commit()
        return OrganizationMemberResponse(
            id=member.id,
            org_id=member.org_id,
            user_id=member.user_id,
            email=target_user.email,
            org_role=member.org_role,
            status=member.status,
            joined_at=member.joined_at,
        )

    @staticmethod
    async def remove_member(
        db: AsyncSession, org_id: uuid.UUID, actor: User, member_id: uuid.UUID
    ) -> None:
        await OrgAdminService._require_org_role(db, org_id, actor.id, {"org_admin"})
        res = await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.id == member_id,
                OrganizationMember.org_id == org_id,
                OrganizationMember.status == "active",
            )
        )
        member = res.scalar_one_or_none()
        if not member:
            raise NotFoundException("Organization member not found.")
        member.status = "removed"
        db.add(
            AuditLog(
                actor_id=actor.id,
                org_id=org_id,
                action="org.member_removed",
                target_type="organization_member",
                target_id=str(member.id),
                reason="Removed from organization by org_admin",
            )
        )
        await db.commit()

    @staticmethod
    async def get_org_analytics(
        db: AsyncSession, org_id: uuid.UUID, actor: User
    ) -> OrgAnalyticsResponse:
        await OrgAdminService._require_org_role(
            db, org_id, actor.id, {"org_admin", "coordinator"}
        )
        member_ids_res = await db.execute(
            select(OrganizationMember.user_id).where(
                OrganizationMember.org_id == org_id,
                OrganizationMember.status == "active",
            )
        )
        member_ids = [row[0] for row in member_ids_res.all()]
        active_count = len(member_ids)

        if active_count < MIN_COHORT_SIZE:
            return OrgAnalyticsResponse(
                org_id=org_id,
                min_cohort_size=MIN_COHORT_SIZE,
                cohort_suppressed=True,
                active_member_count=None,
                sos_incident_count=None,
                journey_count=None,
            )

        sos_count = (
            await db.execute(
                select(func.count(EmergencyIncident.id)).where(
                    EmergencyIncident.user_id.in_(member_ids)
                )
            )
        ).scalar_one() or 0
        journey_count = (
            await db.execute(
                select(func.count(Journey.id)).where(Journey.user_id.in_(member_ids))
            )
        ).scalar_one() or 0

        return OrgAnalyticsResponse(
            org_id=org_id,
            min_cohort_size=MIN_COHORT_SIZE,
            cohort_suppressed=False,
            active_member_count=active_count,
            sos_incident_count=sos_count,
            journey_count=journey_count,
        )

    # ── Platform Admin ────────────────────────────────────────────────────────

    @staticmethod
    async def get_admin_overview(db: AsyncSession) -> AdminOverviewResponse:
        total_users = (await db.execute(select(func.count(User.id)))).scalar_one() or 0
        total_orgs = (await db.execute(select(func.count(Organization.id)))).scalar_one() or 0
        verified_orgs = (
            await db.execute(
                select(func.count(Organization.id)).where(Organization.is_verified.is_(True))
            )
        ).scalar_one() or 0
        total_incidents = (
            await db.execute(select(func.count(EmergencyIncident.id)))
        ).scalar_one() or 0
        pending_mod = (
            await db.execute(
                select(func.count(CommunityReport.id)).where(
                    CommunityReport.status.in_(("submitted", "under_review"))
                )
            )
        ).scalar_one() or 0

        notif_res = await db.execute(
            select(EmergencyNotification.status, func.count(EmergencyNotification.id)).group_by(
                EmergencyNotification.status
            )
        )
        notif_counts = {str(st): int(cnt) for st, cnt in notif_res.all()}

        orgs_res = await db.execute(
            select(Organization).order_by(Organization.created_at.desc()).limit(50)
        )
        orgs = [OrganizationResponse.model_validate(o) for o in orgs_res.scalars().all()]

        return AdminOverviewResponse(
            total_users=total_users,
            total_organizations=total_orgs,
            verified_organizations=verified_orgs,
            total_incidents=total_incidents,
            pending_moderation_reports=pending_mod,
            notification_status_counts=notif_counts,
            organizations=orgs,
        )

    @staticmethod
    async def verify_org(
        db: AsyncSession, admin_user: User, org_id: uuid.UUID, reason: str
    ) -> Organization:
        res = await db.execute(select(Organization).where(Organization.id == org_id))
        org = res.scalar_one_or_none()
        if not org:
            raise NotFoundException("Organization not found.")
        now = datetime.now(timezone.utc)
        org.is_verified = True
        org.verified_at = now
        org.updated_at = now
        db.add(
            AuditLog(
                actor_id=admin_user.id,
                org_id=org.id,
                action="admin.org_verified",
                target_type="organization",
                target_id=str(org.id),
                reason=reason.strip(),
                created_at=now,
            )
        )
        await db.commit()
        await db.refresh(org)
        return org

    @staticmethod
    async def list_audit_logs(db: AsyncSession, limit: int = 100) -> list[AuditLog]:
        res = await db.execute(
            select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
        )
        return list(res.scalars().all())
