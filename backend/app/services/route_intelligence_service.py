from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.routing import BaseRoutingProvider, get_routing_provider
from app.models.community import CommunityReport
from app.models.place import SafePlace
from app.schemas.intelligence import (
    NearbyFacilitySummary,
    RouteAnalyzeRequest,
    RouteAnalyzeResponse,
    RouteOptionResponse,
)
from app.services.place_service import haversine_distance

EVIDENCE_NOTICE = (
    "Routes are shown with factual proximity counts only (verified facilities and fuzzed verified reports). "
    "SafeHer does NOT label routes as safe or dangerous because real-time street lighting, crowd density, "
    "and road hazards are not continuously verified."
)


def _min_distance_to_polyline_km(
    lat: float, lng: float, geometry: list[tuple[float, float]]
) -> float:
    return min(haversine_distance(lat, lng, pt[0], pt[1]) for pt in geometry)


class RouteIntelligenceService:
    """
    Module 13 — Evidence-based route corridor comparison.
    Uses only verified SafePlace facilities and fuzzed verified CommunityReport coordinates.
    """

    @staticmethod
    async def analyze_routes(
        db: AsyncSession,
        req: RouteAnalyzeRequest,
        *,
        routing_provider: BaseRoutingProvider | None = None,
    ) -> RouteAnalyzeResponse:
        provider = routing_provider or get_routing_provider()
        candidates = await provider.get_routes(
            req.origin_lat, req.origin_lng, req.dest_lat, req.dest_lng
        )
        radius_km = req.corridor_radius_m / 1000.0

        places_res = await db.execute(select(SafePlace).where(SafePlace.is_verified.is_(True)))
        verified_places = list(places_res.scalars().all())

        # Privacy rule: strictly query ONLY fuzzed display_latitude/display_longitude on verified reports
        reports_res = await db.execute(
            select(
                CommunityReport.id,
                CommunityReport.display_latitude,
                CommunityReport.display_longitude,
            ).where(CommunityReport.status == "verified")
        )
        verified_reports = list(reports_res.all())

        options: list[RouteOptionResponse] = []
        any_mock = False

        for route in candidates:
            if route.is_mock_geometry:
                any_mock = True

            matched_facilities: list[NearbyFacilitySummary] = []
            cat_counts: Counter[str] = Counter()

            for place in verified_places:
                dist_km = _min_distance_to_polyline_km(place.latitude, place.longitude, route.geometry)
                if dist_km <= radius_km:
                    cat_counts[place.category] += 1
                    matched_facilities.append(
                        NearbyFacilitySummary(
                            id=place.id,
                            name=place.name,
                            category=place.category,
                            latitude=place.latitude,
                            longitude=place.longitude,
                            distance_m=int(round(dist_km * 1000)),
                            is_24_7=bool(place.is_24_7),
                            source=getattr(place, "source", None),
                            last_verified_at=getattr(place, "last_verified_at", None),
                        )
                    )
            matched_facilities.sort(key=lambda f: f.distance_m)

            report_count = 0
            for _rid, dlat, dlng in verified_reports:
                if _min_distance_to_polyline_km(dlat, dlng, route.geometry) <= radius_km:
                    report_count += 1

            options.append(
                RouteOptionResponse(
                    route_id=route.route_id,
                    label=route.label,
                    distance_km=route.distance_km,
                    duration_minutes=route.duration_minutes,
                    geometry=[[lat, lng] for lat, lng in route.geometry],
                    source=route.source,
                    is_mock_geometry=route.is_mock_geometry,
                    verified_safe_places_count=len(matched_facilities),
                    facility_counts_by_category=dict(cat_counts),
                    verified_community_reports_count=report_count,
                    nearby_facilities=matched_facilities[:15],
                )
            )

        return RouteAnalyzeResponse(
            corridor_radius_m=req.corridor_radius_m,
            is_mock_geometry=any_mock,
            evidence_notice=EVIDENCE_NOTICE,
            routes=options,
        )
