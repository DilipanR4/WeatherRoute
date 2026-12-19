"""Normalized Recommendation model storing safety-first routing decisions."""

from __future__ import annotations

import uuid

from django.db import models

from apps.routing.models import Route, Trip


class Recommendation(models.Model):
    """Stores the winning route recommendation and rationale for a Trip."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    trip = models.OneToOneField(Trip, on_delete=models.CASCADE, related_name="recommendation")
    recommended_route = models.ForeignKey(
        Route,
        on_delete=models.CASCADE,
        related_name="recommendations",
    )
    explanation = models.TextField()
    has_no_travel_warning = models.BooleanField(default=False, db_index=True)
    load_weight_lbs = models.FloatField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "recommendations"
