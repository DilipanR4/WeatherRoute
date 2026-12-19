"""Service for finding safe truck pull-over stops, rest areas, and fuel plazas near hazard zones."""

from __future__ import annotations

import math
from typing import Any

import httpx
from django.core.cache import cache

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
METERS_PER_MILE = 1609.344


def _haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r_miles = 3958.8
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2) ** 2
    )
    return 2 * r_miles * math.asin(min(1.0, math.sqrt(a)))


def find_nearby_safe_stops(
    lat: float,
    lon: float,
    radius_meters: int = 15_000,
    limit: int = 5,
) -> dict[str, Any]:
    """Query Overpass API for nearby rest areas, truck services, and fuel plazas."""
    cache_key = f"safe_stops:{round(lat * 20) / 20:.2f}:{round(lon * 20) / 20:.2f}:{radius_meters}"
    cached = cache.get(cache_key)
    if cached is not None:
        return dict(cached)

    query = (
        f"[out:json][timeout:6];"
        f"("
        f'node["highway"~"rest_area|services"](around:{radius_meters},{lat},{lon});'
        f'way["highway"~"rest_area|services"](around:{radius_meters},{lat},{lon});'
        f'node["amenity"="fuel"](around:{radius_meters},{lat},{lon});'
        f'node["amenity"="parking"]["hgv"~"yes|designated"](around:{radius_meters},{lat},{lon});'
        f");"
        f"out center {limit * 3};"
    )

    stops: list[dict[str, Any]] = []
    source = "overpass"
    try:
        with httpx.Client(timeout=6.0) as client:
            resp = client.post(OVERPASS_URL, data={"data": query})
            resp.raise_for_status()
            elements = resp.json().get("elements", [])
            for el in elements:
                tags = el.get("tags", {})
                el_lat = el.get("lat") or el.get("center", {}).get("lat")
                el_lon = el.get("lon") or el.get("center", {}).get("lon")
                if el_lat is None or el_lon is None:
                    continue
                kind = (
                    "Rest Area / Service Plaza"
                    if tags.get("highway") in ("rest_area", "services")
                    else "Truck Parking"
                    if tags.get("amenity") == "parking"
                    else "Fuel & Highway Plaza"
                )
                name = tags.get("name") or tags.get("brand") or kind
                dist = _haversine_miles(lat, lon, float(el_lat), float(el_lon))
                stops.append(
                    {
                        "name": str(name),
                        "category": kind,
                        "lat": float(el_lat),
                        "lon": float(el_lon),
                        "distance_miles": round(dist, 2),
                    }
                )
    except Exception:  # noqa: BLE001
        source = "unavailable"

    # Deduplicate by name + proximity and sort nearest-first
    seen: set[str] = set()
    unique_stops: list[dict[str, Any]] = []
    for s in sorted(stops, key=lambda x: x["distance_miles"]):
        dedup_key = f"{s['name'].lower()}:{round(s['lat'], 2)}:{round(s['lon'], 2)}"
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        unique_stops.append(s)
        if len(unique_stops) >= limit:
            break

    result = {
        "lat": lat,
        "lon": lon,
        "source": source,
        "stops": unique_stops,
    }
    if source == "overpass":
        cache.set(cache_key, result, timeout=3600)
    return result
