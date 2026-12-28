import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

CommunityCategory = Literal[
    "street_lighting",
    "damaged_infrastructure",
    "unsafe_public_spaces",
    "harassment",
    "transport_safety",
    "other",
]

ReportSeverity = Literal["low", "medium", "high"]

ReportStatus = Literal[
    "submitted",
    "under_review",
    "verified",
    "rejected",
    "resolved",
]


class CommunityReportCreate(BaseModel):
    category: CommunityCategory
    severity: ReportSeverity = "medium"
    title: str = Field(min_length=4, max_length=160)
    description: str = Field(min_length=10, max_length=2000)
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    is_anonymous: bool = True


class CommunityReportCreateResponse(BaseModel):
    id: uuid.UUID
    category: str
    severity: str
    title: str
    status: str
    is_anonymous: bool
    is_location_fuzzed: bool
    possible_duplicate: bool = False
    created_at: datetime


class CommunityReportPublicResponse(BaseModel):
    """
    Strictly public view of a community report.
    NEVER includes reporter identity, email, or exact coordinates for sensitive categories.
    """

    id: uuid.UUID
    category: str
    severity: str
    title: str
    description: str
    latitude: float  # Mapped from display_latitude (fuzzed when sensitive)
    longitude: float  # Mapped from display_longitude (fuzzed when sensitive)
    is_location_fuzzed: bool
    status: str
    source_label: str = "Community Report — User Submitted"
    distance_km: float | None = None
    created_at: datetime
    updated_at: datetime


class CommunityReportPublicListResponse(BaseModel):
    reports: list[CommunityReportPublicResponse]
    total: int
    radius_km: float | None = None


class CommunityReportFlagCreate(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class CommunityReportFlagResponse(BaseModel):
    report_id: uuid.UUID
    flag_count: int
    message: str


class ModerationActionResponse(BaseModel):
    id: uuid.UUID
    moderator_id: uuid.UUID | None
    action: str
    from_status: str | None
    to_status: str | None
    reason: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ModerationTransitionRequest(BaseModel):
    to_status: ReportStatus
    reason: str = Field(min_length=5, max_length=1000)


class CommunityReportModerationResponse(BaseModel):
    """
    Moderator-only view of a report.
    Reporter identity is intentionally omitted here and only available via the
    audited GET /community/moderation/{id}/reporter endpoint.
    """

    id: uuid.UUID
    category: str
    severity: str
    title: str
    description: str
    latitude: float
    longitude: float
    display_latitude: float
    display_longitude: float
    is_location_fuzzed: bool
    is_anonymous: bool
    status: str
    possible_duplicate_of_id: uuid.UUID | None
    flag_count: int
    created_at: datetime
    updated_at: datetime
    moderation_actions: list[ModerationActionResponse] = []


class ModerationQueueResponse(BaseModel):
    reports: list[CommunityReportModerationResponse]
    total: int


class ReporterRevealRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class ReporterIdentityResponse(BaseModel):
    report_id: uuid.UUID
    reporter_id: uuid.UUID | None
    reporter_email: str | None
    is_anonymous: bool
    audit_action_id: uuid.UUID
    viewed_at: datetime
