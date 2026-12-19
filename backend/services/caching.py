"""Redis-backed caching decorators for WeatherService and GeocodingService."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from django.core.cache import cache

from domain.entities import (
    Coordinate,
    GeocodedLocation,
    HeatmapCell,
    RiskLevel,
    WeatherForecastPoint,
)
from domain.interfaces import GeocodingService, WeatherService


class CachedGeocodingService(GeocodingService):
    """Caches geocoding lookups to reduce external API latency and quota consumption."""

    def __init__(self, inner: GeocodingService, ttl_seconds: int = 86400) -> None:
        self._inner = inner
        self._ttl = ttl_seconds

    @property
    def provider_name(self) -> str:
        return self._inner.provider_name

    async def geocode(self, query: str) -> GeocodedLocation:
        digest = hashlib.sha256(f"{self.provider_name}:{query.strip().lower()}".encode()).hexdigest()[:24]
        key = f"geo:fwd:{digest}"
        cached = cache.get(key)
        if cached is not None:
            return GeocodedLocation(
                query=cached["query"],
                display_name=cached["display_name"],
                coordinate=Coordinate(lat=cached["lat"], lon=cached["lon"]),
                timezone_name=cached["timezone_name"],
            )

        result = await self._inner.geocode(query)
        cache.set(
            key,
            {
                "query": result.query,
                "display_name": result.display_name,
                "lat": result.coordinate.lat,
                "lon": result.coordinate.lon,
                "timezone_name": result.timezone_name,
            },
            timeout=self._ttl,
        )
        return result

    async def reverse_geocode(self, coordinate: Coordinate) -> str:
        key = f"geo:rev:{self.provider_name}:{round(coordinate.lat, 3)}:{round(coordinate.lon, 3)}"
        cached = cache.get(key)
        if cached is not None:
            return str(cached)
        label = await self._inner.reverse_geocode(coordinate)
        cache.set(key, label, timeout=self._ttl)
        return label


class CachedWeatherService(WeatherService):
    """Caches forecast points rounded to ~0.05 deg & nearest hour for 15 minutes."""

    def __init__(self, inner: WeatherService, ttl_seconds: int = 900) -> None:
        self._inner = inner
        self._ttl = ttl_seconds

    @property
    def provider_name(self) -> str:
        return self._inner.provider_name

    @staticmethod
    def _serialize_point(pt: WeatherForecastPoint) -> dict[str, Any]:
        return {
            "lat": pt.coordinate.lat,
            "lon": pt.coordinate.lon,
            "forecast_time_utc": pt.forecast_time_utc.astimezone(UTC).isoformat(),
            "temperature_f": pt.temperature_f,
            "wind_speed_mph": pt.wind_speed_mph,
            "wind_gust_mph": pt.wind_gust_mph,
            "rain_in_hr": pt.rain_in_hr,
            "snow_in_hr": pt.snow_in_hr,
            "visibility_miles": pt.visibility_miles,
            "humidity_pct": pt.humidity_pct,
            "condition_code": pt.condition_code,
            "condition_label": pt.condition_label,
            "provider": pt.provider,
        }

    @staticmethod
    def _deserialize_point(data: dict[str, Any]) -> WeatherForecastPoint:
        return WeatherForecastPoint(
            coordinate=Coordinate(lat=data["lat"], lon=data["lon"]),
            forecast_time_utc=datetime.fromisoformat(data["forecast_time_utc"]),
            temperature_f=data["temperature_f"],
            wind_speed_mph=data["wind_speed_mph"],
            wind_gust_mph=data["wind_gust_mph"],
            rain_in_hr=data["rain_in_hr"],
            snow_in_hr=data["snow_in_hr"],
            visibility_miles=data["visibility_miles"],
            humidity_pct=data["humidity_pct"],
            condition_code=data["condition_code"],
            condition_label=data["condition_label"],
            provider=data["provider"],
        )

    def _point_cache_key(self, coord: Coordinate, target_time_utc: datetime) -> str:
        lat_bucket = round(coord.lat * 20) / 20.0  # ~3.5 miles grid
        lon_bucket = round(coord.lon * 20) / 20.0
        hour_bucket = target_time_utc.astimezone(UTC).strftime("%Y%m%d%H")
        return f"wx:pt:{self.provider_name}:{lat_bucket:.2f}:{lon_bucket:.2f}:{hour_bucket}"

    async def get_forecast_at_time(
        self,
        coordinate: Coordinate,
        target_time_utc: datetime,
    ) -> WeatherForecastPoint:
        key = self._point_cache_key(coordinate, target_time_utc)
        cached = cache.get(key)
        if cached is not None:
            return self._deserialize_point(cached)

        pt = await self._inner.get_forecast_at_time(coordinate, target_time_utc)
        cache.set(key, self._serialize_point(pt), timeout=self._ttl)
        return pt

    async def get_batch_forecasts(
        self,
        requests: Sequence[tuple[Coordinate, datetime]],
    ) -> list[WeatherForecastPoint]:
        results: list[WeatherForecastPoint | None] = [None] * len(requests)
        unique_missing_keys: dict[str, tuple[tuple[Coordinate, datetime], list[int]]] = {}

        for idx, (coord, ts) in enumerate(requests):
            key = self._point_cache_key(coord, ts)
            cached = cache.get(key)
            if cached is not None:
                results[idx] = self._deserialize_point(cached)
            elif key in unique_missing_keys:
                unique_missing_keys[key][1].append(idx)
            else:
                unique_missing_keys[key] = ((coord, ts), [idx])

        if unique_missing_keys:
            dedup_requests = [pair[0] for pair in unique_missing_keys.values()]
            fetched = await self._inner.get_batch_forecasts(dedup_requests)
            for (key, (_req, indices)), pt in zip(
                unique_missing_keys.items(), fetched, strict=True
            ):
                cache.set(key, self._serialize_point(pt), timeout=self._ttl)
                for idx in indices:
                    results[idx] = pt

        return [r for r in results if r is not None]

    async def get_48h_heatmap(
        self,
        southwest: Coordinate,
        northeast: Coordinate,
        start_time_utc: datetime,
        hours: int = 48,
    ) -> list[HeatmapCell]:
        bbox_key = json.dumps(
            [
                round(southwest.lat, 2),
                round(southwest.lon, 2),
                round(northeast.lat, 2),
                round(northeast.lon, 2),
                start_time_utc.astimezone(UTC).strftime("%Y%m%d%H"),
                hours,
            ]
        )
        digest = hashlib.sha256(bbox_key.encode()).hexdigest()[:24]
        key = f"wx:heatmap:{self.provider_name}:{digest}"
        cached = cache.get(key)
        if cached is not None:
            return [
                HeatmapCell(
                    lat=c["lat"],
                    lon=c["lon"],
                    intensity=c["intensity"],
                    wind_speed_mph=c["wind_speed_mph"],
                    rain_in_hr=c["rain_in_hr"],
                    snow_in_hr=c["snow_in_hr"],
                    temperature_f=c["temperature_f"],
                    risk_level=RiskLevel(c["risk_level"]),
                    timestamp_utc=datetime.fromisoformat(c["timestamp_utc"]),
                )
                for c in cached
            ]

        cells = await self._inner.get_48h_heatmap(southwest, northeast, start_time_utc, hours)
        cache.set(
            key,
            [
                {
                    "lat": c.lat,
                    "lon": c.lon,
                    "intensity": c.intensity,
                    "wind_speed_mph": c.wind_speed_mph,
                    "rain_in_hr": c.rain_in_hr,
                    "snow_in_hr": c.snow_in_hr,
                    "temperature_f": c.temperature_f,
                    "risk_level": c.risk_level.value,
                    "timestamp_utc": c.timestamp_utc.isoformat(),
                }
                for c in cells
            ],
            timeout=self._ttl,
        )
        return cells
