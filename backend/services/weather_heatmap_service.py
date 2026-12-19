"""Application service for point weather and 48-hour corridor heatmap forecasts."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from domain.entities import Coordinate
from domain.exceptions import DomainValidationError
from domain.interfaces import WeatherService
from domain.rules.risk_engine import RiskEngine


class WeatherApplicationService:
    """Fetches point forecast or 48-hour heatmap grid with risk scoring."""

    def __init__(self, weather_service: WeatherService) -> None:
        self._weather = weather_service
        self._risk = RiskEngine()

    async def get_point_forecast(
        self,
        *,
        lat: float,
        lon: float,
        target_time_utc: datetime | None = None,
        load_weight_lbs: float = 40_000.0,
    ) -> dict[str, Any]:
        coord = Coordinate(lat=lat, lon=lon)
        ts = (target_time_utc or datetime.now(UTC)).astimezone(UTC)
        wx = await self._weather.get_forecast_at_time(coord, ts)
        risk = self._risk.evaluate(
            wind_speed_mph=wx.wind_speed_mph,
            rain_in_hr=wx.rain_in_hr,
            snow_in_hr=wx.snow_in_hr,
            load_weight_lbs=load_weight_lbs,
        )
        return {
            "coordinate": {"lat": wx.coordinate.lat, "lon": wx.coordinate.lon},
            "forecast_time_utc": wx.forecast_time_utc.isoformat(),
            "temperature_f": wx.temperature_f,
            "wind_speed_mph": wx.wind_speed_mph,
            "wind_gust_mph": wx.wind_gust_mph,
            "rain_in_hr": wx.rain_in_hr,
            "snow_in_hr": wx.snow_in_hr,
            "visibility_miles": wx.visibility_miles,
            "humidity_pct": wx.humidity_pct,
            "condition_code": wx.condition_code,
            "condition_label": wx.condition_label,
            "provider": wx.provider,
            "risk": {
                "risk_level": risk.risk_level.value,
                "risk_score": risk.risk_score,
                "color_hex": risk.color_hex,
                "load_rule_triggered": risk.load_rule_triggered,
                "reasons": list(risk.reasons),
            },
        }

    async def get_48h_heatmap(
        self,
        *,
        sw_lat: float,
        sw_lon: float,
        ne_lat: float,
        ne_lon: float,
        start_time_utc: datetime | None = None,
        hours: int = 48,
    ) -> dict[str, Any]:
        if hours < 1 or hours > 48:
            raise DomainValidationError("Heatmap forecast window must be between 1 and 48 hours.")

        sw = Coordinate(lat=sw_lat, lon=sw_lon)
        ne = Coordinate(lat=ne_lat, lon=ne_lon)
        start = (start_time_utc or datetime.now(UTC)).astimezone(UTC)
        cells = await self._weather.get_48h_heatmap(sw, ne, start, hours=hours)

        # Group cells by hourly offset (0..47) for efficient frontend forecast slider playback
        frames: dict[int, list[dict[str, Any]]] = {}
        for cell in cells:
            offset_h = max(0, min(hours - 1, int(round((cell.timestamp_utc - start).total_seconds() / 3600.0))))
            frames.setdefault(offset_h, []).append(
                {
                    "lat": cell.lat,
                    "lon": cell.lon,
                    "intensity": cell.intensity,
                    "wind_speed_mph": cell.wind_speed_mph,
                    "rain_in_hr": cell.rain_in_hr,
                    "snow_in_hr": cell.snow_in_hr,
                    "temperature_f": cell.temperature_f,
                    "risk_level": cell.risk_level.value,
                    "color_hex": cell.risk_level.color_hex,
                    "timestamp_utc": cell.timestamp_utc.isoformat(),
                }
            )

        return {
            "provider": self._weather.provider_name,
            "start_time_utc": start.isoformat(),
            "hours": hours,
            "frames": [
                {
                    "hour_offset": h,
                    "timestamp_utc": (start + timedelta(hours=h)).isoformat(),
                    "points": frames.get(h, []),
                }
                for h in range(hours)
            ],
        }
