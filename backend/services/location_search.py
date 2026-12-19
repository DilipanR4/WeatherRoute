"""Fuzzy, typo-tolerant location matcher for popular freight and logistics cities."""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any


@dataclass(frozen=True, slots=True)
class PopularLocation:
    """Canonical city entry with common aliases/spellings and coordinates."""

    label: str
    lat: float
    lon: float
    aliases: tuple[str, ...] = ()


POPULAR_LOCATIONS: tuple[PopularLocation, ...] = (
    PopularLocation("Mumbai, Maharashtra, India", 19.0760, 72.8777, ("mumbai", "bombay", "mumbay")),
    PopularLocation("Pune, Maharashtra, India", 18.5204, 73.8567, ("pune", "poona", "puna")),
    PopularLocation(
        "Tiruppur, Tamil Nadu, India",
        11.1085,
        77.3411,
        ("tiruppur", "tirupur", "thiruppur", "tirupor", "tiruppr"),
    ),
    PopularLocation("Chennai, Tamil Nadu, India", 13.0827, 80.2707, ("chennai", "madras", "chenai")),
    PopularLocation("Coimbatore, Tamil Nadu, India", 11.0168, 76.9558, ("coimbatore", "kovai", "coimbtore")),
    PopularLocation(
        "Bengaluru, Karnataka, India",
        12.9716,
        77.5946,
        ("bengaluru", "bangalore", "banglore", "bengalor"),
    ),
    PopularLocation("Hyderabad, Telangana, India", 17.3850, 78.4867, ("hyderabad", "hydrabad", "hyderbad")),
    PopularLocation("New Delhi, Delhi, India", 28.6139, 77.2090, ("new delhi", "delhi", "deli", "new deli")),
    PopularLocation("Jaipur, Rajasthan, India", 26.9124, 75.7873, ("jaipur", "jaypur")),
    PopularLocation("Ahmedabad, Gujarat, India", 23.0225, 72.5714, ("ahmedabad", "amdavad", "ahmdabad")),
    PopularLocation("Surat, Gujarat, India", 21.1702, 72.8311, ("surat",)),
    PopularLocation("Vadodara, Gujarat, India", 22.3072, 73.1812, ("vadodara", "baroda")),
    PopularLocation("Nagpur, Maharashtra, India", 21.1458, 79.0882, ("nagpur",)),
    PopularLocation("Nashik, Maharashtra, India", 19.9975, 73.7898, ("nashik", "nasik")),
    PopularLocation("Lonavala, Maharashtra, India", 18.7557, 73.4091, ("lonavala", "lonavla")),
    PopularLocation("Kolkata, West Bengal, India", 22.5726, 88.3639, ("kolkata", "calcutta", "kolkatta")),
    PopularLocation("Kochi, Kerala, India", 9.9312, 76.2673, ("kochi", "cochin")),
    PopularLocation("Madurai, Tamil Nadu, India", 9.9252, 78.1198, ("madurai",)),
    PopularLocation("Salem, Tamil Nadu, India", 11.6643, 78.1460, ("salem",)),
    PopularLocation("Erode, Tamil Nadu, India", 11.3410, 77.7172, ("erode",)),
    PopularLocation("Tiruchirappalli, Tamil Nadu, India", 10.7905, 78.7047, ("tiruchirappalli", "trichy")),
    PopularLocation("Hosur, Tamil Nadu, India", 12.7409, 77.8253, ("hosur",)),
    PopularLocation("Visakhapatnam, Andhra Pradesh, India", 17.6868, 83.2185, ("visakhapatnam", "vizag")),
    PopularLocation("Vijayawada, Andhra Pradesh, India", 16.5062, 80.6480, ("vijayawada",)),
    PopularLocation("Indore, Madhya Pradesh, India", 22.7196, 75.8577, ("indore",)),
    PopularLocation("Bhopal, Madhya Pradesh, India", 23.2599, 77.4126, ("bhopal",)),
    PopularLocation("Lucknow, Uttar Pradesh, India", 26.8467, 80.9462, ("lucknow",)),
    PopularLocation("Kanpur, Uttar Pradesh, India", 26.4499, 80.3319, ("kanpur",)),
    PopularLocation("Chandigarh, India", 30.7333, 76.7794, ("chandigarh",)),
    PopularLocation("Ludhiana, Punjab, India", 30.9010, 75.8573, ("ludhiana",)),
    PopularLocation("Amritsar, Punjab, India", 31.6340, 74.8723, ("amritsar",)),
    PopularLocation("Bhubaneswar, Odisha, India", 20.2961, 85.8245, ("bhubaneswar",)),
    PopularLocation("Guwahati, Assam, India", 26.1445, 91.7362, ("guwahati",)),
    PopularLocation("Patna, Bihar, India", 25.5941, 85.1376, ("patna",)),
    PopularLocation("Ranchi, Jharkhand, India", 23.3441, 85.3096, ("ranchi",)),
)


def _score_query(q_norm: str, loc: PopularLocation) -> float:
    best = 0.0
    candidates = (loc.label.lower(), loc.label.split(",")[0].lower(), *loc.aliases)
    for cand in candidates:
        if q_norm == cand:
            return 1.0
        if cand.startswith(q_norm) and len(q_norm) >= 2:
            best = max(best, 0.92)
        else:
            ratio = SequenceMatcher(None, q_norm, cand).ratio()
            best = max(best, ratio)
    return best


def fuzzy_suggest_locations(query: str, limit: int = 5, min_score: float = 0.62) -> list[dict[str, Any]]:
    """Return popular city matches ranked by exact/prefix/fuzzy similarity."""
    q_norm = query.strip().lower()
    if len(q_norm) < 2:
        return []

    scored: list[tuple[float, PopularLocation]] = []
    for loc in POPULAR_LOCATIONS:
        score = _score_query(q_norm, loc)
        if score >= min_score:
            scored.append((score, loc))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {
            "label": loc.label,
            "lat": loc.lat,
            "lon": loc.lon,
            "place_type": "city (popular)",
        }
        for _, loc in scored[:limit]
    ]


def canonicalize_location_query(query: str) -> str:
    """Resolve common misspellings/aliases to canonical city names for accurate geocoding."""
    q_norm = query.strip().lower()
    if len(q_norm) < 3:
        return query
    best_score = 0.0
    best_label = query
    for loc in POPULAR_LOCATIONS:
        score = _score_query(q_norm, loc)
        # Only rewrite single-token / short queries when confident (>= 0.80)
        if score >= 0.80 and score > best_score and "," not in q_norm:
            best_score = score
            best_label = loc.label
    return best_label
