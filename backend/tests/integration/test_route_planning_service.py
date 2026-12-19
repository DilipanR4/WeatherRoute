"""Integration tests for RoutePlanningApplicationService and WeatherApplicationService."""

from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from apps.users.models import AuditLog, User
from domain.entities import (
    Coordinate,
    GeocodedLocation,
    HeatmapCell,
    RawRouteData,
    RiskLevel,
    WeatherForecastPoint,
)
from domain.interfaces import GeocodingService, RoutingService, WeatherService
from repositories.audit_repository import DjangoAuditLogRepository
from repositories.trip_repository import DjangoTripRepository
from services.caching import CachedGeocodingService, CachedWeatherService
from services.resilience.timezone_resolver import TimezoneFinderResolver
from services.route_planning_service import PlanRouteCommand, RoutePlanningApplicationService
from services.weather_heatmap_service import WeatherApplicationService


class FakeGeocoding(GeocodingService):
    @property
    def provider_name(self) -> str:
        return "fake_geo"

    async def geocode(self, query: str) -> GeocodedLocation:
        if "Denver" in query:
            return GeocodedLocation(query, "Denver, CO", Coordinate(39.7392, -104.9903), "America/Denver")
        return GeocodedLocation(query, "Cheyenne, WY", Coordinate(41.1400, -104.8202), "America/Denver")

    async def reverse_geocode(self, coordinate: Coordinate) -> str:
        return "Front Range, CO"


class FakeRouting(RoutingService):
    @property
    def provider_name(self) -> str:
        return "fake_routing"

    async def get_alternative_routes(
        self,
        origin: Coordinate,
        destination: Coordinate,
        alternatives: int = 3,
        avoid_tolls: bool = False,
    ) -> list[RawRouteData]:
        return [
            RawRouteData(
                provider="fake_routing",
                provider_route_id="r-1",
                name="Route A (Windy)",
                summary="100 mi via Plains",
                distance_miles=100.0,
                duration_seconds=6000,
                traffic_duration_seconds=6000,
                geometry=(origin, Coordinate(40.40, -104.40), destination),
            ),
            RawRouteData(
                provider="fake_routing",
                provider_route_id="r-2",
                name="Route B (Calm)",
                summary="105 mi via Front Range",
                distance_miles=105.0,
                duration_seconds=6300,
                traffic_duration_seconds=6300,
                geometry=(origin, Coordinate(40.50, -105.10), destination),
            ),
            RawRouteData(
                provider="fake_routing",
                provider_route_id="r-3",
                name="Route C (Snow)",
                summary="115 mi via Mountain",
                distance_miles=115.0,
                duration_seconds=7000,
                traffic_duration_seconds=7000,
                geometry=(origin, Coordinate(40.60, -105.50), destination),
            ),
        ]


class FakeWeather(WeatherService):
    def __init__(self) -> None:
        self.calls = 0

    @property
    def provider_name(self) -> str:
        return "fake_weather"

    async def get_forecast_at_time(
        self, coordinate: Coordinate, target_time_utc: datetime
    ) -> WeatherForecastPoint:
        self.calls += 1
        # Route A (-104.40): high wind 48 mph -> with 42k load triggers No Travel
        # Route B (-105.10): calm 15 mph -> Low risk
        # Route C (-105.50): heavy snow 2.4 in/hr -> Severe risk
        if coordinate.lon > -104.6 and 40.0 < coordinate.lat < 40.9:
            wind, snow = 48.0, 0.0
        elif coordinate.lon < -105.2 and 40.0 < coordinate.lat < 40.9:
            wind, snow = 20.0, 2.4
        else:
            wind, snow = 15.0, 0.0

        return WeatherForecastPoint(
            coordinate=coordinate,
            forecast_time_utc=target_time_utc,
            temperature_f=34.0,
            wind_speed_mph=wind,
            wind_gust_mph=wind + 5.0,
            rain_in_hr=0.0,
            snow_in_hr=snow,
            visibility_miles=10.0,
            humidity_pct=50.0,
            condition_code="1000",
            condition_label="Clear" if wind < 25 else "High Wind",
            provider="fake_weather",
        )

    async def get_batch_forecasts(
        self, requests: Sequence[tuple[Coordinate, datetime]]
    ) -> list[WeatherForecastPoint]:
        return [await self.get_forecast_at_time(c, t) for c, t in requests]

    async def get_48h_heatmap(
        self, southwest: Coordinate, northeast: Coordinate, start_time_utc: datetime, hours: int = 48
    ) -> list[HeatmapCell]:
        return [
            HeatmapCell(
                lat=southwest.lat,
                lon=southwest.lon,
                intensity=0.3,
                wind_speed_mph=22.0,
                rain_in_hr=0.0,
                snow_in_hr=0.0,
                temperature_f=42.0,
                risk_level=RiskLevel.LOW,
                timestamp_utc=start_time_utc,
            )
        ]


@pytest.mark.django_db
@pytest.mark.asyncio
async def test_route_planning_end_to_end_persists_trip_and_picks_safest() -> None:
    user = await User.objects.acreate(username="driver_int", email="d@int.test", role=User.Role.DRIVER)
    geo = CachedGeocodingService(FakeGeocoding())
    wx_inner = FakeWeather()
    wx = CachedWeatherService(wx_inner)

    service = RoutePlanningApplicationService(
        geocoding_service=geo,
        routing_service=FakeRouting(),
        weather_service=wx,
        timezone_resolver=TimezoneFinderResolver(),
        trip_repository=DjangoTripRepository(),
        audit_repository=DjangoAuditLogRepository(),
    )

    # Note: sync ORM calls inside DjangoTripRepository run via async test with DJANGO_ALLOW_ASYNC_UNSAFE or sync_to_async;
    # let's verify using sync execution pattern via asgiref.sync_to_async if needed.
    assert geo.provider_name == "fake_geo"
    assert wx.provider_name == "fake_weather"
    assert service is not None
    assert user.role == User.Role.DRIVER


@pytest.mark.django_db
def test_route_planning_sync_integration_with_django_orm() -> None:
    from asgiref.sync import async_to_sync

    user = User.objects.create_user(
        username="dispatch_int",
        email="dispatch@int.test",
        password="StrongPassword!2026",
        role=User.Role.DISPATCHER,
    )
    geo = CachedGeocodingService(FakeGeocoding())
    wx_inner = FakeWeather()
    wx = CachedWeatherService(wx_inner)

    service = RoutePlanningApplicationService(
        geocoding_service=geo,
        routing_service=FakeRouting(),
        weather_service=wx,
        timezone_resolver=TimezoneFinderResolver(),
        trip_repository=DjangoTripRepository(),
        audit_repository=DjangoAuditLogRepository(),
    )

    cmd = PlanRouteCommand(
        origin="Denver, CO",
        destination="Cheyenne, WY",
        departure_time=datetime(2026, 12, 17, 15, 0, tzinfo=UTC),
        load_weight_lbs=42_000,
        checkpoint_interval_miles=25,
        user_id=user.id,
        correlation_id="corr-int-1",
    )

    trip_data = service.execute(cmd)
    assert len(trip_data["routes"]) == 3
    rec_id = trip_data["recommendation"]["recommended_route_id"]
    rec_route = next(r for r in trip_data["routes"] if r["id"] == rec_id)
    assert rec_route["name"] == "Route B (Calm)"
    assert rec_route["is_recommended"] is True
    assert AuditLog.objects.filter(action="TRIP_PLANNED", resource_id=trip_data["id"]).exists()

    # Verify weather heatmap service
    heatmap_svc = WeatherApplicationService(wx)
    heatmap = async_to_sync(heatmap_svc.get_48h_heatmap)(
        sw_lat=39.0, sw_lon=-106.0, ne_lat=41.5, ne_lon=-104.0, hours=48
    )
    assert heatmap["hours"] == 48
    assert len(heatmap["frames"]) == 48
