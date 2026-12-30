import time
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx

from app.core.logging import logger
from app.services.place_service import haversine_distance

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
_CACHE_TTL_SECONDS = 300
_cache: dict[tuple[float, float, int, str], tuple[float, list[dict[str, Any]]]] = {}

_CATEGORY_TO_OSM_FILTERS: dict[str, list[str]] = {
    "police_station": ['node["amenity"="police"]', 'way["amenity"="police"]'],
    "hospital_24_7": ['node["amenity"="hospital"]', 'way["amenity"="hospital"]'],
    "pharmacy": ['node["amenity"="pharmacy"]', 'way["amenity"="pharmacy"]'],
    "transit_hub": ['node["railway"="station"]', 'node["amenity"="bus_station"]'],
}


def _map_osm_category(tags: dict[str, str]) -> str | None:
    amenity = tags.get("amenity")
    if amenity == "police":
        return "police_station"
    if amenity == "hospital":
        return "hospital_24_7"
    if amenity == "pharmacy":
        return "pharmacy"
    if amenity == "bus_station" or tags.get("railway") == "station":
        return "transit_hub"
    return None


async def fetch_osm_nearby_places(
    *,
    latitude: float,
    longitude: float,
    radius_km: float,
    category: str | None = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """
    Queries OpenStreetMap Overpass API for real emergency facilities near any coordinate.
    Honestly marks results `is_verified=False` and `source='openstreetmap_overpass'`.
    Never invents fake places; returns [] on timeout or network failure.
    """
    if category and category not in _CATEGORY_TO_OSM_FILTERS:
        return []

    radius_m = int(min(15000, max(500, radius_km * 1000)))
    cache_key = (round(latitude, 2), round(longitude, 2), radius_m, category or "all")
    now_mono = time.monotonic()
    cached = _cache.get(cache_key)
    if cached and (now_mono - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1][:limit]

    filters = (
        _CATEGORY_TO_OSM_FILTERS[category]
        if category
        else [
            'node["amenity"="police"]',
            'way["amenity"="police"]',
            'node["amenity"="hospital"]',
            'way["amenity"="hospital"]',
            'node["amenity"="pharmacy"]',
        ]
    )
    clauses = "".join(
        f'{f}(around:{radius_m},{latitude},{longitude});' for f in filters
    )
    query = f"[out:json][timeout:6];({clauses});out center 40;"

    try:
        async with httpx.AsyncClient(timeout=7.0) as client:
            res = await client.post(
                OVERPASS_URL,
                data={"data": query},
                headers={"User-Agent": "SafeHer/0.1 (safety-platform)"},
            )
        if res.status_code != 200:
            return []
        elements = res.json().get("elements") or []
    except Exception as exc:
        logger.warning(f"[OVERPASS FALLBACK] Unable to fetch OSM places: {exc}")
        return []

    now_utc = datetime.now(timezone.utc)
    seen_ext: set[str] = set()
    results: list[dict[str, Any]] = []
    for el in elements:
        tags: dict[str, str] = el.get("tags") or {}
        name = (tags.get("name") or "").strip()
        mapped_cat = _map_osm_category(tags)
        if not name or not mapped_cat:
            continue
        lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
        lon = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
        if lat is None or lon is None:
            continue

        ext_id = f"osm:{el.get('type', 'node')}/{el.get('id')}"
        if ext_id in seen_ext:
            continue
        seen_ext.add(ext_id)

        address_parts = [
            tags.get("addr:street"),
            tags.get("addr:suburb"),
            tags.get("addr:city"),
        ]
        address = ", ".join(p for p in address_parts if p) or None
        opening = tags.get("opening_hours")
        dist = haversine_distance(latitude, longitude, float(lat), float(lon))

        results.append(
            {
                "id": uuid.uuid5(uuid.NAMESPACE_URL, ext_id),
                "name": name,
                "category": mapped_cat,
                "description": "OpenStreetMap community record (verify hours/phone before relying on it).",
                "latitude": float(lat),
                "longitude": float(lon),
                "address": address,
                "city": tags.get("addr:city"),
                "state": tags.get("addr:state"),
                "pincode": tags.get("addr:postcode"),
                "phone_number": tags.get("phone") or tags.get("contact:phone"),
                "is_24_7": opening == "24/7",
                "operating_hours": opening,
                "is_verified": False,
                "verified_by": None,
                "source": "openstreetmap_overpass",
                "external_id": ext_id,
                "last_verified_at": None,
                "safety_score": None,
                "review_count": 0,
                "distance_km": round(dist, 2),
                "created_at": now_utc,
            }
        )

    results.sort(key=lambda r: r["distance_km"])
    _cache[cache_key] = (now_mono, results)
    return results[:limit]
