"""
Journey Guardian & Safety Timer Models — Modules 5 & 6

Safety rules encoded in schema:
  • Both Journey and SafetyTimer transition through an explicit prompt-first
    grace state (`awaiting_checkin_response` / `expired_grace`) before escalating.
  • `escalated_at` acts as a durable single-shot guard so repeated worker ticks
    never spam trusted contacts with duplicate alerts.
  • `escalation_reason` records why an automatic alert fired for transparency.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.user import GUID


class Journey(Base):
    __tablename__ = "journeys"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(String(160), nullable=False)
    origin_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    origin_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    origin_lng: Mapped[float | None] = mapped_column(Float, nullable=True)

    destination_label: Mapped[str] = mapped_column(String(255), nullable=False)
    destination_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    destination_lng: Mapped[float | None] = mapped_column(Float, nullable=True)

    # State machine: active -> awaiting_checkin_response -> (active | completed | cancelled | escalated)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False, index=True)

    eta_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    checkin_interval_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    next_checkin_due_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    grace_window_minutes: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    grace_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )

    # Latest reported location (always stored with timestamp & accuracy)
    last_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_location_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    escalation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    escalation_dispatch_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    participants: Mapped[list["JourneyParticipant"]] = relationship(
        "JourneyParticipant", back_populates="journey", cascade="all, delete-orphan"
    )
    checkins: Mapped[list["JourneyCheckin"]] = relationship(
        "JourneyCheckin",
        back_populates="journey",
        cascade="all, delete-orphan",
        order_by="JourneyCheckin.recorded_at.desc()",
    )

    __table_args__ = (
        Index("ix_journeys_status_due", "status", "next_checkin_due_at"),
        Index("ix_journeys_status_grace", "status", "grace_expires_at"),
    )


class JourneyParticipant(Base):
    __tablename__ = "journey_participants"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    journey_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("journeys.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("emergency_contacts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    share_location: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivery_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    journey: Mapped["Journey"] = relationship("Journey", back_populates="participants")


class JourneyCheckin(Base):
    __tablename__ = "journey_checkins"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    journey_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("journeys.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # ok | prompt_sent | missed | escalated
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    journey: Mapped["Journey"] = relationship("Journey", back_populates="checkins")


class SafetyTimer(Base):
    __tablename__ = "safety_timers"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    label: Mapped[str] = mapped_column(String(160), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    reminder_minutes_before: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    grace_window_minutes: Mapped[int] = mapped_column(Integer, default=5, nullable=False)

    # State machine: running -> reminder_sent -> expired_grace -> (confirmed_safe | cancelled | escalated)
    status: Mapped[str] = mapped_column(String(32), default="running", nullable=False, index=True)

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    grace_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )

    escalation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    escalation_dispatch_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_safe_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    contacts: Mapped[list["SafetyTimerContact"]] = relationship(
        "SafetyTimerContact", back_populates="timer", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_safety_timers_status_expires", "status", "expires_at"),
        Index("ix_safety_timers_status_grace", "status", "grace_expires_at"),
    )


class SafetyTimerContact(Base):
    __tablename__ = "safety_timer_contacts"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    timer_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("safety_timers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("emergency_contacts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivery_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    timer: Mapped["SafetyTimer"] = relationship("SafetyTimer", back_populates="contacts")
