"""Exhaustive unit tests for the RiskEngine domain rules."""

import pytest

from domain.entities import RiskLevel
from domain.exceptions import DomainValidationError
from domain.rules.risk_engine import RiskEngine


@pytest.fixture
def engine() -> RiskEngine:
    return RiskEngine()


@pytest.mark.parametrize(
    ("wind_mph", "expected_level"),
    [
        (0.0, RiskLevel.LOW),
        (24.9, RiskLevel.LOW),
        (25.0, RiskLevel.MODERATE),
        (34.9, RiskLevel.MODERATE),
        (35.0, RiskLevel.HIGH),
        (44.9, RiskLevel.HIGH),
        (45.0, RiskLevel.SEVERE),
        (54.9, RiskLevel.SEVERE),
        (55.0, RiskLevel.NO_TRAVEL),
        (72.0, RiskLevel.NO_TRAVEL),
    ],
)
def test_wind_thresholds(engine: RiskEngine, wind_mph: float, expected_level: RiskLevel) -> None:
    res = engine.evaluate(wind_speed_mph=wind_mph, rain_in_hr=0.0, snow_in_hr=0.0, load_weight_lbs=20_000)
    assert res.wind_risk == expected_level
    assert res.risk_level == expected_level
    assert res.color_hex == expected_level.color_hex


@pytest.mark.parametrize(
    ("rain_in", "expected_level"),
    [
        (0.0, RiskLevel.LOW),
        (0.09, RiskLevel.LOW),
        (0.10, RiskLevel.MODERATE),
        (0.24, RiskLevel.MODERATE),
        (0.25, RiskLevel.HIGH),
        (0.49, RiskLevel.HIGH),
        (0.50, RiskLevel.SEVERE),
        (1.00, RiskLevel.SEVERE),
        (1.01, RiskLevel.NO_TRAVEL),
    ],
)
def test_rain_thresholds(engine: RiskEngine, rain_in: float, expected_level: RiskLevel) -> None:
    res = engine.evaluate(wind_speed_mph=5.0, rain_in_hr=rain_in, snow_in_hr=0.0, load_weight_lbs=20_000)
    assert res.rain_risk == expected_level
    assert res.risk_level == expected_level


@pytest.mark.parametrize(
    ("snow_in", "expected_level"),
    [
        (0.0, RiskLevel.LOW),
        (0.49, RiskLevel.LOW),
        (0.50, RiskLevel.MODERATE),
        (0.99, RiskLevel.MODERATE),
        (1.00, RiskLevel.HIGH),
        (1.99, RiskLevel.HIGH),
        (2.00, RiskLevel.SEVERE),
        (3.00, RiskLevel.SEVERE),
        (3.01, RiskLevel.NO_TRAVEL),
    ],
)
def test_snow_thresholds(engine: RiskEngine, snow_in: float, expected_level: RiskLevel) -> None:
    res = engine.evaluate(wind_speed_mph=5.0, rain_in_hr=0.0, snow_in_hr=snow_in, load_weight_lbs=20_000)
    assert res.snow_risk == expected_level
    assert res.risk_level == expected_level


def test_load_rules_elevate_risk_properly(engine: RiskEngine) -> None:
    # 35-44 mph with load <= 40,000 -> stays High
    r1 = engine.evaluate(wind_speed_mph=40.0, rain_in_hr=0.0, snow_in_hr=0.0, load_weight_lbs=40_000)
    assert r1.risk_level == RiskLevel.HIGH
    assert r1.load_rule_triggered is None

    # 35-44 mph with load > 40,000 -> elevated to Severe
    r2 = engine.evaluate(wind_speed_mph=40.0, rain_in_hr=0.0, snow_in_hr=0.0, load_weight_lbs=40_001)
    assert r2.risk_level == RiskLevel.SEVERE
    assert r2.load_rule_triggered is not None

    # 45-54 mph with load <= 30,000 -> stays Severe
    r3 = engine.evaluate(wind_speed_mph=48.0, rain_in_hr=0.0, snow_in_hr=0.0, load_weight_lbs=30_000)
    assert r3.risk_level == RiskLevel.SEVERE

    # 45-54 mph with load > 30,000 -> elevated to No Travel
    r4 = engine.evaluate(wind_speed_mph=48.0, rain_in_hr=0.0, snow_in_hr=0.0, load_weight_lbs=30_500)
    assert r4.risk_level == RiskLevel.NO_TRAVEL
    assert r4.load_rule_triggered is not None

    # 55+ mph -> Always No Travel regardless of empty load
    r5 = engine.evaluate(wind_speed_mph=55.0, rain_in_hr=0.0, snow_in_hr=0.0, load_weight_lbs=0)
    assert r5.risk_level == RiskLevel.NO_TRAVEL
    assert r5.load_rule_triggered is not None


def test_invalid_risk_inputs_raise_validation_error(engine: RiskEngine) -> None:
    with pytest.raises(DomainValidationError):
        engine.evaluate(wind_speed_mph=-1, rain_in_hr=0, snow_in_hr=0, load_weight_lbs=10_000)
    with pytest.raises(DomainValidationError):
        engine.evaluate(wind_speed_mph=10, rain_in_hr=-0.1, snow_in_hr=0, load_weight_lbs=10_000)
    with pytest.raises(DomainValidationError):
        engine.evaluate(wind_speed_mph=10, rain_in_hr=0, snow_in_hr=-0.1, load_weight_lbs=10_000)
    with pytest.raises(DomainValidationError):
        engine.evaluate(wind_speed_mph=10, rain_in_hr=0, snow_in_hr=0, load_weight_lbs=200_000)


def test_black_ice_visibility_and_light_trailer_rules(engine: RiskEngine) -> None:
    # Freezing rain triggers Black Ice risk
    ice = engine.evaluate(
        wind_speed_mph=10.0,
        rain_in_hr=0.05,
        snow_in_hr=0.0,
        load_weight_lbs=25_000,
        temperature_f=30.0,
    )
    assert ice.risk_level == RiskLevel.HIGH
    assert any("Black Ice" in r for r in ice.reasons)

    # Dense fog / whiteout triggers No Travel
    fog = engine.evaluate(
        wind_speed_mph=5.0,
        rain_in_hr=0.0,
        snow_in_hr=0.0,
        load_weight_lbs=25_000,
        visibility_miles=0.15,
    )
    assert fog.risk_level == RiskLevel.NO_TRAVEL
    assert any("Whiteout" in r for r in fog.reasons)

    # Light/empty high-profile trailer in 40 mph wind -> Severe rollover risk
    light = engine.evaluate(
        wind_speed_mph=40.0,
        rain_in_hr=0.0,
        snow_in_hr=0.0,
        load_weight_lbs=10_000,
    )
    assert light.risk_level == RiskLevel.SEVERE
    assert light.load_rule_triggered is not None
    assert "Light/Empty Trailer" in light.load_rule_triggered
