"""Timezone resolution adapter implementing domain TimezoneResolver port."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from domain.entities import Coordinate
from domain.interfaces import TimezoneResolver


def _pure_python_timezone(lat: float, lon: float) -> str:
    """Deterministic pure-Python IANA timezone fallback when native h3/timezonefinder DLLs are unavailable."""
    # India (IST)
    if 6.0 <= lat <= 37.5 and 68.0 <= lon <= 97.5:
        return "Asia/Kolkata"

    # North America
    if 18.0 <= lat <= 72.0 and -170.0 <= lon <= -52.0:
        if lon <= -150.0 and lat >= 50.0:
            return "America/Anchorage"
        if lon <= -154.0 and lat < 25.0:
            return "Pacific/Honolulu"
        if lon <= -115.0:
            return "America/Los_Angeles"
        if lon <= -102.0:
            return "America/Denver"
        if lon <= -85.5:
            return "America/Chicago"
        return "America/New_York"

    # Europe
    if 35.0 <= lat <= 71.0 and -10.0 <= lon <= 32.0:
        if lon <= 2.0:
            return "Europe/London"
        if lon <= 16.0:
            return "Europe/Berlin"
        return "Europe/Athens"

    # Middle East / UAE
    if 12.0 <= lat <= 32.0 and 34.0 <= lon <= 60.0:
        return "Asia/Dubai"

    # SE Asia / East Asia
    if -10.0 <= lat <= 22.0 and 97.5 < lon <= 120.0:
        return "Asia/Singapore"
    if 22.0 < lat <= 46.0 and 120.0 < lon <= 146.0:
        return "Asia/Tokyo"

    # Australia
    if -44.0 <= lat <= -10.0 and 112.0 <= lon <= 154.0:
        return "Australia/Sydney"

    offset_hours = max(-12, min(12, round(lon / 15.0)))
    if offset_hours == 0:
        return "UTC"
    sign = "-" if offset_hours > 0 else "+"
    return f"Etc/GMT{sign}{abs(offset_hours)}"


_pure_python_us_timezone = _pure_python_timezone


@lru_cache(maxsize=1)
def _get_native_finder() -> Any:
    try:
        from timezonefinder import TimezoneFinder  # noqa: PLC0415

        return TimezoneFinder(in_memory=True)
    except (ImportError, OSError):
        return None


@lru_cache(maxsize=4096)
def _resolve_rounded(lat_r: float, lon_r: float) -> str:
    finder = _get_native_finder()
    if finder is not None:
        tz = finder.timezone_at(lat=lat_r, lng=lon_r)
        if tz:
            return str(tz)
    return _pure_python_timezone(lat_r, lon_r)


class TimezoneFinderResolver(TimezoneResolver):
    """Resolves WGS84 coordinates to IANA timezone strings using timezonefinder with pure-Python fallback."""

    def resolve_timezone(self, coordinate: Coordinate) -> str:
        return _resolve_rounded(round(coordinate.lat, 2), round(coordinate.lon, 2))
