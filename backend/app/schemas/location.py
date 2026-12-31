import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class LocationPushRequest(BaseModel):
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    accuracy_metres: float | None = Field(default=None, ge=0.0)
    speed_ms: float | None = Field(default=None, ge=0.0)
    heading_deg: float | None = Field(default=None, ge=0.0, le=360.0)
    sequence: int = Field(default=0, ge=0)
    # Client-side UTC timestamp (optional; server records its own too)
    recorded_at: datetime | None = None


class LocationUpdateResponse(BaseModel):
    id: uuid.UUID
    incident_id: uuid.UUID
    latitude: float
    longitude: float
    accuracy_metres: float | None = None
    speed_ms: float | None = None
    heading_deg: float | None = None
    sequence: int
    nearest_safe_place_id: uuid.UUID | None = None
    nearest_safe_place_distance_km: float | None = None
    recorded_at: datetime

    model_config = {"from_attributes": True}


class LocationTrailResponse(BaseModel):
    incident_id: uuid.UUID
    total_pings: int
    updates: list[LocationUpdateResponse]
    incident_status: str | None = None
    trigger_latitude: float | None = None
    trigger_longitude: float | None = None
    trigger_accuracy_m: float | None = None
    trigger_timestamp: datetime | None = None


class RouteSafetyScore(BaseModel):
    """
    A computed safety assessment for the route covered so far in an incident.
    """
    incident_id: uuid.UUID
    total_pings: int
    # Average distance (km) to nearest verified safe place across all pings
    avg_distance_to_safe_place_km: float | None = None
    # Minimum distance ever achieved (best safety moment)
    min_distance_to_safe_place_km: float | None = None
    # Safety score 0–100 (100 = always within 500m of a safe place)
    safety_score: float
    nearest_safe_place_id: uuid.UUID | None = None
    nearest_safe_place_name: str | None = None
