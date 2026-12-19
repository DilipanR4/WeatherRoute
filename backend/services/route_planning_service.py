"""Application-layer Route Planning Service orchestrating domain engines and repositories."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from asgiref.sync import async_to_sync

from domain.entities import (
    Coordinate,
    EvaluatedCheckpoint,
    EvaluatedRoute,
    GeocodedLocation,
    RiskLevel,
)
from domain.exceptions import DomainValidationError
from domain.interfaces import GeocodingService, RoutingService, TimezoneResolver, WeatherService
from domain.repositories import AuditLogRepositoryPort, TripRepositoryPort
from domain.rules.checkpoint_engine import CheckpointEngine
from domain.rules.eta_engine import ETAEngine
from domain.rules.recommendation_engine import RecommendationEngine
from domain.rules.risk_engine import RiskEngine
from services.location_search import canonicalize_location_query


@dataclass(frozen=True, slots=True)
class PlanRouteCommand:
    """Validated application input for generating weather-aware truck routes."""

    origin: str
    destination: str
    departure_time: datetime
    load_weight_lbs: float
    checkpoint_interval_miles: int = 25
    expected_speed_mph: float | None = None
    avoid_tolls: bool = False
    waypoints: tuple[str, ...] = ()
    origin_coords: Coordinate | None = None
    destination_coords: Coordinate | None = None
    user_id: UUID | None = None
    ip_address: str | None = None
    correlation_id: str = ""


class RoutePlanningApplicationService:
    """
    Use-case coordinator:
    1. Resolve origin/destination coordinates via GeocodingService
    2. Fetch 3 alternative routes via RoutingService
    3. Sample checkpoints via CheckpointEngine (10/25/50/custom mi)
    4. Compute checkpoint ETAs via ETAEngine
    5. Fetch forecast weather concurrently for all checkpoint ETAs via WeatherService
    6. Evaluate weather & truck load risk via RiskEngine
    7. Rank & recommend safest route via RecommendationEngine
    8. Persist Trip, Routes, Checkpoints, WeatherObservations, Recommendation, AuditLog
    """

    def __init__(
        self,
        *,
        geocoding_service: GeocodingService,
        routing_service: RoutingService,
        weather_service: WeatherService,
        timezone_resolver: TimezoneResolver,
        trip_repository: TripRepositoryPort,
        audit_repository: AuditLogRepositoryPort | None = None,
    ) -> None:
        self._geocoding = geocoding_service
        self._routing = routing_service
        self._weather = weather_service
        self._trip_repo = trip_repository
        self._audit_repo = audit_repository

        self._checkpoint_engine = CheckpointEngine()
        self._eta_engine = ETAEngine(timezone_resolver=timezone_resolver)
        self._risk_engine = RiskEngine()
        self._recommendation_engine = RecommendationEngine()

    def execute(self, cmd: PlanRouteCommand) -> dict[str, Any]:
        """Execute route planning: async external API fan-out followed by atomic sync ORM persistence."""
        if cmd.load_weight_lbs < 0 or cmd.load_weight_lbs > 160_000:
            raise DomainValidationError("Truck load weight must be between 0 and 160,000 lbs.")
        if cmd.checkpoint_interval_miles < 1 or cmd.checkpoint_interval_miles > 250:
            raise DomainValidationError("Checkpoint interval must be between 1 and 250 miles.")

        dep_utc = (
            cmd.departure_time.replace(tzinfo=UTC)
            if cmd.departure_time.tzinfo is None
            else cmd.departure_time.astimezone(UTC)
        )

        # Phase 1: Concurrent network & domain sampling
        origin_loc, dest_loc, all_route_samples, route_slice_bounds, weather_points = async_to_sync(
            self._gather_corridors_and_weather
        )(cmd, dep_utc)

        # Phase 2: Deterministic risk evaluation & route aggregation
        evaluated_routes = self._evaluate_routes_from_samples(
            all_route_samples=all_route_samples,
            route_slice_bounds=route_slice_bounds,
            weather_points=weather_points,
            load_weight_lbs=cmd.load_weight_lbs,
        )

        # Phase 3: Recommend safest route
        recommendation = self._recommendation_engine.recommend(
            routes=evaluated_routes,
            load_weight_lbs=cmd.load_weight_lbs,
        )

        # Phase 4: Atomic persistence on Django request thread
        saved_trip = self._trip_repo.save_planned_trip(
            user_id=cmd.user_id,
            origin_query=cmd.origin,
            origin_label=origin_loc.display_name,
            origin_lat=origin_loc.coordinate.lat,
            origin_lon=origin_loc.coordinate.lon,
            destination_query=cmd.destination,
            destination_label=dest_loc.display_name,
            destination_lat=dest_loc.coordinate.lat,
            destination_lon=dest_loc.coordinate.lon,
            departure_time_utc=dep_utc,
            load_weight_lbs=cmd.load_weight_lbs,
            checkpoint_interval_miles=cmd.checkpoint_interval_miles,
            expected_speed_mph=cmd.expected_speed_mph,
            recommendation_result=recommendation,
        )

        if self._audit_repo is not None:
            self._audit_repo.record(
                user_id=cmd.user_id,
                action="TRIP_PLANNED",
                resource_type="Trip",
                resource_id=str(saved_trip["id"]),
                ip_address=cmd.ip_address,
                correlation_id=cmd.correlation_id,
                metadata={
                    "origin": origin_loc.display_name,
                    "destination": dest_loc.display_name,
                    "load_weight_lbs": cmd.load_weight_lbs,
                    "interval_miles": cmd.checkpoint_interval_miles,
                    "recommended_route_id": saved_trip["recommendation"]["recommended_route_id"],
                },
            )

        return saved_trip

    def evaluate_departure_windows(
        self,
        cmd: PlanRouteCommand,
        offset_hours: list[int] | None = None,
    ) -> dict[str, Any]:
        """Sweep candidate departure times to find the safest/earliest departure window."""
        if cmd.load_weight_lbs < 0 or cmd.load_weight_lbs > 160_000:
            raise DomainValidationError("Truck load weight must be between 0 and 160,000 lbs.")
        if cmd.checkpoint_interval_miles < 1 or cmd.checkpoint_interval_miles > 250:
            raise DomainValidationError("Checkpoint interval must be between 1 and 250 miles.")

        dep_utc = (
            cmd.departure_time.replace(tzinfo=UTC)
            if cmd.departure_time.tzinfo is None
            else cmd.departure_time.astimezone(UTC)
        )
        offsets = offset_hours or [0, 2, 4, 6, 8, 12]

        origin_loc, dest_loc, raw_routes, window_results = async_to_sync(
            self._gather_departure_windows
        )(cmd, dep_utc, offsets)

        windows: list[dict[str, Any]] = []
        for offset_h, (all_route_samples, route_slice_bounds, weather_points) in zip(
            offsets, window_results, strict=True
        ):
            evaluated_routes = self._evaluate_routes_from_samples(
                all_route_samples=all_route_samples,
                route_slice_bounds=route_slice_bounds,
                weather_points=weather_points,
                load_weight_lbs=cmd.load_weight_lbs,
            )
            rec = self._recommendation_engine.recommend(
                routes=evaluated_routes,
                load_weight_lbs=cmd.load_weight_lbs,
            )
            best_route = next(
                r for r in evaluated_routes if r.route_id == rec.recommended_route_id
            )
            severe_no_travel = round(best_route.severe_miles + best_route.no_travel_miles, 2)
            is_safe = best_route.max_risk_level in (RiskLevel.LOW, RiskLevel.MODERATE)
            candidate_dt = dep_utc + timedelta(hours=offset_h)
            windows.append(
                {
                    "offset_hours": offset_h,
                    "departure_time_utc": candidate_dt.isoformat(),
                    "recommended_route_name": best_route.name,
                    "max_risk_level": best_route.max_risk_level.value,
                    "max_risk_color": best_route.max_risk_color,
                    "average_risk_score": best_route.average_risk_score,
                    "severe_or_no_travel_miles": severe_no_travel,
                    "high_miles": best_route.high_miles,
                    "is_safe_window": is_safe,
                }
            )

        best_window = min(
            windows,
            key=lambda w: (
                w["severe_or_no_travel_miles"],
                w["high_miles"],
                w["average_risk_score"],
                w["offset_hours"],
            ),
        )
        earliest_safe = next((w for w in windows if w["is_safe_window"]), None)
        return {
            "origin": origin_loc.display_name,
            "destination": dest_loc.display_name,
            "base_departure_time_utc": dep_utc.isoformat(),
            "earliest_safe_departure_utc": (
                earliest_safe["departure_time_utc"] if earliest_safe else None
            ),
            "best_window": best_window,
            "windows": windows,
        }

    def _evaluate_routes_from_samples(
        self,
        all_route_samples: list[Any],
        route_slice_bounds: list[tuple[int, int]],
        weather_points: list[Any],
        load_weight_lbs: float,
    ) -> list[EvaluatedRoute]:
        """Evaluate checkpoint risk and aggregate route summaries."""
        evaluated_routes: list[EvaluatedRoute] = []
        for idx, ((raw, eta_cps), (start_i, end_i)) in enumerate(
            zip(all_route_samples, route_slice_bounds, strict=True)
        ):
            route_weather = weather_points[start_i:end_i]
            evaluated_cps: list[EvaluatedCheckpoint] = []

            bucket_miles = {
                RiskLevel.LOW: 0.0,
                RiskLevel.MODERATE: 0.0,
                RiskLevel.HIGH: 0.0,
                RiskLevel.SEVERE: 0.0,
                RiskLevel.NO_TRAVEL: 0.0,
            }
            risk_scores: list[float] = []
            max_level = RiskLevel.LOW

            for cp, wx in zip(eta_cps, route_weather, strict=True):
                assessment = self._risk_engine.evaluate(
                    wind_speed_mph=wx.wind_speed_mph,
                    rain_in_hr=wx.rain_in_hr,
                    snow_in_hr=wx.snow_in_hr,
                    load_weight_lbs=load_weight_lbs,
                    temperature_f=wx.temperature_f,
                    visibility_miles=wx.visibility_miles,
                    wind_gust_mph=wx.wind_gust_mph,
                    humidity_pct=wx.humidity_pct,
                    condition_code=wx.condition_code,
                )
                evaluated_cps.append(
                    EvaluatedCheckpoint(checkpoint=cp, weather=wx, risk=assessment)
                )
                bucket_miles[assessment.risk_level] += cp.segment_miles
                risk_scores.append(assessment.risk_score)
                if assessment.risk_level.severity_rank > max_level.severity_rank:
                    max_level = assessment.risk_level

            avg_score = round(sum(risk_scores) / len(risk_scores), 2) if risk_scores else 0.0
            evaluated_routes.append(
                EvaluatedRoute(
                    route_id=str(uuid4()),
                    route_index=idx,
                    name=raw.name,
                    summary=raw.summary,
                    provider=raw.provider,
                    distance_miles=raw.distance_miles,
                    duration_seconds=raw.duration_seconds,
                    traffic_duration_seconds=raw.traffic_duration_seconds,
                    geometry=raw.geometry,
                    checkpoints=tuple(evaluated_cps),
                    low_miles=round(bucket_miles[RiskLevel.LOW], 2),
                    moderate_miles=round(bucket_miles[RiskLevel.MODERATE], 2),
                    high_miles=round(bucket_miles[RiskLevel.HIGH], 2),
                    severe_miles=round(bucket_miles[RiskLevel.SEVERE], 2),
                    no_travel_miles=round(bucket_miles[RiskLevel.NO_TRAVEL], 2),
                    average_risk_score=avg_score,
                    max_risk_level=max_level,
                    max_risk_color=max_level.color_hex,
                )
            )
        return evaluated_routes

    async def _gather_departure_windows(
        self, cmd: PlanRouteCommand, dep_utc: datetime, offsets: list[int]
    ) -> tuple[GeocodedLocation, GeocodedLocation, list[Any], list[Any]]:
        origin_loc, dest_loc, waypoint_coords = await self._resolve_endpoints_and_waypoints(cmd)
        route_kwargs: dict[str, Any] = {"alternatives": 3, "avoid_tolls": cmd.avoid_tolls}
        if waypoint_coords:
            route_kwargs["waypoints"] = waypoint_coords
        raw_routes = await self._routing.get_alternative_routes(
            origin=origin_loc.coordinate,
            destination=dest_loc.coordinate,
            **route_kwargs,
        )
        if not raw_routes:
            raise DomainValidationError("No viable truck routes found between origin and destination.")

        precomputed_cps = [
            (
                raw,
                self._checkpoint_engine.generate_checkpoints(
                    geometry=raw.geometry,
                    interval_miles=cmd.checkpoint_interval_miles,
                    total_distance_miles=raw.distance_miles,
                ),
            )
            for raw in raw_routes[:3]
        ]

        async def _eval_offset(offset_h: int) -> tuple[list[Any], list[tuple[int, int]], list[Any]]:
            candidate_dep = dep_utc + timedelta(hours=offset_h)
            all_route_samples = []
            weather_requests: list[tuple[Coordinate, datetime]] = []
            route_slice_bounds: list[tuple[int, int]] = []
            for raw, raw_cps in precomputed_cps:
                eta_cps = self._eta_engine.compute_checkpoint_etas(
                    checkpoints=raw_cps,
                    departure_time=candidate_dep,
                    route_distance_miles=raw.distance_miles,
                    duration_seconds=raw.duration_seconds,
                    traffic_duration_seconds=raw.traffic_duration_seconds,
                    expected_speed_mph=cmd.expected_speed_mph,
                )
                start_idx = len(weather_requests)
                for cp in eta_cps:
                    weather_requests.append((cp.coordinate, cp.eta_utc))
                end_idx = len(weather_requests)
                route_slice_bounds.append((start_idx, end_idx))
                all_route_samples.append((raw, eta_cps))

            weather_points = await self._weather.get_batch_forecasts(weather_requests)
            return all_route_samples, route_slice_bounds, weather_points

        results = await asyncio.gather(*[_eval_offset(h) for h in offsets])
        return origin_loc, dest_loc, raw_routes, list(results)

    async def _gather_corridors_and_weather(
        self, cmd: PlanRouteCommand, dep_utc: datetime
    ) -> tuple[GeocodedLocation, GeocodedLocation, list[Any], list[tuple[int, int]], list[Any]]:
        origin_loc, dest_loc, waypoint_coords = await self._resolve_endpoints_and_waypoints(cmd)
        route_kwargs: dict[str, Any] = {"alternatives": 3, "avoid_tolls": cmd.avoid_tolls}
        if waypoint_coords:
            route_kwargs["waypoints"] = waypoint_coords
        raw_routes = await self._routing.get_alternative_routes(
            origin=origin_loc.coordinate,
            destination=dest_loc.coordinate,
            **route_kwargs,
        )
        if not raw_routes:
            raise DomainValidationError("No viable truck routes found between origin and destination.")

        all_route_samples = []
        weather_requests: list[tuple[Coordinate, datetime]] = []
        route_slice_bounds: list[tuple[int, int]] = []

        for raw in raw_routes[:3]:
            raw_cps = self._checkpoint_engine.generate_checkpoints(
                geometry=raw.geometry,
                interval_miles=cmd.checkpoint_interval_miles,
                total_distance_miles=raw.distance_miles,
            )
            eta_cps = self._eta_engine.compute_checkpoint_etas(
                checkpoints=raw_cps,
                departure_time=dep_utc,
                route_distance_miles=raw.distance_miles,
                duration_seconds=raw.duration_seconds,
                traffic_duration_seconds=raw.traffic_duration_seconds,
                expected_speed_mph=cmd.expected_speed_mph,
            )
            start_idx = len(weather_requests)
            for cp in eta_cps:
                weather_requests.append((cp.coordinate, cp.eta_utc))
            end_idx = len(weather_requests)
            route_slice_bounds.append((start_idx, end_idx))
            all_route_samples.append((raw, eta_cps))

        weather_points = await self._weather.get_batch_forecasts(weather_requests)
        return origin_loc, dest_loc, all_route_samples, route_slice_bounds, weather_points

    async def _resolve_endpoints_and_waypoints(
        self, cmd: PlanRouteCommand
    ) -> tuple[GeocodedLocation, GeocodedLocation, tuple[Coordinate, ...]]:
        async def _resolve_one(query: str, coords: Coordinate | None) -> GeocodedLocation:
            if coords is not None:
                return GeocodedLocation(
                    query=query,
                    display_name=query or f"{coords.lat:.4f}, {coords.lon:.4f}",
                    coordinate=coords,
                )
            return await self._geocoding.geocode(canonicalize_location_query(query))

        wp_coros = [
            self._geocoding.geocode(canonicalize_location_query(wp))
            for wp in cmd.waypoints
            if wp.strip()
        ]
        origin_loc, dest_loc, *wp_locs = await asyncio.gather(
            _resolve_one(cmd.origin, cmd.origin_coords),
            _resolve_one(cmd.destination, cmd.destination_coords),
            *wp_coros,
        )
        return origin_loc, dest_loc, tuple(w.coordinate for w in wp_locs)
