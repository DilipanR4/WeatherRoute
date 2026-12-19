"""Unit tests for all Weather, Routing, and Geocoding provider adapters."""

from datetime import UTC, datetime

import httpx
import pytest
import respx

from domain.entities import Coordinate
from services.providers.geocoding.providers import (
    HereGeocodingService,
    MapboxGeocodingService,
    NominatimGeocodingService,
    OpenRouteServiceGeocodingService,
)
from services.providers.routing.providers import (
    GraphHopperRoutingService,
    HereRoutingService,
    MapboxRoutingService,
    OpenRouteServiceRoutingService,
    OSRMRoutingService,
)
from services.providers.weather.providers import (
    OpenMeteoWeatherService,
    OpenWeatherWeatherService,
    TomorrowIoWeatherService,
    WeatherApiWeatherService,
)
from services.resilience.http_client import ResilientHttpClient
from services.resilience.timezone_resolver import TimezoneFinderResolver


@pytest.fixture
def http_client() -> ResilientHttpClient:
    return ResilientHttpClient(timeout_seconds=2.0, max_retries=1)


@pytest.fixture
def tz_resolver() -> TimezoneFinderResolver:
    return TimezoneFinderResolver()


@pytest.mark.asyncio
@respx.mock
async def test_weather_providers_parse_responses(http_client: ResilientHttpClient) -> None:
    coord = Coordinate(39.7392, -104.9903)
    target = datetime(2026, 12, 17, 15, 0, tzinfo=UTC)

    # Open-Meteo
    respx.get("https://api.open-meteo.com/v1/forecast").mock(
        return_value=httpx.Response(
            200,
            json={
                "hourly": {
                    "time": ["2026-12-17T15:00"],
                    "temperature_2m": [38.5],
                    "relative_humidity_2m": [62],
                    "rain": [0.15],
                    "snowfall": [0.0],
                    "wind_speed_10m": [28.0],
                    "wind_gusts_10m": [36.0],
                    "visibility": [12000],
                    "weather_code": [61],
                }
            },
        )
    )
    om = OpenMeteoWeatherService(http_client)
    pt1 = await om.get_forecast_at_time(coord, target)
    assert pt1.wind_speed_mph == 28.0
    assert pt1.rain_in_hr == 0.15
    assert pt1.provider == "open_meteo"

    # Tomorrow.io
    respx.get("https://api.tomorrow.io/v4/timelines").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": {
                    "timelines": [
                        {
                            "intervals": [
                                {
                                    "startTime": "2026-12-17T15:00:00Z",
                                    "values": {
                                        "temperature": 40.0,
                                        "windSpeed": 37.0,
                                        "windGust": 48.0,
                                        "rainIntensity": 0.30,
                                        "snowIntensity": 0.0,
                                        "visibility": 6.0,
                                        "humidity": 70,
                                        "weatherCode": 4001,
                                    },
                                }
                            ]
                        }
                    ]
                }
            },
        )
    )
    tio = TomorrowIoWeatherService(http_client, api_key="test-key")
    pt2 = await tio.get_forecast_at_time(coord, target)
    assert pt2.wind_speed_mph == 37.0
    assert pt2.rain_in_hr == 0.30
    assert pt2.provider == "tomorrow_io"

    # WeatherAPI
    respx.get("https://api.weatherapi.com/v1/forecast.json").mock(
        return_value=httpx.Response(
            200,
            json={
                "forecast": {
                    "forecastday": [
                        {
                            "hour": [
                                {
                                    "time_epoch": int(target.timestamp()),
                                    "temp_f": 28.0,
                                    "wind_mph": 22.0,
                                    "gust_mph": 30.0,
                                    "precip_in": 0.0,
                                    "snow_cm": 5.08,
                                    "vis_miles": 2.0,
                                    "humidity": 85,
                                    "condition": {"code": 1225, "text": "Heavy snow"},
                                }
                            ]
                        }
                    ]
                }
            },
        )
    )
    wa = WeatherApiWeatherService(http_client, api_key="test-key")
    pt3 = await wa.get_forecast_at_time(coord, target)
    assert pt3.snow_in_hr == pytest.approx(2.0, abs=0.05)
    assert pt3.provider == "weatherapi"

    # OpenWeather
    respx.get("https://api.openweathermap.org/data/2.5/forecast").mock(
        return_value=httpx.Response(
            200,
            json={
                "list": [
                    {
                        "dt": int(target.timestamp()),
                        "main": {"temp": 45.0, "humidity": 65},
                        "wind": {"speed": 31.0, "gust": 40.0},
                        "rain": {"3h": 15.24},
                        "visibility": 8046,
                        "weather": [{"id": 501, "description": "moderate rain"}],
                    }
                ]
            },
        )
    )
    ow = OpenWeatherWeatherService(http_client, api_key="test-key")
    pt4 = await ow.get_forecast_at_time(coord, target)
    assert pt4.wind_speed_mph == 31.0
    assert pt4.rain_in_hr == pytest.approx(0.2, abs=0.02)
    assert pt4.provider == "openweather"


@pytest.mark.asyncio
@respx.mock
async def test_routing_and_geocoding_providers(
    http_client: ResilientHttpClient, tz_resolver: TimezoneFinderResolver
) -> None:
    o = Coordinate(39.7392, -104.9903)
    d = Coordinate(41.1400, -104.8202)
    line = [[-104.9903, 39.7392], [-104.9000, 40.4000], [-104.8202, 41.1400]]

    # Nominatim
    respx.get("https://nominatim.openstreetmap.org/search").mock(
        return_value=httpx.Response(200, json=[{"lat": "39.7392", "lon": "-104.9903", "display_name": "Denver, CO"}])
    )
    nom = NominatimGeocodingService(http_client, tz_resolver)
    loc = await nom.geocode("Denver, CO")
    assert loc.display_name == "Denver, CO"
    assert loc.timezone_name == "America/Denver"

    # Mapbox Geocoding & Routing
    respx.get("https://api.mapbox.com/search/geocode/v6/forward").mock(
        return_value=httpx.Response(200, json={"features": [{"geometry": {"coordinates": [-104.99, 39.73]}, "properties": {"full_address": "Denver"}}]})
    )
    mb_geo = MapboxGeocodingService(http_client, tz_resolver, "pk.test")
    assert (await mb_geo.geocode("Denver")).display_name == "Denver"

    respx.get(url__startswith="https://api.mapbox.com/directions/v5/mapbox/driving-traffic/").mock(
        return_value=httpx.Response(200, json={"routes": [{"distance": 160934.4, "duration": 6000, "duration_typical": 5800, "geometry": {"coordinates": line}}]})
    )
    mb_rt = MapboxRoutingService(http_client, "pk.test")
    mb_routes = await mb_rt.get_alternative_routes(o, d)
    assert mb_routes[0].distance_miles == pytest.approx(100.0, abs=0.1)

    # ORS Geocoding & Routing
    respx.get("https://api.openrouteservice.org/geocode/search").mock(
        return_value=httpx.Response(200, json={"features": [{"geometry": {"coordinates": [-104.99, 39.73]}, "properties": {"label": "Denver, CO"}}]})
    )
    ors_geo = OpenRouteServiceGeocodingService(http_client, tz_resolver, "ors-key")
    assert (await ors_geo.geocode("Denver")).display_name == "Denver, CO"

    respx.post("https://api.openrouteservice.org/v2/directions/driving-hgv/geojson").mock(
        return_value=httpx.Response(200, json={"features": [{"properties": {"summary": {"distance": 160934.4, "duration": 6100}}, "geometry": {"coordinates": line}}]})
    )
    ors_rt = OpenRouteServiceRoutingService(http_client, "ors-key")
    assert (await ors_rt.get_alternative_routes(o, d))[0].provider == "openrouteservice"

    # HERE Geocoding & Routing
    respx.get("https://geocode.search.hereapi.com/v1/geocode").mock(
        return_value=httpx.Response(200, json={"items": [{"title": "Denver", "position": {"lat": 39.73, "lng": -104.99}}]})
    )
    here_geo = HereGeocodingService(http_client, tz_resolver, "here-key")
    assert (await here_geo.geocode("Denver")).display_name == "Denver"

    respx.get("https://router.hereapi.com/v8/routes").mock(
        return_value=httpx.Response(200, json={"routes": [{"id": "h1", "sections": [{"summary": {"length": 160934.4, "duration": 6200, "baseDuration": 5900}}]}]})
    )
    here_rt = HereRoutingService(http_client, "here-key")
    assert (await here_rt.get_alternative_routes(o, d))[0].provider == "here"

    # GraphHopper
    respx.post("https://graphhopper.com/api/1/route").mock(
        return_value=httpx.Response(200, json={"paths": [{"distance": 160934.4, "time": 6000000, "points": {"coordinates": line}}]})
    )
    gh_rt = GraphHopperRoutingService(http_client, "gh-key")
    assert (await gh_rt.get_alternative_routes(o, d))[0].provider == "graphhopper"

    # OSRM
    respx.get(url__startswith="https://router.project-osrm.org/route/v1/driving/").mock(
        return_value=httpx.Response(200, json={"routes": [{"distance": 160934.4, "duration": 5500, "geometry": {"coordinates": line}}]})
    )
    osrm_rt = OSRMRoutingService(http_client)
    osrm_routes = await osrm_rt.get_alternative_routes(o, d)
    assert len(osrm_routes) >= 1
    assert osrm_routes[0].provider == "osrm"
