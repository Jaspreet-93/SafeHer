import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

OrgType = Literal["college", "university", "company", "ngo"]
OrgRole = Literal["org_admin", "coordinator", "member"]


class OrganizationCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9\-]+$")
    org_type: OrgType = "college"
    domain: str | None = Field(default=None, max_length=255)


class OrganizationResponse(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    org_type: str
    domain: str | None
    is_verified: bool
    verified_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class OrganizationMemberAddRequest(BaseModel):
    email: EmailStr
    org_role: OrgRole = "member"


class OrganizationMemberResponse(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID
    user_id: uuid.UUID
    email: str
    org_role: str
    status: str
    joined_at: datetime


class OrgAnalyticsResponse(BaseModel):
    """
    Aggregate-only analytics. Individual counts are suppressed (None) when
    active cohort size < MIN_COHORT_SIZE (5) to prevent re-identification.
    Never exposes member locations or private journeys.
    """

    org_id: uuid.UUID
    min_cohort_size: int = 5
    cohort_suppressed: bool
    active_member_count: int | None
    sos_incident_count: int | None
    journey_count: int | None
    privacy_notice: str = (
        "Aggregate-only view. Organizations never automatically see members' live locations or private journeys."
    )


class AuditLogResponse(BaseModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    org_id: uuid.UUID | None
    action: str
    target_type: str
    target_id: str | None
    reason: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class AdminOverviewResponse(BaseModel):
    total_users: int
    total_organizations: int
    verified_organizations: int
    total_incidents: int
    pending_moderation_reports: int
    notification_status_counts: dict[str, int]
    organizations: list[OrganizationResponse]


class AdminOrgVerifyRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=500)
