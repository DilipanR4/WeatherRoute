"""Unit tests for CheckpointEngine, ETAEngine, and RecommendationEngine."""

from datetime import UTC, datetime

import pytest

from domain.entities import Coordinate, EvaluatedRoute, RiskLevel
from domain.exceptions import DomainValidationError
from domain.interfaces import TimezoneResolver
from domain.rules.checkpoint_engine import CheckpointEngine, haversine_miles
from domain.rules.eta_engine import ETAEngine
from domain.rules.recommendation_engine import RecommendationEngine


class StubTimezoneResolver(TimezoneResolver):
    def resolve_timezone(self, coordinate: Coordinate) -> str:
        return "America/Denver" if coordinate.lon < -100 else "America/Chicago"


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_checkpoint_sampling_intervals(interval: int) -> None:
    engine = CheckpointEngine()
    geom = [Coordinate(39.7392, -104.9903), Coordinate(41.1400, -104.8202)]
    dist = haversine_miles(geom[0], geom[1])
    cps = engine.generate_checkpoints(geometry=geom, interval_miles=interval, total_distance_miles=dist)

    assert cps[0].distance_from_origin_miles == 0.0
    assert abs(cps[-1].distance_from_origin_miles - dist) < 0.1
    assert cps[1].distance_from_origin_miles == float(interval)
    assert sum(cp.segment_miles for cp in cps) == pytest.approx(dist, abs=0.2)


def test_checkpoint_engine_validation() -> None:
    engine = CheckpointEngine()
    with pytest.raises(DomainValidationError):
        engine.generate_checkpoints([Coordinate(0, 0)], interval_miles=25)
    with pytest.raises(DomainValidationError):
        engine.generate_checkpoints([Coordinate(0, 0), Coordinate(1, 1)], interval_miles=0)


def test_eta_engine_computes_utc_and_local_timezones() -> None:
    cp_engine = CheckpointEngine()
    eta_engine = ETAEngine(timezone_resolver=StubTimezoneResolver())
    geom = [Coordinate(39.7392, -104.9903), Coordinate(41.1400, -96.0000)]
    cps = cp_engine.generate_checkpoints(geom, interval_miles=50, total_distance_miles=500.0)
    dep = datetime(2026, 12, 17, 14, 0, tzinfo=UTC)

    samples = eta_engine.compute_checkpoint_etas(
        checkpoints=cps,
        departure_time=dep,
        route_distance_miles=500.0,
        duration_seconds=30_000,
        traffic_duration_seconds=32_000,
        expected_speed_mph=50.0,
    )
    assert samples[0].eta_utc == dep
    assert samples[0].timezone_name == "America/Denver"
    assert samples[-1].timezone_name == "America/Chicago"
    assert samples[-1].eta_utc > samples[0].eta_utc


def _make_route(
    route_id: str,
    name: str,
    *,
    no_travel_miles: float = 0.0,
    severe_miles: float = 0.0,
    high_miles: float = 0.0,
    avg_risk: float = 10.0,
    duration_s: int = 7200,
) -> EvaluatedRoute:
    return EvaluatedRoute(
        route_id=route_id,
        route_index=0,
        name=name,
        summary=name,
        provider="osrm",
        distance_miles=120.0,
        duration_seconds=duration_s,
        traffic_duration_seconds=duration_s,
        geometry=(Coordinate(39.7, -104.9), Coordinate(41.1, -104.8)),
        checkpoints=(),
        low_miles=100.0,
        moderate_miles=20.0,
        high_miles=high_miles,
        severe_miles=severe_miles,
        no_travel_miles=no_travel_miles,
        average_risk_score=avg_risk,
        max_risk_level=RiskLevel.NO_TRAVEL if no_travel_miles > 0 else (RiskLevel.SEVERE if severe_miles > 0 else RiskLevel.LOW),
        max_risk_color="#16A34A",
    )


def test_recommendation_engine_sorting_priority() -> None:
    rec_engine = RecommendationEngine()
    # 1. Severe miles beats faster travel time
    r_fast_severe = _make_route("r1", "Fast Severe", severe_miles=15.0, duration_s=5000)
    r_safe_longer = _make_route("r2", "Safe Longer", severe_miles=0.0, high_miles=20.0, duration_s=8000)
    r_safer_high = _make_route("r3", "Safest", severe_miles=0.0, high_miles=5.0, duration_s=9000)

    result = rec_engine.recommend([r_fast_severe, r_safe_longer, r_safer_high], load_weight_lbs=42_000)
    assert result.recommended_route_id == "r3"
    assert [entry.route.route_id for entry in result.ranked_routes] == ["r3", "r2", "r1"]
    assert "fewer high-risk miles" in result.explanation
    assert result.has_no_travel_warning is False


def test_recommendation_engine_tiebreakers_avg_risk_and_duration() -> None:
    rec_engine = RecommendationEngine()
    r_a = _make_route("a", "Route A", avg_risk=18.0, duration_s=5000)
    r_b = _make_route("b", "Route B", avg_risk=12.0, duration_s=6200)
    r_c = _make_route("c", "Route C", avg_risk=12.0, duration_s=5400)

    result = rec_engine.recommend([r_a, r_b, r_c], load_weight_lbs=25_000)
    assert result.recommended_route_id == "c"
    assert "shorter travel time" in result.explanation
