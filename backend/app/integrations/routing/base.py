from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class CandidateRoute:
    route_id: str
    label: str
    distance_km: float
    duration_minutes: float | None
    geometry: list[tuple[float, float]]  # list of (lat, lng)
    source: str
    is_mock_geometry: bool


class BaseRoutingProvider(ABC):
    """Provider-independent routing adapter returning candidate polylines."""

    @abstractmethod
    async def get_routes(
        self,
        origin_lat: float,
        origin_lng: float,
        dest_lat: float,
        dest_lng: float,
    ) -> list[CandidateRoute]:
        pass
