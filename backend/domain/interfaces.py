"""Domain service interfaces (ports) following Dependency Inversion Principle."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from datetime import datetime

from domain.entities import (
    Coordinate,
    GeocodedLocation,
    HeatmapCell,
    RawRouteData,
    WeatherForecastPoint,
)


class GeocodingService(ABC):
    """Port for converting place names/addresses into coordinates and vice versa."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Identifier of the concrete geocoding provider."""

    @abstractmethod
    async def geocode(self, query: str) -> GeocodedLocation:
        """Resolve an address or city/state string to a GeocodedLocation."""

    @abstractmethod
    async def reverse_geocode(self, coordinate: Coordinate) -> str:
        """Resolve coordinates to a human-readable location label."""


class RoutingService(ABC):
    """Port for generating alternative truck routes between origin and destination."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Identifier of the concrete routing provider."""

    @abstractmethod
    async def get_alternative_routes(
        self,
        origin: Coordinate,
        destination: Coordinate,
        alternatives: int = 3,
        avoid_tolls: bool = False,
        waypoints: Sequence[Coordinate] = (),
    ) -> list[RawRouteData]:
        """Return up to `alternatives` distinct route candidates."""


class WeatherService(ABC):
    """Port for fetching point-in-time forecast weather and 48-hour heatmap grids."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Identifier of the concrete weather provider."""

    @abstractmethod
    async def get_forecast_at_time(
        self,
        coordinate: Coordinate,
        target_time_utc: datetime,
    ) -> WeatherForecastPoint:
        """Fetch forecast weather closest to `target_time_utc` at `coordinate`."""

    @abstractmethod
    async def get_batch_forecasts(
        self,
        requests: Sequence[tuple[Coordinate, datetime]],
    ) -> list[WeatherForecastPoint]:
        """Fetch forecasts concurrently for a batch of (coordinate, eta_utc) pairs."""

    @abstractmethod
    async def get_48h_heatmap(
        self,
        southwest: Coordinate,
        northeast: Coordinate,
        start_time_utc: datetime,
        hours: int = 48,
    ) -> list[HeatmapCell]:
        """Fetch 48-hour spatial weather forecast data for heatmap rendering."""


class TimezoneResolver(ABC):
    """Port for resolving IANA timezone identifiers from coordinates."""

    @abstractmethod
    def resolve_timezone(self, coordinate: Coordinate) -> str:
        """Return an IANA timezone name such as 'America/Chicago'."""
