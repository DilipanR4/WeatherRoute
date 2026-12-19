"""Celery background tasks for periodic forecast refreshes on upcoming trips."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from celery import shared_task

from apps.routing.models import Checkpoint, Trip
from domain.entities import Coordinate
from domain.rules.risk_engine import RiskEngine
from services.container import resolve_weather_provider

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def refresh_upcoming_trips_weather(self) -> dict[str, int]:  # type: ignore[no-untyped-def]
    """Refresh weather forecasts and risk scores for trips departing within the next 48 hours."""
    now = datetime.now(UTC)
    horizon = now + timedelta(hours=48)
    upcoming_trips = Trip.objects.filter(departure_time_utc__gte=now, departure_time_utc__lte=horizon)

    weather_service = resolve_weather_provider()
    risk_engine = RiskEngine()
    updated_checkpoints = 0

    for trip in upcoming_trips:
        checkpoints = list(
            Checkpoint.objects.select_related("weather_observation", "route")
            .filter(route__trip=trip)
            .order_by("route_id", "sequence_index")
        )
        if not checkpoints:
            continue

        requests = [(Coordinate(lat=cp.lat, lon=cp.lon), cp.eta_utc) for cp in checkpoints]
        try:
            forecasts = asyncio.run(weather_service.get_batch_forecasts(requests))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed background weather refresh for trip %s: %s", trip.id, exc)
            continue

        for cp, wx in zip(checkpoints, forecasts, strict=True):
            assessment = risk_engine.evaluate(
                wind_speed_mph=wx.wind_speed_mph,
                rain_in_hr=wx.rain_in_hr,
                snow_in_hr=wx.snow_in_hr,
                load_weight_lbs=trip.load_weight_lbs,
            )
            cp.risk_level = assessment.risk_level.value
            cp.risk_score = assessment.risk_score
            cp.color_hex = assessment.color_hex
            cp.wind_risk = assessment.wind_risk.value
            cp.rain_risk = assessment.rain_risk.value
            cp.snow_risk = assessment.snow_risk.value
            cp.load_rule_triggered = assessment.load_rule_triggered
            cp.reasons = list(assessment.reasons)
            cp.save(
                update_fields=[
                    "risk_level",
                    "risk_score",
                    "color_hex",
                    "wind_risk",
                    "rain_risk",
                    "snow_risk",
                    "load_rule_triggered",
                    "reasons",
                ]
            )
            if hasattr(cp, "weather_observation"):
                obs = cp.weather_observation
                obs.temperature_f = wx.temperature_f
                obs.wind_speed_mph = wx.wind_speed_mph
                obs.wind_gust_mph = wx.wind_gust_mph
                obs.rain_in_hr = wx.rain_in_hr
                obs.snow_in_hr = wx.snow_in_hr
                obs.visibility_miles = wx.visibility_miles
                obs.humidity_pct = wx.humidity_pct
                obs.condition_label = wx.condition_label
                obs.save()
            updated_checkpoints += 1

    return {"trips_scanned": upcoming_trips.count(), "checkpoints_updated": updated_checkpoints}
