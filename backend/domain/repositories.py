"""Repository port interfaces (Dependency Inversion) for persistence decoupling."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any
from uuid import UUID


class TripRepositoryPort(ABC):
    """Port for Trip, Route, Checkpoint, WeatherObservation, and Recommendation persistence."""

    @abstractmethod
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
        recommendation_result: Any,
    ) -> dict[str, Any]:
        """Persist a planned trip and all evaluated routes, checkpoints, weather, and recommendation."""

    @abstractmethod
    def get_trip_by_id(self, trip_id: UUID) -> dict[str, Any] | None:
        """Retrieve a full trip aggregate by trip UUID."""

    @abstractmethod
    def get_route_by_id(self, route_id: UUID) -> dict[str, Any] | None:
        """Retrieve a single evaluated route with checkpoints and observations."""

    @abstractmethod
    def list_trips(
        self,
        *,
        user_id: UUID | None = None,
        risk_level: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        """Return paginated trip summaries and total count."""

    @abstractmethod
    def get_recommendation_for_trip(self, trip_id: UUID) -> dict[str, Any] | None:
        """Retrieve recommendation details for a trip."""


class AuditLogRepositoryPort(ABC):
    """Port for immutable security and operational audit logging."""

    @abstractmethod
    def record(
        self,
        *,
        user_id: UUID | None,
        action: str,
        resource_type: str,
        resource_id: str,
        ip_address: str | None,
        correlation_id: str,
        metadata: dict[str, Any],
    ) -> None:
        """Persist an audit log entry."""
