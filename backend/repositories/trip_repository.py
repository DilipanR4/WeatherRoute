"""Django ORM implementation of TripRepositoryPort."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Q

from apps.recommendation.models import Recommendation
from apps.routing.models import Checkpoint, Route, Trip
from apps.weather.models import WeatherObservation
from domain.entities import RecommendationResult
from domain.repositories import TripRepositoryPort


class DjangoTripRepository(TripRepositoryPort):
    """Persists and queries normalized Trip, Route, Checkpoint, Weather, and Recommendation graphs."""

    @transaction.atomic
    def save_planned_trip(
        self,
        *,
        user_id: UUID | None,
        origin_query: str,
        origin_label: str,
        origin_lat: float,
        origin_lon: float,
        destination_query: str,
        destination_label: str,
        destination_lat: float,
        destination_lon: float,
        departure_time_utc: Any,
        load_weight_lbs: float,
        checkpoint_interval_miles: int,
        expected_speed_mph: float | None,
        recommendation_result: RecommendationResult,
    ) -> dict[str, Any]:
        trip = Trip.objects.create(
            user_id=user_id,
            origin_query=origin_query,
            origin_label=origin_label,
            origin_lat=origin_lat,
            origin_lon=origin_lon,
            destination_query=destination_query,
            destination_label=destination_label,
            destination_lat=destination_lat,
            destination_lon=destination_lon,
            departure_time_utc=departure_time_utc,
            load_weight_lbs=load_weight_lbs,
            checkpoint_interval_miles=checkpoint_interval_miles,
            expected_speed_mph=expected_speed_mph,
        )

        recommended_db_route: Route | None = None
        checkpoints_to_create: list[Checkpoint] = []
        observations_to_create: list[WeatherObservation] = []

        for entry in recommendation_result.ranked_routes:
            er = entry.route
            db_route = Route.objects.create(
                trip=trip,
                route_index=er.route_index,
                rank=entry.rank,
                is_recommended=entry.is_recommended,
                name=er.name,
                summary=er.summary,
                provider=er.provider,
                distance_miles=er.distance_miles,
                duration_seconds=er.duration_seconds,
                traffic_duration_seconds=er.traffic_duration_seconds,
                geometry=[[pt.lat, pt.lon] for pt in er.geometry],
                low_miles=er.low_miles,
                moderate_miles=er.moderate_miles,
                high_miles=er.high_miles,
                severe_miles=er.severe_miles,
                no_travel_miles=er.no_travel_miles,
                average_risk_score=er.average_risk_score,
                max_risk_level=er.max_risk_level.value,
                max_risk_color=er.max_risk_color,
            )
            if entry.is_recommended:
                recommended_db_route = db_route

            for ec in er.checkpoints:
                cp = Checkpoint(
                    route=db_route,
                    sequence_index=ec.checkpoint.sequence_index,
                    distance_from_origin_miles=ec.checkpoint.distance_from_origin_miles,
                    segment_miles=ec.checkpoint.segment_miles,
                    lat=ec.checkpoint.coordinate.lat,
                    lon=ec.checkpoint.coordinate.lon,
                    eta_utc=ec.checkpoint.eta_utc,
                    eta_local_iso=ec.checkpoint.eta_local_iso,
                    timezone_name=ec.checkpoint.timezone_name,
                    risk_level=ec.risk.risk_level.value,
                    risk_score=ec.risk.risk_score,
                    color_hex=ec.risk.color_hex,
                    wind_risk=ec.risk.wind_risk.value,
                    rain_risk=ec.risk.rain_risk.value,
                    snow_risk=ec.risk.snow_risk.value,
                    load_rule_triggered=ec.risk.load_rule_triggered,
                    reasons=list(ec.risk.reasons),
                )
                checkpoints_to_create.append(cp)

        created_checkpoints = Checkpoint.objects.bulk_create(checkpoints_to_create)

        cp_cursor = 0
        for entry in recommendation_result.ranked_routes:
            for ec in entry.route.checkpoints:
                db_cp = created_checkpoints[cp_cursor]
                cp_cursor += 1
                observations_to_create.append(
                    WeatherObservation(
                        checkpoint=db_cp,
                        forecast_time_utc=ec.weather.forecast_time_utc,
                        temperature_f=ec.weather.temperature_f,
                        wind_speed_mph=ec.weather.wind_speed_mph,
                        wind_gust_mph=ec.weather.wind_gust_mph,
                        rain_in_hr=ec.weather.rain_in_hr,
                        snow_in_hr=ec.weather.snow_in_hr,
                        visibility_miles=ec.weather.visibility_miles,
                        humidity_pct=ec.weather.humidity_pct,
                        condition_code=ec.weather.condition_code,
                        condition_label=ec.weather.condition_label,
                        provider=ec.weather.provider,
                    )
                )

        WeatherObservation.objects.bulk_create(observations_to_create)

        if recommended_db_route is not None:
            Recommendation.objects.create(
                trip=trip,
                recommended_route=recommended_db_route,
                explanation=recommendation_result.explanation,
                has_no_travel_warning=recommendation_result.has_no_travel_warning,
                load_weight_lbs=recommendation_result.load_weight_lbs,
            )

        return self.get_trip_by_id(trip.id)  # type: ignore[return-value]

    def get_trip_by_id(self, trip_id: UUID) -> dict[str, Any] | None:
        trip = (
            Trip.objects.select_related("recommendation", "recommendation__recommended_route")
            .prefetch_related("routes__checkpoints__weather_observation")
            .filter(id=trip_id)
            .first()
        )
        if trip is None:
            return None
        return self._serialize_trip(trip)

    def get_route_by_id(self, route_id: UUID) -> dict[str, Any] | None:
        route = (
            Route.objects.select_related("trip")
            .prefetch_related("checkpoints__weather_observation")
            .filter(id=route_id)
            .first()
        )
        if route is None:
            return None
        data = self._serialize_route(route)
        data["trip"] = {
            "id": str(route.trip.id),
            "origin_label": route.trip.origin_label,
            "destination_label": route.trip.destination_label,
            "departure_time_utc": route.trip.departure_time_utc.isoformat(),
            "load_weight_lbs": route.trip.load_weight_lbs,
            "checkpoint_interval_miles": route.trip.checkpoint_interval_miles,
        }
        return data

    def list_trips(
        self,
        *,
        user_id: UUID | None = None,
        risk_level: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        qs = Trip.objects.select_related("recommendation", "recommendation__recommended_route").all()
        if user_id is not None:
            qs = qs.filter(user_id=user_id)
        if risk_level:
            qs = qs.filter(routes__is_recommended=True, routes__max_risk_level__iexact=risk_level)
        if search:
            qs = qs.filter(
                Q(origin_query__icontains=search)
                | Q(origin_label__icontains=search)
                | Q(destination_query__icontains=search)
                | Q(destination_label__icontains=search)
            )
        total = qs.count()
        offset = max(0, (page - 1) * page_size)
        items = list(qs[offset : offset + page_size])
        summaries = [
            {
                "id": str(t.id),
                "origin_query": t.origin_query,
                "origin_label": t.origin_label,
                "destination_query": t.destination_query,
                "destination_label": t.destination_label,
                "departure_time_utc": t.departure_time_utc.isoformat(),
                "load_weight_lbs": t.load_weight_lbs,
                "checkpoint_interval_miles": t.checkpoint_interval_miles,
                "created_at": t.created_at.isoformat(),
                "recommended_route_id": (
                    str(t.recommendation.recommended_route_id)
                    if hasattr(t, "recommendation") and t.recommendation
                    else None
                ),
                "recommended_route_name": (
                    t.recommendation.recommended_route.name
                    if hasattr(t, "recommendation") and t.recommendation
                    else None
                ),
                "max_risk_level": (
                    t.recommendation.recommended_route.max_risk_level
                    if hasattr(t, "recommendation") and t.recommendation
                    else None
                ),
                "has_no_travel_warning": (
                    t.recommendation.has_no_travel_warning
                    if hasattr(t, "recommendation") and t.recommendation
                    else False
                ),
            }
            for t in items
        ]
        return summaries, total

    def get_recommendation_for_trip(self, trip_id: UUID) -> dict[str, Any] | None:
        rec = (
            Recommendation.objects.select_related("trip", "recommended_route")
            .prefetch_related("trip__routes")
            .filter(trip_id=trip_id)
            .first()
        )
        if rec is None:
            return None
        return {
            "id": str(rec.id),
            "trip_id": str(rec.trip_id),
            "recommended_route_id": str(rec.recommended_route_id),
            "recommended_route_name": rec.recommended_route.name,
            "explanation": rec.explanation,
            "has_no_travel_warning": rec.has_no_travel_warning,
            "load_weight_lbs": rec.load_weight_lbs,
            "created_at": rec.created_at.isoformat(),
            "ranked_routes": [
                {
                    "id": str(r.id),
                    "rank": r.rank,
                    "name": r.name,
                    "is_recommended": r.is_recommended,
                    "distance_miles": r.distance_miles,
                    "duration_seconds": r.duration_seconds,
                    "traffic_duration_seconds": r.traffic_duration_seconds,
                    "severe_miles": r.severe_miles,
                    "high_miles": r.high_miles,
                    "no_travel_miles": r.no_travel_miles,
                    "average_risk_score": r.average_risk_score,
                    "max_risk_level": r.max_risk_level,
                    "max_risk_color": r.max_risk_color,
                }
                for r in rec.trip.routes.all().order_by("rank")
            ],
        }

    def _serialize_trip(self, trip: Trip) -> dict[str, Any]:
        routes = [self._serialize_route(r) for r in trip.routes.all().order_by("rank")]
        rec = getattr(trip, "recommendation", None)
        return {
            "id": str(trip.id),
            "user_id": str(trip.user_id) if trip.user_id else None,
            "origin": {
                "query": trip.origin_query,
                "label": trip.origin_label,
                "lat": trip.origin_lat,
                "lon": trip.origin_lon,
            },
            "destination": {
                "query": trip.destination_query,
                "label": trip.destination_label,
                "lat": trip.destination_lat,
                "lon": trip.destination_lon,
            },
            "departure_time_utc": trip.departure_time_utc.isoformat(),
            "load_weight_lbs": trip.load_weight_lbs,
            "checkpoint_interval_miles": trip.checkpoint_interval_miles,
            "expected_speed_mph": trip.expected_speed_mph,
            "created_at": trip.created_at.isoformat(),
            "routes": routes,
            "recommendation": {
                "id": str(rec.id),
                "recommended_route_id": str(rec.recommended_route_id),
                "explanation": rec.explanation,
                "has_no_travel_warning": rec.has_no_travel_warning,
                "load_weight_lbs": rec.load_weight_lbs,
            }
            if rec
            else None,
        }

    def _serialize_route(self, route: Route) -> dict[str, Any]:
        checkpoints = []
        for cp in route.checkpoints.all().order_by("sequence_index"):
            wx = getattr(cp, "weather_observation", None)
            checkpoints.append(
                {
                    "id": str(cp.id),
                    "sequence_index": cp.sequence_index,
                    "distance_from_origin_miles": cp.distance_from_origin_miles,
                    "segment_miles": cp.segment_miles,
                    "lat": cp.lat,
                    "lon": cp.lon,
                    "eta_utc": cp.eta_utc.isoformat(),
                    "eta_local_iso": cp.eta_local_iso,
                    "timezone_name": cp.timezone_name,
                    "risk": {
                        "risk_level": cp.risk_level,
                        "risk_score": cp.risk_score,
                        "color_hex": cp.color_hex,
                        "wind_risk": cp.wind_risk,
                        "rain_risk": cp.rain_risk,
                        "snow_risk": cp.snow_risk,
                        "load_rule_triggered": cp.load_rule_triggered,
                        "reasons": cp.reasons,
                    },
                    "weather": {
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
                    }
                    if wx
                    else None,
                }
            )

        return {
            "id": str(route.id),
            "route_index": route.route_index,
            "rank": route.rank,
            "is_recommended": route.is_recommended,
            "name": route.name,
            "summary": route.summary,
            "provider": route.provider,
            "distance_miles": route.distance_miles,
            "duration_seconds": route.duration_seconds,
            "traffic_duration_seconds": route.traffic_duration_seconds,
            "geometry": route.geometry,
            "risk_summary": {
                "low_miles": route.low_miles,
                "moderate_miles": route.moderate_miles,
                "high_miles": route.high_miles,
                "severe_miles": route.severe_miles,
                "no_travel_miles": route.no_travel_miles,
                "average_risk_score": route.average_risk_score,
                "max_risk_level": route.max_risk_level,
                "max_risk_color": route.max_risk_color,
            },
            "checkpoints": checkpoints,
        }
