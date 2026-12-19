from django.contrib import admin

from apps.recommendation.models import Recommendation


@admin.register(Recommendation)
class RecommendationAdmin(admin.ModelAdmin):
    list_display = ("trip", "recommended_route", "has_no_travel_warning", "load_weight_lbs", "created_at")
    list_filter = ("has_no_travel_warning",)
