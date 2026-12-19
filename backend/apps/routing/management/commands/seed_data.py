"""Management command to seed production-realistic users and sample logistics trips."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from django.core.management.base import BaseCommand

from apps.users.models import AuditLog, User
from domain.entities import (
    CheckpointSample,
    Coordinate,
    EvaluatedCheckpoint,
    EvaluatedRoute,
    RiskLevel,
    WeatherForecastPoint,
)
from domain.rules.recommendation_engine import RecommendationEngine
from domain.rules.risk_engine import RiskEngine
from repositories.trip_repository import DjangoTripRepository


class Command(BaseCommand):
    help = "Seeds initial RBAC users (Admin, Dispatcher, Driver) and sample evaluated truck trips."

    def handle(self, *args, **options) -> None:  # type: ignore[no-untyped-def]
        admin_user, _ = User.objects.get_or_create(
            username="admin",
            defaults={
                "email": "admin@weathertruckrouting.io",
                "role": User.Role.ADMIN,
                "is_staff": True,
                "is_superuser": True,
                "fleet_unit_number": "HQ-001",
            },
        )
        admin_user.set_password("AdminPass!2026#")
        admin_user.save()

        dispatcher, _ = User.objects.get_or_create(
            username="dispatcher",
            defaults={
                "email": "dispatch@weathertruckrouting.io",
                "role": User.Role.DISPATCHER,
                "fleet_unit_number": "OPS-104",
            },
        )
        dispatcher.set_password("DispatchPass!2026#")
        dispatcher.save()

        driver, _ = User.objects.get_or_create(
            username="driver1",
            defaults={
                "email": "driver1@weathertruckrouting.io",
                "role": User.Role.DRIVER,
                "fleet_unit_number": "TRK-4820",
            },
        )
        driver.set_password("DriverPass!2026#")
        driver.save()

        repo = DjangoTripRepository()
        existing, total = repo.list_trips(page=1, page_size=1)
        if total > 0:
            self.stdout.write(self.style.SUCCESS("Seed data already present; skipping trip seed."))
            return

        risk_engine = RiskEngine()
        rec_engine = RecommendationEngine()
        dep_time = datetime.now(UTC) + timedelta(hours=2)
        load_lbs = 42000.0

        # Sample Corridor: Denver, CO -> Cheyenne, WY (3 realistic routes with distinct weather profiles)
        corridor_defs = [
            (
                "Route A: I-25 North Front Range",
                "102.4 mi via I-25 N",
                102.4,
                5700,
                6100,
                [
                    Coordinate(39.7392, -104.9903),
                    Coordinate(40.0150, -104.9800),
                    Coordinate(40.5853, -105.0844),
                    Coordinate(41.1400, -104.8202),
                ],
                [(18.0, 0.0, 0.0, 44.0, "Clear"), (22.0, 0.05, 0.0, 41.0, "Breezy"), (28.0, 0.12, 0.0, 38.0, "Light Rain"), (24.0, 0.0, 0.0, 36.0, "Cloudy")],
            ),
            (
                "Route B: US-85 Eastern Plains",
                "112.0 mi via US-85 N",
                112.0,
                6500,
                6700,
                [
                    Coordinate(39.7392, -104.9903),
                    Coordinate(40.1800, -104.6500),
                    Coordinate(40.6500, -104.5800),
                    Coordinate(41.1400, -104.8202),
                ],
                [(20.0, 0.0, 0.0, 43.0, "Clear"), (39.0, 0.15, 0.0, 39.0, "High Crosswinds"), (42.0, 0.28, 0.0, 37.0, "Wind & Rain"), (29.0, 0.05, 0.0, 35.0, "Windy")],
            ),
            (
                "Route C: I-76 / WY-210 Mountain Bypass",
                "124.8 mi via I-76 & WY-210",
                124.8,
                7400,
                7800,
                [
                    Coordinate(39.7392, -104.9903),
                    Coordinate(40.2500, -104.3000),
                    Coordinate(40.8200, -104.4000),
                    Coordinate(41.1400, -104.8202),
                ],
                [(19.0, 0.0, 0.0, 42.0, "Clear"), (36.0, 0.20, 0.8, 30.0, "Wintry Mix"), (48.0, 0.10, 2.2, 26.0, "Winter Squall"), (31.0, 0.0, 0.4, 28.0, "Snow Showers")],
            ),
        ]

        evaluated_routes: list[EvaluatedRoute] = []
        for r_idx, (name, summary, dist, dur, traf_dur, coords, wx_profiles) in enumerate(corridor_defs):
            cps: list[EvaluatedCheckpoint] = []
            buckets = {lvl: 0.0 for lvl in RiskLevel}
            scores: list[float] = []
            max_lvl = RiskLevel.LOW
            seg_miles = round(dist / max(1, len(coords) - 1), 2)

            for c_idx, (coord, (wind, rain, snow, temp, cond)) in enumerate(zip(coords, wx_profiles, strict=True)):
                eta = dep_time + timedelta(seconds=int(traf_dur * (c_idx / (len(coords) - 1))))
                cp_sample = CheckpointSample(
                    sequence_index=c_idx,
                    distance_from_origin_miles=round(c_idx * seg_miles, 2),
                    segment_miles=0.0 if c_idx == 0 else seg_miles,
                    coordinate=coord,
                    eta_utc=eta,
                    eta_local_iso=eta.isoformat(),
                    timezone_name="America/Denver",
                )
                wx_pt = WeatherForecastPoint(
                    coordinate=coord,
                    forecast_time_utc=eta,
                    temperature_f=temp,
                    wind_speed_mph=wind,
                    wind_gust_mph=wind + 8.0,
                    rain_in_hr=rain,
                    snow_in_hr=snow,
                    visibility_miles=10.0 if snow == 0 else 2.5,
                    humidity_pct=60.0,
                    condition_code="200",
                    condition_label=cond,
                    provider="seed",
                )
                risk = risk_engine.evaluate(wind, rain, snow, load_lbs)
                cps.append(EvaluatedCheckpoint(checkpoint=cp_sample, weather=wx_pt, risk=risk))
                buckets[risk.risk_level] += cp_sample.segment_miles
                scores.append(risk.risk_score)
                if risk.risk_level.severity_rank > max_lvl.severity_rank:
                    max_lvl = risk.risk_level

            evaluated_routes.append(
                EvaluatedRoute(
                    route_id=str(uuid4()),
                    route_index=r_idx,
                    name=name,
                    summary=summary,
                    provider="seed",
                    distance_miles=dist,
                    duration_seconds=dur,
                    traffic_duration_seconds=traf_dur,
                    geometry=tuple(coords),
                    checkpoints=tuple(cps),
                    low_miles=round(buckets[RiskLevel.LOW], 2),
                    moderate_miles=round(buckets[RiskLevel.MODERATE], 2),
                    high_miles=round(buckets[RiskLevel.HIGH], 2),
                    severe_miles=round(buckets[RiskLevel.SEVERE], 2),
                    no_travel_miles=round(buckets[RiskLevel.NO_TRAVEL], 2),
                    average_risk_score=round(sum(scores) / len(scores), 2),
                    max_risk_level=max_lvl,
                    max_risk_color=max_lvl.color_hex,
                )
            )

        rec = rec_engine.recommend(evaluated_routes, load_weight_lbs=load_lbs)
        saved = repo.save_planned_trip(
            user_id=dispatcher.id,
            origin_query="Denver, CO",
            origin_label="Denver, Colorado, United States",
            origin_lat=39.7392,
            origin_lon=-104.9903,
            destination_query="Cheyenne, WY",
            destination_label="Cheyenne, Wyoming, United States",
            destination_lat=41.1400,
            destination_lon=-104.8202,
            departure_time_utc=dep_time,
            load_weight_lbs=load_lbs,
            checkpoint_interval_miles=25,
            expected_speed_mph=58.0,
            recommendation_result=rec,
        )
        AuditLog.objects.create(
            user=dispatcher,
            action="SEED_TRIP_CREATED",
            resource_type="Trip",
            resource_id=str(saved["id"]),
            correlation_id="seed-init",
            metadata={"origin": "Denver, CO", "destination": "Cheyenne, WY"},
        )
        self.stdout.write(self.style.SUCCESS(f"Seeded users and sample trip {saved['id']}."))
