import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class RouteAnalyzeRequest(BaseModel):
    origin_lat: float = Field(..., ge=-90.0, le=90.0)
    origin_lng: float = Field(..., ge=-180.0, le=180.0)
    dest_lat: float = Field(..., ge=-90.0, le=90.0)
    dest_lng: float = Field(..., ge=-180.0, le=180.0)
    corridor_radius_m: int = Field(default=500, ge=100, le=2000)


class NearbyFacilitySummary(BaseModel):
    id: uuid.UUID
    name: str
    category: str
    latitude: float
    longitude: float
    distance_m: int
    is_24_7: bool
    source: str | None = None
    last_verified_at: datetime | None = None


class RouteOptionResponse(BaseModel):
    route_id: str
    label: str
    distance_km: float
    duration_minutes: float | None = None
    geometry: list[list[float]]  # [[lat, lng], ...]
    source: str
    is_mock_geometry: bool
    verified_safe_places_count: int
    facility_counts_by_category: dict[str, int]
    verified_community_reports_count: int
    nearby_facilities: list[NearbyFacilitySummary]


class RouteAnalyzeResponse(BaseModel):
    corridor_radius_m: int
    is_mock_geometry: bool
    evidence_notice: str
    routes: list[RouteOptionResponse]


class AnalyticsBucket(BaseModel):
    label: str
    count: int | None
    suppressed: bool


class SafetyTrendsResponse(BaseModel):
    window_days: int
    cohort_floor: int
    sos_total: int | None
    sos_suppressed: bool
    journeys_total: int | None
    journeys_suppressed: bool
    verified_reports_by_category: list[AnalyticsBucket]
    sos_by_time_window: list[AnalyticsBucket]
    disclaimer: str


class JourneySignal(BaseModel):
    signal_type: str
    severity: str  # info | notice
    message: str
    observed_value: str | None = None


class JourneySignalsResponse(BaseModel):
    journey_id: uuid.UUID
    status: str
    disclaimer: str
    signals: list[JourneySignal]
