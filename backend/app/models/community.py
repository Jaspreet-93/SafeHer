import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.user import GUID

COMMUNITY_CATEGORIES = (
    "street_lighting",
    "damaged_infrastructure",
    "unsafe_public_spaces",
    "harassment",
    "transport_safety",
    "other",
)

SENSITIVE_CATEGORIES = frozenset({"harassment"})

REPORT_STATUSES = (
    "submitted",
    "under_review",
    "verified",
    "rejected",
    "resolved",
)

REPORT_SEVERITIES = ("low", "medium", "high")


class CommunityReport(Base):
    """
    User-submitted community safety or infrastructure report.

    Privacy model:
      - Exact coordinates (`latitude`, `longitude`) are stored for moderator triage only.
      - Public APIs ALWAYS serve `display_latitude` / `display_longitude`, which are
        deterministically fuzzed (~250–350m displacement) for sensitive categories
        such as `harassment`.
      - `reporter_id` is NEVER included in public response schemas.
    """

    __tablename__ = "community_reports"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)

    # Reporter identity (nullable to preserve report if account is deleted; never exposed publicly)
    reporter_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_anonymous: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Content
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(16), default="medium", nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)

    # Exact coordinates (moderator-only for sensitive categories)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)

    # Public display coordinates (fuzzed for sensitive categories; anti-triangulation)
    display_latitude: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    display_longitude: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    is_location_fuzzed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Moderation state machine: submitted -> under_review -> (verified | rejected) -> resolved
    status: Mapped[str] = mapped_column(String(32), default="submitted", nullable=False, index=True)

    # Duplicate hint (same category within ~100m & 24h)
    possible_duplicate_of_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID,
        ForeignKey("community_reports.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Anti-abuse counter
    flag_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    moderation_actions: Mapped[list["ReportModerationAction"]] = relationship(
        "ReportModerationAction",
        back_populates="report",
        cascade="all, delete-orphan",
        order_by="ReportModerationAction.created_at.asc()",
    )
    abuse_flags: Mapped[list["ReportAbuseFlag"]] = relationship(
        "ReportAbuseFlag",
        back_populates="report",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("ix_community_reports_status_created", "status", "created_at"),
        Index("ix_community_reports_display_coords", "display_latitude", "display_longitude"),
    )


class ReportModerationAction(Base):
    """
    Append-only audit trail for every moderator transition and reporter-identity reveal.
    """

    __tablename__ = "report_moderation_actions"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    report_id: Mapped[uuid.UUID] = mapped_column(
        GUID,
        ForeignKey("community_reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    moderator_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    report: Mapped["CommunityReport"] = relationship(
        "CommunityReport", back_populates="moderation_actions"
    )


class ReportAbuseFlag(Base):
    """
    Tracks abuse/spam flags submitted against a community report.
    Unique constraint prevents one user from inflating flag_count repeatedly.
    """

    __tablename__ = "report_abuse_flags"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    report_id: Mapped[uuid.UUID] = mapped_column(
        GUID,
        ForeignKey("community_reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    flagger_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    report: Mapped["CommunityReport"] = relationship(
        "CommunityReport", back_populates="abuse_flags"
    )

    __table_args__ = (
        UniqueConstraint("report_id", "flagger_id", name="uq_report_abuse_flag_once"),
    )
