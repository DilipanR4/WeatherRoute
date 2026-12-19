"""Pure domain ETA Engine computing UTC and local checkpoint arrival timestamps."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from domain.entities import CheckpointSample
from domain.exceptions import DomainValidationError
from domain.interfaces import TimezoneResolver
from domain.rules.checkpoint_engine import RawCheckpointPosition


class ETAEngine:
    """
    Estimates checkpoint arrival times using:
    - Route distance
    - Expected average truck speed (derived or overridden)
    - Traffic duration
    - Departure time (timezone-aware)
    - Local timezone resolution at each checkpoint
    """

    def __init__(self, timezone_resolver: TimezoneResolver) -> None:
        self._timezone_resolver = timezone_resolver

    def compute_checkpoint_etas(
        self,
        checkpoints: Sequence[RawCheckpointPosition],
        departure_time: datetime,
        route_distance_miles: float,
        duration_seconds: int,
        traffic_duration_seconds: int | None = None,
        expected_speed_mph: float | None = None,
    ) -> list[CheckpointSample]:
        if not checkpoints:
            raise DomainValidationError("Cannot compute ETAs for empty checkpoint list.")
        if route_distance_miles < 0:
            raise DomainValidationError("Route distance cannot be negative.")
        if duration_seconds <= 0 and (not expected_speed_mph or expected_speed_mph <= 0):
            raise DomainValidationError("Either duration_seconds or expected_speed_mph must be > 0.")

        dep_utc = (
            departure_time.replace(tzinfo=UTC)
            if departure_time.tzinfo is None
            else departure_time.astimezone(UTC)
        )

        # Prefer traffic-aware duration; adjust if an explicit speed override is slower/faster
        effective_total_seconds = float(
            traffic_duration_seconds
            if traffic_duration_seconds and traffic_duration_seconds > 0
            else duration_seconds
        )
        if expected_speed_mph and expected_speed_mph > 0 and route_distance_miles > 0:
            speed_based_seconds = (route_distance_miles / expected_speed_mph) * 3600.0
            # Blend traffic delay ratio onto expected speed baseline
            traffic_overhead = max(0.0, effective_total_seconds - float(duration_seconds))
            effective_total_seconds = speed_based_seconds + traffic_overhead

        samples: list[CheckpointSample] = []
        for cp in checkpoints:
            progress = (
                0.0
                if route_distance_miles <= 1e-6
                else min(1.0, max(0.0, cp.distance_from_origin_miles / route_distance_miles))
            )
            elapsed_seconds = round(effective_total_seconds * progress)
            eta_utc = dep_utc + timedelta(seconds=elapsed_seconds)

            tz_name = self._timezone_resolver.resolve_timezone(cp.coordinate)
            try:
                local_tz = ZoneInfo(tz_name)
            except ZoneInfoNotFoundError:
                tz_name = "UTC"
                local_tz = UTC

            eta_local = eta_utc.astimezone(local_tz)
            samples.append(
                CheckpointSample(
                    sequence_index=cp.sequence_index,
                    distance_from_origin_miles=cp.distance_from_origin_miles,
                    segment_miles=cp.segment_miles,
                    coordinate=cp.coordinate,
                    eta_utc=eta_utc,
                    eta_local_iso=eta_local.isoformat(),
                    timezone_name=tz_name,
                )
            )

        return samples
