"""Pure domain Checkpoint Engine sampling points every 10 / 25 / 50 (or custom) miles."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from domain.entities import Coordinate
from domain.exceptions import DomainValidationError

EARTH_RADIUS_MILES = 3958.7613
ALLOWED_STANDARD_INTERVALS = (10, 25, 50)


def haversine_miles(a: Coordinate, b: Coordinate) -> float:
    """Compute great-circle distance in statute miles between two WGS84 coordinates."""
    lat1 = math.radians(a.lat)
    lon1 = math.radians(a.lon)
    lat2 = math.radians(b.lat)
    lon2 = math.radians(b.lon)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    sin_dlat = math.sin(dlat / 2.0)
    sin_dlon = math.sin(dlon / 2.0)
    h = sin_dlat * sin_dlat + math.cos(lat1) * math.cos(lat2) * sin_dlon * sin_dlon
    c = 2.0 * math.atan2(math.sqrt(h), math.sqrt(max(0.0, 1.0 - h)))
    return EARTH_RADIUS_MILES * c


def interpolate_coordinate(a: Coordinate, b: Coordinate, fraction: float) -> Coordinate:
    """Linearly interpolate between two coordinates with clamped [0, 1] fraction."""
    t = max(0.0, min(1.0, fraction))
    lat = a.lat + (b.lat - a.lat) * t
    lon = a.lon + (b.lon - a.lon) * t
    return Coordinate(lat=round(lat, 6), lon=round(lon, 6))


@dataclass(frozen=True, slots=True)
class RawCheckpointPosition:
    """Spatial position of a checkpoint before ETA resolution."""

    sequence_index: int
    distance_from_origin_miles: float
    segment_miles: float
    coordinate: Coordinate


class CheckpointEngine:
    """Generates uniformly spaced checkpoints along a route polyline."""

    def generate_checkpoints(
        self,
        geometry: Sequence[Coordinate],
        interval_miles: int = 25,
        total_distance_miles: float | None = None,
    ) -> list[RawCheckpointPosition]:
        """
        Sample checkpoints at every `interval_miles` (e.g., 10, 25, 50 miles) along `geometry`.
        Always includes origin (mile 0) and destination (total distance).
        """
        if len(geometry) < 2:
            raise DomainValidationError("Route geometry must contain at least 2 coordinates.")
        if interval_miles < 1 or interval_miles > 250:
            raise DomainValidationError("Checkpoint interval must be between 1 and 250 miles.")

        cumulative_distances: list[float] = [0.0]
        for idx in range(1, len(geometry)):
            seg = haversine_miles(geometry[idx - 1], geometry[idx])
            cumulative_distances.append(cumulative_distances[-1] + seg)

        polyline_length = cumulative_distances[-1]
        if polyline_length <= 0.0:
            return [
                RawCheckpointPosition(
                    sequence_index=0,
                    distance_from_origin_miles=0.0,
                    segment_miles=0.0,
                    coordinate=geometry[0],
                )
            ]

        effective_total = (
            total_distance_miles if total_distance_miles and total_distance_miles > 0 else polyline_length
        )
        scale_factor = polyline_length / effective_total

        targets_miles: list[float] = [0.0]
        cursor = float(interval_miles)
        while cursor < effective_total:
            targets_miles.append(round(cursor, 3))
            cursor += float(interval_miles)
        if abs(effective_total - targets_miles[-1]) > 0.05:
            targets_miles.append(round(effective_total, 3))

        checkpoints: list[RawCheckpointPosition] = []
        seg_idx = 0
        previous_mile = 0.0

        for seq_idx, target_mile in enumerate(targets_miles):
            polyline_target = min(target_mile * scale_factor, polyline_length)
            while (
                seg_idx < len(cumulative_distances) - 2
                and cumulative_distances[seg_idx + 1] < polyline_target
            ):
                seg_idx += 1

            seg_start_dist = cumulative_distances[seg_idx]
            seg_end_dist = cumulative_distances[seg_idx + 1]
            seg_len = seg_end_dist - seg_start_dist
            fraction = 0.0 if seg_len <= 1e-9 else (polyline_target - seg_start_dist) / seg_len
            coord = interpolate_coordinate(geometry[seg_idx], geometry[seg_idx + 1], fraction)

            segment_miles = round(max(0.0, target_mile - previous_mile), 3)
            previous_mile = target_mile

            checkpoints.append(
                RawCheckpointPosition(
                    sequence_index=seq_idx,
                    distance_from_origin_miles=round(target_mile, 2),
                    segment_miles=segment_miles,
                    coordinate=coord,
                )
            )

        return checkpoints
