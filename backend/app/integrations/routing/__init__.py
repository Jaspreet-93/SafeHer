from app.core.config import settings
from app.integrations.routing.base import BaseRoutingProvider, CandidateRoute
from app.integrations.routing.osrm_provider import (
    CorridorMockRoutingProvider,
    OsrmRoutingProvider,
)


def get_routing_provider() -> BaseRoutingProvider:
    name = (settings.ROUTING_PROVIDER or "corridor_mock").strip().lower()
    if name == "osrm" and settings.OSRM_BASE_URL:
        return OsrmRoutingProvider()
    return CorridorMockRoutingProvider()


__all__ = [
    "BaseRoutingProvider",
    "CandidateRoute",
    "CorridorMockRoutingProvider",
    "OsrmRoutingProvider",
    "get_routing_provider",
]
