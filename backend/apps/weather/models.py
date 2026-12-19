"""Normalized WeatherObservation model linked to each Checkpoint."""

from __future__ import annotations

import uuid

from django.db import models

from apps.routing.models import Checkpoint


class WeatherObservation(models.Model):
    """Forecast weather observation recorded for a Checkpoint's ETA."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    checkpoint = models.OneToOneField(
        Checkpoint,
        on_delete=models.CASCADE,
        related_name="weather_observation",
    )
    forecast_time_utc = models.DateTimeField(db_index=True)
    temperature_f = models.FloatField()
    wind_speed_mph = models.FloatField()
    wind_gust_mph = models.FloatField()
    rain_in_hr = models.FloatField()
    snow_in_hr = models.FloatField()
    visibility_miles = models.FloatField()
    humidity_pct = models.FloatField()
    condition_code = models.CharField(max_length=32)
    condition_label = models.CharField(max_length=128)
    provider = models.CharField(max_length=64)
    fetched_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "weather_observations"
