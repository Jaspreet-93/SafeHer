import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.user import GUID


class LocationUpdate(Base):
    """
    GPS ping emitted by a victim's device during an active SOS incident.
    Stored as a time-ordered breadcrumb trail.
    """

    __tablename__ = "location_updates"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)

    incident_id: Mapped[uuid.UUID] = mapped_column(
        GUID,
        ForeignKey("emergency_incidents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # WGS84 coordinates
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)

    # Device-reported accuracy in metres (nullable — not all devices supply it)
    accuracy_metres: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Device-reported speed (m/s) and heading (degrees, 0=North)
    speed_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    heading_deg: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Sequence number for ordering within an incident (monotone, client-assigned)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Safety context computed at ingest time
    nearest_safe_place_id: Mapped[uuid.UUID | None] = mapped_column(GUID, nullable=True)
    nearest_safe_place_distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)

    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )

    # Relationships
    incident: Mapped["EmergencyIncident"] = relationship(  # noqa: F821
        "EmergencyIncident", back_populates="location_updates"
    )

    __table_args__ = (
        # Composite index for efficient trail queries: incident + time-ordered
        Index("ix_location_updates_incident_recorded", "incident_id", "recorded_at"),
    )
