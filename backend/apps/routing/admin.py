from django.contrib import admin

from apps.routing.models import Checkpoint, Route, Trip


@admin.register(Trip)
class TripAdmin(admin.ModelAdmin):
    list_display = ("origin_query", "destination_query", "departure_time_utc", "load_weight_lbs", "checkpoint_interval_miles", "created_at")
    search_fields = ("origin_query", "destination_query")


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ("name", "trip", "rank", "is_recommended", "distance_miles", "max_risk_level", "average_risk_score")
    list_filter = ("is_recommended", "max_risk_level")


@admin.register(Checkpoint)
class CheckpointAdmin(admin.ModelAdmin):
    list_display = ("route", "sequence_index", "distance_from_origin_miles", "eta_utc", "risk_level", "risk_score")
    list_filter = ("risk_level",)
