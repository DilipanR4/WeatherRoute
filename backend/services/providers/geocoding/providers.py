"""Geocoding providers: Nominatim, Mapbox, OpenRouteService, and HERE."""

from __future__ import annotations

from typing import Any

from domain.entities import Coordinate, GeocodedLocation
from domain.exceptions import DomainValidationError, EntityNotFoundError
from domain.interfaces import GeocodingService, TimezoneResolver
from services.resilience.http_client import ResilientHttpClient


class NominatimGeocodingService(GeocodingService):
    """OpenStreetMap Nominatim geocoding adapter (no API key required)."""

    def __init__(
        self,
        http_client: ResilientHttpClient,
        timezone_resolver: TimezoneResolver,
        base_url: str = "https://nominatim.openstreetmap.org",
    ) -> None:
        self._http = http_client
        self._tz = timezone_resolver
        self._base_url = base_url.rstrip("/")

    @property
    def provider_name(self) -> str:
        return "nominatim"

    async def geocode(self, query: str) -> GeocodedLocation:
        cleaned = query.strip()
        if not cleaned:
            raise DomainValidationError("Location query cannot be empty.")

        data = await self._http.request_json(
            provider=self.provider_name,
            method="GET",
            url=f"{self._base_url}/search",
            params={"q": cleaned, "format": "jsonv2", "limit": 1, "addressdetails": 1},
        )
        items = data.get("items", [])
        if not items:
            raise EntityNotFoundError(f"Could not geocode location '{cleaned}'.")

        top = items[0]
        coord = Coordinate(lat=float(top["lat"]), lon=float(top["lon"]))
        return GeocodedLocation(
            query=cleaned,
            display_name=str(top.get("display_name", cleaned)),
            coordinate=coord,
            timezone_name=self._tz.resolve_timezone(coord),
        )

    async def reverse_geocode(self, coordinate: Coordinate) -> str:
        data = await self._http.request_json(
            provider=self.provider_name,
            method="GET",
            url=f"{self._base_url}/reverse",
            params={"lat": coordinate.lat, "lon": coordinate.lon, "format": "jsonv2"},
        )
        return str(data.get("display_name", f"{coordinate.lat:.4f}, {coordinate.lon:.4f}"))


class MapboxGeocodingService(GeocodingService):
    """Mapbox Geocoding v6 adapter."""

    def __init__(
        self,
        http_client: ResilientHttpClient,
        timezone_resolver: TimezoneResolver,
        access_token: str,
    ) -> None:
        if not access_token:
            raise DomainValidationError("MAPBOX_ACCESS_TOKEN is required for Mapbox geocoding.")
        self._http = http_client
        self._tz = timezone_resolver
        self._token = access_token

    @property
    def provider_name(self) -> str:
        return "mapbox"

    async def geocode(self, query: str) -> GeocodedLocation:
        cleaned = query.strip()
        if not cleaned:
            raise DomainValidationError("Location query cannot be empty.")

        is_single_word = len(cleaned.split()) == 1 and "," not in cleaned
        features: list[dict[str, Any]] = []
        if is_single_word:
            data = await self._http.request_json(
                provider=self.provider_name,
                method="GET",
                url="https://api.mapbox.com/search/geocode/v6/forward",
                params={
                    "q": cleaned,
                    "limit": 5,
                    "types": "place,locality,district,region,country",
                    "access_token": self._token,
                },
            )
            features = data.get("features", [])
        if not features:
            data = await self._http.request_json(
                provider=self.provider_name,
                method="GET",
                url="https://api.mapbox.com/search/geocode/v6/forward",
                params={"q": cleaned, "limit": 5, "access_token": self._token},
            )
            features = data.get("features", [])
        if not features:
            raise EntityNotFoundError(f"Mapbox could not geocode '{cleaned}'.")

        preferred_types = {"place", "locality", "district", "region", "country"}
        feature = next(
            (
                f
                for f in features
                if str(f.get("properties", {}).get("feature_type", "")).lower() in preferred_types
            ),
            features[0],
        )
        lon, lat = feature["geometry"]["coordinates"]
        coord = Coordinate(lat=float(lat), lon=float(lon))
        props = feature.get("properties", {})
        return GeocodedLocation(
            query=cleaned,
            display_name=str(props.get("full_address") or props.get("name") or cleaned),
            coordinate=coord,
            timezone_name=self._tz.resolve_timezone(coord),
        )

    async def reverse_geocode(self, coordinate: Coordinate) -> str:
        data = await self._http.request_json(
            provider=self.provider_name,
            method="GET",
            url="https://api.mapbox.com/search/geocode/v6/reverse",
            params={
                "longitude": coordinate.lon,
                "latitude": coordinate.lat,
                "limit": 1,
                "access_token": self._token,
            },
        )
        features = data.get("features", [])
        if not features:
            return f"{coordinate.lat:.4f}, {coordinate.lon:.4f}"
        props = features[0].get("properties", {})
        return str(props.get("full_address") or props.get("name") or f"{coordinate.lat:.4f}, {coordinate.lon:.4f}")


class OpenRouteServiceGeocodingService(GeocodingService):
    """OpenRouteService Pelias geocoding adapter."""

    def __init__(
        self,
        http_client: ResilientHttpClient,
        timezone_resolver: TimezoneResolver,
        api_key: str,
    ) -> None:
        if not api_key:
            raise DomainValidationError("OPENROUTESERVICE_API_KEY is required for ORS geocoding.")
        self._http = http_client
        self._tz = timezone_resolver
        self._api_key = api_key

    @property
    def provider_name(self) -> str:
        return "openrouteservice"

    async def geocode(self, query: str) -> GeocodedLocation:
        cleaned = query.strip()
        if not cleaned:
            raise DomainValidationError("Location query cannot be empty.")

        data = await self._http.request_json(
            provider=self.provider_name,
            method="GET",
            url="https://api.openrouteservice.org/geocode/search",
            params={"api_key": self._api_key, "text": cleaned, "size": 1},
        )
        features = data.get("features", [])
        if not features:
            raise EntityNotFoundError(f"OpenRouteService could not geocode '{cleaned}'.")
        feature = features[0]
        lon, lat = feature["geometry"]["coordinates"]
        coord = Coordinate(lat=float(lat), lon=float(lon))
        label = feature.get("properties", {}).get("label", cleaned)
        return GeocodedLocation(
            query=cleaned,
            display_name=str(label),
            coordinate=coord,
            timezone_name=self._tz.resolve_timezone(coord),
        )

    async def reverse_geocode(self, coordinate: Coordinate) -> str:
        data = await self._http.request_json(
            provider=self.provider_name,
            method="GET",
            url="https://api.openrouteservice.org/geocode/reverse",
            params={
                "api_key": self._api_key,
                "point.lon": coordinate.lon,
                "point.lat": coordinate.lat,
                "size": 1,
            },
        )
        features = data.get("features", [])
        if not features:
            return f"{coordinate.lat:.4f}, {coordinate.lon:.4f}"
        return str(features[0].get("properties", {}).get("label", f"{coordinate.lat:.4f}, {coordinate.lon:.4f}"))


class HereGeocodingService(GeocodingService):
    """HERE Geocoding & Search v1 adapter."""

    def __init__(
        self,
        http_client: ResilientHttpClient,
        timezone_resolver: TimezoneResolver,
        api_key: str,
    ) -> None:
        if not api_key:
            raise DomainValidationError("HERE_API_KEY is required for HERE geocoding.")
        self._http = http_client
        self._tz = timezone_resolver
        self._api_key = api_key

    @property
    def provider_name(self) -> str:
        return "here"

    async def geocode(self, query: str) -> GeocodedLocation:
        cleaned = query.strip()
        if not cleaned:
            raise DomainValidationError("Location query cannot be empty.")

        data = await self._http.request_json(
            provider=self.provider_name,
            method="GET",
            url="https://geocode.search.hereapi.com/v1/geocode",
            params={"q": cleaned, "limit": 1, "apiKey": self._api_key},
        )
        items = data.get("items", [])
        if not items:
            raise EntityNotFoundError(f"HERE could not geocode '{cleaned}'.")
        top = items[0]
        pos = top["position"]
        coord = Coordinate(lat=float(pos["lat"]), lon=float(pos["lng"]))
        return GeocodedLocation(
            query=cleaned,
            display_name=str(top.get("title", cleaned)),
            coordinate=coord,
            timezone_name=self._tz.resolve_timezone(coord),
        )

    async def reverse_geocode(self, coordinate: Coordinate) -> str:
        data = await self._http.request_json(
            provider=self.provider_name,
            method="GET",
            url="https://revgeocode.search.hereapi.com/v1/revgeocode",
            params={"at": f"{coordinate.lat},{coordinate.lon}", "limit": 1, "apiKey": self._api_key},
        )
        items = data.get("items", [])
        if not items:
            return f"{coordinate.lat:.4f}, {coordinate.lon:.4f}"
        return str(items[0].get("title", f"{coordinate.lat:.4f}, {coordinate.lon:.4f}"))
