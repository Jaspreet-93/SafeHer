"""
Location Service — Phase 5: Route Safety & Live Location Tracking

Responsibilities:
  • Persist GPS pings from victim's device during an active SOS
  • Annotate each ping with the nearest verified SafePlace (Haversine)
  • Compute a Route Safety Score for a full incident trail
  • Provide helpers for the SSE streaming endpoint
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import logger
from app.models.location import LocationUpdate
from app.models.place import SafePlace
from app.schemas.location import LocationPushRequest, RouteSafetyScore
from app.services.place_service import haversine_distance

# ─── Safety Score constants ───────────────────────────────────────────────────
# A ping within SAFE_THRESHOLD_KM of a verified safe place counts as "safe"
SAFE_THRESHOLD_KM = 0.5   # 500 m
MAX_SCORE_DIST_KM = 10.0  # Distances beyond this cap out the danger score


def _distance_to_safety_score(avg_dist_km: float) -> float:
    """
    Converts average distance-to-safe-place (km) into a 0–100 safety score.
      0 km → 100 (always next to a safe place)
    ≥10 km → 0   (never near a safe place)
    Linear interpolation in between.
    """
    clamped = max(0.0, min(avg_dist_km, MAX_SCORE_DIST_KM))
    return round((1.0 - clamped / MAX_SCORE_DIST_KM) * 100.0, 1)


# ─── Service ──────────────────────────────────────────────────────────────────

class LocationService:

    @staticmethod
    async def push_ping(
        db: AsyncSession,
        incident_id: uuid.UUID,
        user_id: uuid.UUID,
        req: LocationPushRequest,
    ) -> LocationUpdate:
        """
        Persists a GPS ping and annotates it with the nearest verified SafePlace.
        """
        # Find nearest verified safe place (search within 20 km)
        nearest_id, nearest_dist = await LocationService._find_nearest_safe_place(
            db, req.latitude, req.longitude, radius_km=20.0
        )

        update = LocationUpdate(
            incident_id=incident_id,
            user_id=user_id,
            latitude=req.latitude,
            longitude=req.longitude,
            accuracy_metres=req.accuracy_metres,
            speed_ms=req.speed_ms,
            heading_deg=req.heading_deg,
            sequence=req.sequence,
            nearest_safe_place_id=nearest_id,
            nearest_safe_place_distance_km=nearest_dist,
        )
        db.add(update)
        await db.commit()
        await db.refresh(update)

        logger.info(
            f"[LOCATION PING] incident={incident_id} seq={req.sequence} "
            f"lat={req.latitude:.5f} lng={req.longitude:.5f} "
            f"nearest_safe={nearest_dist:.2f}km" if nearest_dist else
            f"[LOCATION PING] incident={incident_id} seq={req.sequence} "
            f"lat={req.latitude:.5f} lng={req.longitude:.5f} nearest_safe=N/A"
        )
        return update

    @staticmethod
    async def get_latest_ping(
        db: AsyncSession,
        incident_id: uuid.UUID,
    ) -> LocationUpdate | None:
        """Returns the most recent GPS ping for an incident."""
        result = await db.execute(
            select(LocationUpdate)
            .where(LocationUpdate.incident_id == incident_id)
            .order_by(LocationUpdate.recorded_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_trail(
        db: AsyncSession,
        incident_id: uuid.UUID,
        limit: int = 500,
    ) -> list[LocationUpdate]:
        """Returns the full ordered breadcrumb trail for an incident (oldest first)."""
        result = await db.execute(
            select(LocationUpdate)
            .where(LocationUpdate.incident_id == incident_id)
            .order_by(LocationUpdate.recorded_at.asc())
            .limit(limit)
        )
        return list(result.scalars().all())

    @staticmethod
    async def compute_route_safety(
        db: AsyncSession,
        incident_id: uuid.UUID,
    ) -> RouteSafetyScore:
        """
        Computes a Route Safety Score (0–100) for all GPS pings in an incident.
        Also identifies the single nearest safe place ever visited.
        """
        trail = await LocationService.get_trail(db, incident_id)

        if not trail:
            return RouteSafetyScore(
                incident_id=incident_id,
                total_pings=0,
                safety_score=50.0,  # Neutral — no data yet
            )

        distances = [
            p.nearest_safe_place_distance_km
            for p in trail
            if p.nearest_safe_place_distance_km is not None
        ]

        if not distances:
            return RouteSafetyScore(
                incident_id=incident_id,
                total_pings=len(trail),
                safety_score=50.0,
            )

        avg_dist = sum(distances) / len(distances)
        min_dist = min(distances)

        # Identify best safe place (closest ever seen)
        best_ping = min(
            (p for p in trail if p.nearest_safe_place_distance_km is not None),
            key=lambda p: p.nearest_safe_place_distance_km,  # type: ignore[arg-type]
        )
        nearest_place_id = best_ping.nearest_safe_place_id

        # Look up place name
        nearest_place_name: str | None = None
        if nearest_place_id:
            result = await db.execute(
                select(SafePlace.name).where(SafePlace.id == nearest_place_id)
            )
            nearest_place_name = result.scalar_one_or_none()

        return RouteSafetyScore(
            incident_id=incident_id,
            total_pings=len(trail),
            avg_distance_to_safe_place_km=round(avg_dist, 3),
            min_distance_to_safe_place_km=round(min_dist, 3),
            safety_score=_distance_to_safety_score(avg_dist),
            nearest_safe_place_id=nearest_place_id,
            nearest_safe_place_name=nearest_place_name,
        )

    # ── Internal helpers ──────────────────────────────────────────────────────

    @staticmethod
    async def _find_nearest_safe_place(
        db: AsyncSession,
        latitude: float,
        longitude: float,
        radius_km: float = 20.0,
    ) -> tuple[uuid.UUID | None, float | None]:
        """
        Returns (place_id, distance_km) for the nearest verified SafePlace,
        or (None, None) if none found within radius_km.
        Uses bounding-box SQL pre-filter + Haversine exact.
        """
        from app.services.place_service import bounding_box

        min_lat, max_lat, min_lng, max_lng = bounding_box(latitude, longitude, radius_km)

        result = await db.execute(
            select(SafePlace).where(
                SafePlace.is_active.is_(True),
                SafePlace.is_verified.is_(True),
                SafePlace.latitude >= min_lat,
                SafePlace.latitude <= max_lat,
                SafePlace.longitude >= min_lng,
                SafePlace.longitude <= max_lng,
            )
        )
        candidates = list(result.scalars().all())

        best_id: uuid.UUID | None = None
        best_dist: float | None = None

        for place in candidates:
            dist = haversine_distance(latitude, longitude, place.latitude, place.longitude)
            if dist <= radius_km and (best_dist is None or dist < best_dist):
                best_dist = dist
                best_id = place.id

        return best_id, (round(best_dist, 3) if best_dist is not None else None)

    @staticmethod
    async def format_sse_event(update: LocationUpdate) -> dict[str, Any]:
        """Serialises a LocationUpdate as a dict suitable for SSE JSON payload."""
        return {
            "id": str(update.id),
            "incident_id": str(update.incident_id),
            "latitude": update.latitude,
            "longitude": update.longitude,
            "accuracy_metres": update.accuracy_metres,
            "speed_ms": update.speed_ms,
            "heading_deg": update.heading_deg,
            "sequence": update.sequence,
            "nearest_safe_place_id": str(update.nearest_safe_place_id) if update.nearest_safe_place_id else None,
            "nearest_safe_place_distance_km": update.nearest_safe_place_distance_km,
            "recorded_at": update.recorded_at.isoformat(),
        }
