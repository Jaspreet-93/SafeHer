import math

import httpx

from app.core.config import settings
from app.core.logging import logger
from app.integrations.routing.base import BaseRoutingProvider, CandidateRoute
from app.services.place_service import haversine_distance


def _interpolate_corridor(
    lat1: float,
    lng1: float,
    lat2: float,
    lng2: float,
    offset_km: float = 0.0,
    steps: int = 8,
) -> list[tuple[float, float]]:
    """
    Computes great-circle approximation points with an optional perpendicular midpoint arc
    so users can compare nearby verified SafePlace coverage along alternate corridors.
    """
    # Local planar normal vector scaled to approximate km offset
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    avg_lat_rad = math.radians((lat1 + lat2) / 2.0)
    cos_lat = max(0.1, math.cos(avg_lat_rad))
    dx = dlng * cos_lat
    dy = dlat
    norm = math.hypot(dx, dy) or 1.0
    nx = -dy / norm
    ny = dx / norm

    deg_per_km_lat = 1.0 / 111.0
    deg_per_km_lng = 1.0 / (111.0 * cos_lat)

    points: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / steps
        arch = math.sin(math.pi * t) * offset_km
        lat = lat1 + dlat * t + ny * arch * deg_per_km_lat
        lng = lng1 + dlng * t + nx * arch * deg_per_km_lng
        points.append((round(lat, 6), round(lng, 6)))
    return points


def _polyline_distance_km(points: list[tuple[float, float]]) -> float:
    total = 0.0
    for i in range(1, len(points)):
        total += haversine_distance(points[i - 1][0], points[i - 1][1], points[i][0], points[i][1])
    return round(total, 2)


class CorridorMockRoutingProvider(BaseRoutingProvider):
    """
    Offline corridor approximation ([MOCK] geometry — NOT turn-by-turn road navigation).
    Produces 3 reference corridors (direct + two lateral arcs) so verified SafePlace coverage
    can be compared honestly without external routing credentials.
    """

    async def get_routes(
        self,
        origin_lat: float,
        origin_lng: float,
        dest_lat: float,
        dest_lng: float,
    ) -> list[CandidateRoute]:
        direct_km = haversine_distance(origin_lat, origin_lng, dest_lat, dest_lng)
        offset_km = min(0.8, max(0.18, direct_km * 0.14))

        specs = [
            ("corridor_direct", "Direct corridor estimate", 0.0),
            ("corridor_north_east", "Alternate corridor A (offset)", offset_km),
            ("corridor_south_west", "Alternate corridor B (offset)", -offset_km),
        ]
        routes: list[CandidateRoute] = []
        for route_id, label, off in specs:
            pts = _interpolate_corridor(origin_lat, origin_lng, dest_lat, dest_lng, offset_km=off)
            dist = _polyline_distance_km(pts)
            routes.append(
                CandidateRoute(
                    route_id=route_id,
                    label=label,
                    distance_km=dist,
                    duration_minutes=None,  # Honest: no road speed/traffic data
                    geometry=pts,
                    source="corridor_estimate_mock",
                    is_mock_geometry=True,
                )
            )
        return routes


class OsrmRoutingProvider(BaseRoutingProvider):
    """
    Optional OSRM-compatible road routing provider (self-hosted or configured via OSRM_BASE_URL).
    Falls back explicitly to CorridorMockRoutingProvider (labeled is_mock_geometry=True) on error.
    """

    def __init__(
        self,
        base_url: str | None = None,
        timeout: float | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = (base_url or settings.OSRM_BASE_URL or "").rstrip("/")
        self.timeout = timeout or settings.ROUTING_TIMEOUT_SECONDS
        self.transport = transport

    async def get_routes(
        self,
        origin_lat: float,
        origin_lng: float,
        dest_lat: float,
        dest_lng: float,
    ) -> list[CandidateRoute]:
        if not self.base_url:
            return await CorridorMockRoutingProvider().get_routes(
                origin_lat, origin_lng, dest_lat, dest_lng
            )

        url = (
            f"{self.base_url}/route/v1/driving/"
            f"{origin_lng},{origin_lat};{dest_lng},{dest_lat}"
            f"?alternatives=true&overview=simplified&geometries=geojson"
        )
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
                res = await client.get(url)
            res.raise_for_status()
            data = res.json()
            raw_routes = data.get("routes") or []
            parsed: list[CandidateRoute] = []
            for idx, r in enumerate(raw_routes[:3]):
                coords = r.get("geometry", {}).get("coordinates") or []
                geometry = [(round(c[1], 6), round(c[0], 6)) for c in coords if len(c) >= 2]
                if not geometry:
                    continue
                parsed.append(
                    CandidateRoute(
                        route_id=f"osrm_route_{idx + 1}",
                        label=f"Road route {idx + 1}",
                        distance_km=round(float(r.get("distance", 0.0)) / 1000.0, 2),
                        duration_minutes=round(float(r.get("duration", 0.0)) / 60.0, 1),
                        geometry=geometry,
                        source="osrm",
                        is_mock_geometry=False,
                    )
                )
            if parsed:
                return parsed
        except Exception as exc:
            logger.warning(f"[OSRM ROUTING FALLBACK] Using corridor estimate: {exc}")

        return await CorridorMockRoutingProvider().get_routes(
            origin_lat, origin_lng, dest_lat, dest_lng
        )
