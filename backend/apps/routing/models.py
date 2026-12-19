"""Normalized Trip, Route, and Checkpoint models."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class Trip(models.Model):
    """A truck routing request initiated by a driver or dispatcher."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="trips",
    )
    origin_query = models.CharField(max_length=255)
    origin_label = models.CharField(max_length=500)
    origin_lat = models.FloatField()
    origin_lon = models.FloatField()

    destination_query = models.CharField(max_length=255)
    destination_label = models.CharField(max_length=500)
    destination_lat = models.FloatField()
    destination_lon = models.FloatField()

    departure_time_utc = models.DateTimeField(db_index=True)
    load_weight_lbs = models.FloatField()
    checkpoint_interval_miles = models.PositiveIntegerField(default=25)
    expected_speed_mph = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "trips"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "created_at"]),
            models.Index(fields=["departure_time_utc"]),
        ]

    def __str__(self) -> str:
        return f"Trip {self.origin_query} -> {self.destination_query} ({self.id})"


class Route(models.Model):
    """One of up to three candidate routes evaluated for a Trip."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name="routes")
    route_index = models.PositiveSmallIntegerField()
    rank = models.PositiveSmallIntegerField(default=1)
    is_recommended = models.BooleanField(default=False, db_index=True)
    name = models.CharField(max_length=255)
    summary = models.CharField(max_length=500, blank=True, default="")
    provider = models.CharField(max_length=64)

    distance_miles = models.FloatField()
    duration_seconds = models.PositiveIntegerField()
    traffic_duration_seconds = models.PositiveIntegerField()
    geometry = models.JSONField(default=list)

    low_miles = models.FloatField(default=0.0)
    moderate_miles = models.FloatField(default=0.0)
    high_miles = models.FloatField(default=0.0)
    severe_miles = models.FloatField(default=0.0)
    no_travel_miles = models.FloatField(default=0.0)
    average_risk_score = models.FloatField(default=0.0)
    max_risk_level = models.CharField(max_length=20, db_index=True)
    max_risk_color = models.CharField(max_length=16)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "routes"
        ordering = ["rank", "route_index"]
        unique_together = [("trip", "route_index")]


class Checkpoint(models.Model):
    """A weather-sampled milepost along a candidate Route."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name="checkpoints")
    sequence_index = models.PositiveIntegerField()
    distance_from_origin_miles = models.FloatField()
    segment_miles = models.FloatField()
    lat = models.FloatField()
    lon = models.FloatField()

    eta_utc = models.DateTimeField(db_index=True)
    eta_local_iso = models.CharField(max_length=64)
    timezone_name = models.CharField(max_length=64, default="UTC")

    risk_level = models.CharField(max_length=20, db_index=True)
    risk_score = models.FloatField()
    color_hex = models.CharField(max_length=16)
    wind_risk = models.CharField(max_length=20)
    rain_risk = models.CharField(max_length=20)
    snow_risk = models.CharField(max_length=20)
    load_rule_triggered = models.CharField(max_length=255, null=True, blank=True)
    reasons = models.JSONField(default=list)

    class Meta:
        db_table = "checkpoints"
        ordering = ["sequence_index"]
        unique_together = [("route", "sequence_index")]
