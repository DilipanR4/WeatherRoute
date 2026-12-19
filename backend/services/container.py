"""Dependency Injection container resolving configured providers and services."""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings

from domain.exceptions import DomainValidationError
from domain.interfaces import GeocodingService, RoutingService, TimezoneResolver, WeatherService
from services.caching import CachedGeocodingService, CachedWeatherService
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


@dataclass(frozen=True)
class ServiceProviderContainer:
    """Resolved provider instances injected into application services."""

    http_client: ResilientHttpClient
    timezone_resolver: TimezoneResolver
    geocoding_service: GeocodingService
    routing_service: RoutingService
    weather_service: WeatherService


def build_http_client() -> ResilientHttpClient:
    return ResilientHttpClient(
        timeout_seconds=float(getattr(settings, "EXTERNAL_API_TIMEOUT_SECONDS", 8.0)),
        max_retries=int(getattr(settings, "EXTERNAL_API_MAX_RETRIES", 3)),
        failure_threshold=int(getattr(settings, "CIRCUIT_BREAKER_FAILURE_THRESHOLD", 5)),
        recovery_seconds=float(getattr(settings, "CIRCUIT_BREAKER_RECOVERY_SECONDS", 30.0)),
    )


def resolve_weather_provider(
    provider_name: str | None = None,
    http_client: ResilientHttpClient | None = None,
    use_cache: bool = True,
) -> WeatherService:
    client = http_client or build_http_client()
    name = (provider_name or getattr(settings, "WEATHER_PROVIDER", "open_meteo")).lower()

    if name == "tomorrow_io":
        inner: WeatherService = TomorrowIoWeatherService(
            client, getattr(settings, "TOMORROW_IO_API_KEY", "")
        )
    elif name == "weatherapi":
        inner = WeatherApiWeatherService(client, getattr(settings, "WEATHERAPI_API_KEY", ""))
    elif name == "openweather":
        inner = OpenWeatherWeatherService(client, getattr(settings, "OPENWEATHER_API_KEY", ""))
    elif name == "open_meteo":
        inner = OpenMeteoWeatherService(
            client, getattr(settings, "OPEN_METEO_BASE_URL", "https://api.open-meteo.com")
        )
    else:
        raise DomainValidationError(
            f"Unsupported weather provider '{name}'. "
            "Choose from: tomorrow_io, weatherapi, openweather, open_meteo."
        )

    return CachedWeatherService(inner) if use_cache else inner


def resolve_routing_provider(
    provider_name: str | None = None,
    http_client: ResilientHttpClient | None = None,
) -> RoutingService:
    client = http_client or build_http_client()
    name = (provider_name or getattr(settings, "ROUTING_PROVIDER", "osrm")).lower()

    if name == "openrouteservice":
        return OpenRouteServiceRoutingService(
            client, getattr(settings, "OPENROUTESERVICE_API_KEY", "")
        )
    if name == "mapbox":
        return MapboxRoutingService(client, getattr(settings, "MAPBOX_ACCESS_TOKEN", ""))
    if name == "here":
        return HereRoutingService(client, getattr(settings, "HERE_API_KEY", ""))
    if name == "graphhopper":
        return GraphHopperRoutingService(client, getattr(settings, "GRAPHHOPPER_API_KEY", ""))
    if name == "osrm":
        return OSRMRoutingService(
            client, getattr(settings, "OSRM_BASE_URL", "https://router.project-osrm.org")
        )
    raise DomainValidationError(
        f"Unsupported routing provider '{name}'. "
        "Choose from: openrouteservice, mapbox, here, graphhopper, osrm."
    )


def resolve_geocoding_provider(
    provider_name: str | None = None,
    http_client: ResilientHttpClient | None = None,
    timezone_resolver: TimezoneResolver | None = None,
    use_cache: bool = True,
) -> GeocodingService:
    client = http_client or build_http_client()
    tz = timezone_resolver or TimezoneFinderResolver()
    name = (provider_name or getattr(settings, "GEOCODING_PROVIDER", "nominatim")).lower()

    if name == "nominatim":
        inner: GeocodingService = NominatimGeocodingService(
            client, tz, getattr(settings, "NOMINATIM_BASE_URL", "https://nominatim.openstreetmap.org")
        )
    elif name == "mapbox":
        inner = MapboxGeocodingService(client, tz, getattr(settings, "MAPBOX_ACCESS_TOKEN", ""))
    elif name == "openrouteservice":
        inner = OpenRouteServiceGeocodingService(
            client, tz, getattr(settings, "OPENROUTESERVICE_API_KEY", "")
        )
    elif name == "here":
        inner = HereGeocodingService(client, tz, getattr(settings, "HERE_API_KEY", ""))
    else:
        raise DomainValidationError(
            f"Unsupported geocoding provider '{name}'. "
            "Choose from: nominatim, mapbox, openrouteservice, here."
        )

    return CachedGeocodingService(inner) if use_cache else inner


def build_container(
    *,
    routing_provider: str | None = None,
    weather_provider: str | None = None,
    geocoding_provider: str | None = None,
) -> ServiceProviderContainer:
    client = build_http_client()
    tz = TimezoneFinderResolver()
    return ServiceProviderContainer(
        http_client=client,
        timezone_resolver=tz,
        geocoding_service=resolve_geocoding_provider(geocoding_provider, client, tz),
        routing_service=resolve_routing_provider(routing_provider, client),
        weather_service=resolve_weather_provider(weather_provider, client),
    )
