"""Integration tests for seed_data command, Celery weather refresh task, DI container, and caching."""

from datetime import UTC, datetime

import httpx
import pytest
import respx
from django.core.management import call_command

from apps.routing.models import Trip
from apps.users.models import User
from apps.weather.tasks import refresh_upcoming_trips_weather
from domain.entities import Coordinate
from domain.exceptions import DomainValidationError
from services.container import (
    resolve_geocoding_provider,
    resolve_routing_provider,
    resolve_weather_provider,
)
from services.resilience.timezone_resolver import TimezoneFinderResolver, _pure_python_us_timezone


@pytest.mark.django_db
@respx.mock
def test_seed_data_command_and_celery_refresh_task() -> None:
    call_command("seed_data")
    assert User.objects.filter(username="admin").exists()
    assert User.objects.filter(username="dispatcher").exists()
    assert User.objects.filter(username="driver1").exists()
    assert Trip.objects.count() == 1

    # Running seed_data again is idempotent
    call_command("seed_data")
    assert Trip.objects.count() == 1

    # Test Celery task refreshing upcoming trip weather
    respx.get("https://api.open-meteo.com/v1/forecast").mock(
        return_value=httpx.Response(
            200,
            json={
                "hourly": {
                    "time": ["2026-12-17T15:00", "2026-12-17T18:00"],
                    "temperature_2m": [35.0, 33.0],
                    "relative_humidity_2m": [70, 75],
                    "rain": [0.0, 0.2],
                    "snowfall": [0.0, 0.0],
                    "wind_speed_10m": [27.0, 36.0],
                    "wind_gusts_10m": [34.0, 44.0],
                    "visibility": [12000, 10000],
                    "weather_code": [61, 61],
                }
            },
        )
    )
    summary = refresh_upcoming_trips_weather()
    assert summary["trips_scanned"] >= 1
    assert summary["checkpoints_updated"] >= 4


def test_di_container_resolves_and_validates_all_providers(settings) -> None:  # type: ignore[no-untyped-def]
    settings.TOMORROW_IO_API_KEY = "tio-key"
    settings.WEATHERAPI_API_KEY = "wa-key"
    settings.OPENWEATHER_API_KEY = "ow-key"
    settings.OPENROUTESERVICE_API_KEY = "ors-key"
    settings.MAPBOX_ACCESS_TOKEN = "mb-key"
    settings.HERE_API_KEY = "here-key"
    settings.GRAPHHOPPER_API_KEY = "gh-key"

    for wx_name in ("open_meteo", "tomorrow_io", "weatherapi", "openweather"):
        assert resolve_weather_provider(wx_name).provider_name == wx_name

    for rt_name in ("osrm", "openrouteservice", "mapbox", "here", "graphhopper"):
        assert resolve_routing_provider(rt_name).provider_name == rt_name

    for geo_name in ("nominatim", "mapbox", "openrouteservice", "here"):
        assert resolve_geocoding_provider(geo_name).provider_name == geo_name

    with pytest.raises(DomainValidationError):
        resolve_weather_provider("unknown")
    with pytest.raises(DomainValidationError):
        resolve_routing_provider("unknown")
    with pytest.raises(DomainValidationError):
        resolve_geocoding_provider("unknown")


def test_pure_python_timezone_resolver_coverage() -> None:
    resolver = TimezoneFinderResolver()
    assert resolver.resolve_timezone(Coordinate(39.7392, -104.9903)) == "America/Denver"
    assert _pure_python_us_timezone(40.71, -74.00) == "America/New_York"
    assert _pure_python_us_timezone(41.87, -87.62) == "America/Chicago"
    assert _pure_python_us_timezone(34.05, -118.24) == "America/Los_Angeles"
    assert _pure_python_us_timezone(61.21, -155.0) == "America/Anchorage"
    assert _pure_python_us_timezone(21.30, -157.85) == "Pacific/Honolulu"
    assert _pure_python_us_timezone(51.50, 0.12) == "Europe/London"
    assert _pure_python_us_timezone(35.67, 139.65) == "Asia/Tokyo"


@pytest.mark.asyncio
@respx.mock
async def test_cached_geocoding_reverse_and_open_meteo_heatmap() -> None:
    respx.get("https://nominatim.openstreetmap.org/reverse").mock(
        return_value=httpx.Response(200, json={"display_name": "Cheyenne, WY"})
    )
    geo = resolve_geocoding_provider("nominatim")
    label1 = await geo.reverse_geocode(Coordinate(41.14, -104.82))
    label2 = await geo.reverse_geocode(Coordinate(41.14, -104.82))
    assert label1 == "Cheyenne, WY"
    assert label2 == "Cheyenne, WY"

    respx.get("https://api.open-meteo.com/v1/forecast").mock(
        return_value=httpx.Response(
            200,
            json={
                "hourly": {
                    "time": ["2026-12-17T15:00", "2026-12-17T16:00"],
                    "temperature_2m": [40.0, 39.0],
                    "relative_humidity_2m": [50, 52],
                    "rain": [0.0, 0.15],
                    "snowfall": [0.0, 0.0],
                    "wind_speed_10m": [15.0, 28.0],
                    "wind_gusts_10m": [20.0, 35.0],
                    "visibility": [16093, 12000],
                    "weather_code": [0, 61],
                }
            },
        )
    )
    wx = resolve_weather_provider("open_meteo")
    start = datetime(2026, 12, 17, 15, 0, tzinfo=UTC)
    cells1 = await wx.get_48h_heatmap(Coordinate(39.0, -106.0), Coordinate(41.0, -104.0), start, hours=2)
    cells2 = await wx.get_48h_heatmap(Coordinate(39.0, -106.0), Coordinate(41.0, -104.0), start, hours=2)
    assert len(cells1) > 0
    assert len(cells2) == len(cells1)
