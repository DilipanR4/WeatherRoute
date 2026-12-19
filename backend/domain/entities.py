"""Core domain entities and value objects for routing, weather, risk, and recommendations."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from domain.exceptions import DomainValidationError


class RiskLevel(str, Enum):
    """Discrete safety risk classifications for truck routing."""

    LOW = "Low"
    MODERATE = "Moderate"
    HIGH = "High"
    SEVERE = "Severe"
    NO_TRAVEL = "No Travel"

    @property
    def severity_rank(self) -> int:
        return {
            RiskLevel.LOW: 0,
            RiskLevel.MODERATE: 1,
            RiskLevel.HIGH: 2,
            RiskLevel.SEVERE: 3,
            RiskLevel.NO_TRAVEL: 4,
        }[self]

    @property
    def color_hex(self) -> str:
        return {
            RiskLevel.LOW: "#16A34A",
            RiskLevel.MODERATE: "#EAB308",
            RiskLevel.HIGH: "#F97316",
            RiskLevel.SEVERE: "#DC2626",
            RiskLevel.NO_TRAVEL: "#7F1D1D",
        }[self]


class UserRole(str, Enum):
    """Role-based access control roles."""

    DRIVER = "Driver"
    DISPATCHER = "Dispatcher"
    ADMIN = "Admin"


@dataclass(frozen=True, slots=True)
class Coordinate:
    """Geographic WGS84 coordinate value object."""

    lat: float
    lon: float

    def __post_init__(self) -> None:
        if not (-90.0 <= self.lat <= 90.0):
            raise DomainValidationError(f"Latitude {self.lat} must be between -90 and 90.")
        if not (-180.0 <= self.lon <= 180.0):
            raise DomainValidationError(f"Longitude {self.lon} must be between -180 and 180.")


@dataclass(frozen=True, slots=True)
class GeocodedLocation:
    """Resolved geographic location with formatted label."""

    query: str
    display_name: str
    coordinate: Coordinate
    timezone_name: str = "UTC"


@dataclass(frozen=True, slots=True)
class RawRouteData:
    """Provider-agnostic route returned by RoutingService."""

    provider: str
    provider_route_id: str
    name: str
    summary: str
    distance_miles: float
    duration_seconds: int
    traffic_duration_seconds: int
    geometry: tuple[Coordinate, ...]


@dataclass(frozen=True, slots=True)
class CheckpointSample:
    """A sampled point along a route before or after ETA calculation."""

    sequence_index: int
    distance_from_origin_miles: float
    segment_miles: float
    coordinate: Coordinate
    eta_utc: datetime
    eta_local_iso: str
    timezone_name: str


@dataclass(frozen=True, slots=True)
class WeatherForecastPoint:
    """Weather forecast values for a specific coordinate and target timestamp."""

    coordinate: Coordinate
    forecast_time_utc: datetime
    temperature_f: float
    wind_speed_mph: float
    wind_gust_mph: float
    rain_in_hr: float
    snow_in_hr: float
    visibility_miles: float
    humidity_pct: float
    condition_code: str
    condition_label: str
    provider: str


@dataclass(frozen=True, slots=True)
class RiskAssessment:
    """Deterministic risk evaluation for a checkpoint and truck load weight."""

    risk_level: RiskLevel
    risk_score: float
    color_hex: str
    wind_risk: RiskLevel
    rain_risk: RiskLevel
    snow_risk: RiskLevel
    load_rule_triggered: str | None
    reasons: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class EvaluatedCheckpoint:
    """Combined checkpoint with weather forecast and risk assessment."""

    checkpoint: CheckpointSample
    weather: WeatherForecastPoint
    risk: RiskAssessment


@dataclass(frozen=True, slots=True)
class EvaluatedRoute:
    """Complete route with risk metrics and evaluated checkpoints."""

    route_id: str
    route_index: int
    name: str
    summary: str
    provider: str
    distance_miles: float
    duration_seconds: int
    traffic_duration_seconds: int
    geometry: tuple[Coordinate, ...]
    checkpoints: tuple[EvaluatedCheckpoint, ...]
    low_miles: float
    moderate_miles: float
    high_miles: float
    severe_miles: float
    no_travel_miles: float
    average_risk_score: float
    max_risk_level: RiskLevel
    max_risk_color: str


@dataclass(frozen=True, slots=True)
class RouteComparisonEntry:
    """Ranked route entry produced by the RecommendationEngine."""

    rank: int
    route: EvaluatedRoute
    is_recommended: bool


@dataclass(frozen=True, slots=True)
class RecommendationResult:
    """Final recommendation output explaining route selection."""

    recommended_route_id: str
    ranked_routes: tuple[RouteComparisonEntry, ...]
    explanation: str
    has_no_travel_warning: bool
    load_weight_lbs: float


@dataclass(frozen=True, slots=True)
class HeatmapCell:
    """Single spatial-temporal weather intensity point for map heatmap rendering."""

    lat: float
    lon: float
    intensity: float
    wind_speed_mph: float
    rain_in_hr: float
    snow_in_hr: float
    temperature_f: float
    risk_level: RiskLevel
    timestamp_utc: datetime
