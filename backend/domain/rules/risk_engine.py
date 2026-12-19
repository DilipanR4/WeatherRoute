"""Pure domain Risk Engine implementing wind, rain, snow, and truck load rules."""

from __future__ import annotations

from dataclasses import dataclass

from domain.entities import RiskAssessment, RiskLevel
from domain.exceptions import DomainValidationError


@dataclass(frozen=True, slots=True)
class RiskEvaluationInput:
    """Validated weather and truck load parameters for risk evaluation."""

    wind_speed_mph: float
    rain_in_hr: float
    snow_in_hr: float
    load_weight_lbs: float

    def __post_init__(self) -> None:
        if self.wind_speed_mph < 0:
            raise DomainValidationError("Wind speed cannot be negative.")
        if self.rain_in_hr < 0:
            raise DomainValidationError("Rain rate cannot be negative.")
        if self.snow_in_hr < 0:
            raise DomainValidationError("Snow rate cannot be negative.")
        if self.load_weight_lbs < 0 or self.load_weight_lbs > 160_000:
            raise DomainValidationError(
                "Truck load weight must be between 0 and 160,000 lbs."
            )


class RiskEngine:
    """
    Deterministic Risk Engine implementing exact weather and load safety rules:

    Wind (mph):
      < 25       -> Low
      25 - 34    -> Moderate  (25 <= wind < 35)
      35 - 44    -> High      (35 <= wind < 45)
      45 - 54    -> Severe    (45 <= wind < 55)
      55+        -> No Travel (wind >= 55)

    Rain (in/hr):
      < 0.10     -> Low
      0.10 - 0.25 -> Moderate (0.10 <= rain < 0.25)
      0.25 - 0.50 -> High     (0.25 <= rain < 0.50)
      0.50 - 1.0  -> Severe   (0.50 <= rain <= 1.0)
      > 1.0       -> No Travel

    Snow (in/hr):
      < 0.5      -> Low
      0.5 - 1.0  -> Moderate (0.5 <= snow < 1.0)
      1.0 - 2.0  -> High     (1.0 <= snow < 2.0)
      2.0 - 3.0  -> Severe   (2.0 <= snow <= 3.0)
      > 3.0      -> No Travel

    Load Rules (lbs):
      55+ mph wind                  -> Always No Travel
      45 - 54 mph wind & load > 30k -> No Travel
      35 - 44 mph wind & load > 40k -> Severe
    """

    @staticmethod
    def classify_wind(wind_speed_mph: float) -> RiskLevel:
        if wind_speed_mph < 25.0:
            return RiskLevel.LOW
        if wind_speed_mph < 35.0:
            return RiskLevel.MODERATE
        if wind_speed_mph < 45.0:
            return RiskLevel.HIGH
        if wind_speed_mph < 55.0:
            return RiskLevel.SEVERE
        return RiskLevel.NO_TRAVEL

    @staticmethod
    def classify_rain(rain_in_hr: float) -> RiskLevel:
        if rain_in_hr < 0.10:
            return RiskLevel.LOW
        if rain_in_hr < 0.25:
            return RiskLevel.MODERATE
        if rain_in_hr < 0.50:
            return RiskLevel.HIGH
        if rain_in_hr <= 1.0:
            return RiskLevel.SEVERE
        return RiskLevel.NO_TRAVEL

    @staticmethod
    def classify_snow(snow_in_hr: float) -> RiskLevel:
        if snow_in_hr < 0.5:
            return RiskLevel.LOW
        if snow_in_hr < 1.0:
            return RiskLevel.MODERATE
        if snow_in_hr < 2.0:
            return RiskLevel.HIGH
        if snow_in_hr <= 3.0:
            return RiskLevel.SEVERE
        return RiskLevel.NO_TRAVEL

    @staticmethod
    def _tier_score(
        level: RiskLevel,
        wind_mph: float,
        rain_in_hr: float,
        snow_in_hr: float,
    ) -> float:
        """Compute continuous 0-100 risk score monotonic with RiskLevel."""
        wind_norm = min(wind_mph / 60.0, 1.0)
        rain_norm = min(rain_in_hr / 1.25, 1.0)
        snow_norm = min(snow_in_hr / 3.5, 1.0)
        intensity = max(wind_norm, rain_norm, snow_norm)

        bounds = {
            RiskLevel.LOW: (0.0, 24.0),
            RiskLevel.MODERATE: (25.0, 49.0),
            RiskLevel.HIGH: (50.0, 74.0),
            RiskLevel.SEVERE: (75.0, 94.0),
            RiskLevel.NO_TRAVEL: (95.0, 100.0),
        }
        low, high = bounds[level]
        return round(low + (high - low) * intensity, 2)

    def evaluate(
        self,
        wind_speed_mph: float,
        rain_in_hr: float,
        snow_in_hr: float,
        load_weight_lbs: float,
        *,
        temperature_f: float | None = None,
        visibility_miles: float | None = None,
        wind_gust_mph: float | None = None,
        humidity_pct: float | None = None,
        condition_code: str | None = None,
        active_alert: str | None = None,
    ) -> RiskAssessment:
        """Evaluate combined weather and load risk returning level, score, color, and reasons."""
        validated = RiskEvaluationInput(
            wind_speed_mph=wind_speed_mph,
            rain_in_hr=rain_in_hr,
            snow_in_hr=snow_in_hr,
            load_weight_lbs=load_weight_lbs,
        )

        wind_risk = self.classify_wind(validated.wind_speed_mph)
        rain_risk = self.classify_rain(validated.rain_in_hr)
        snow_risk = self.classify_snow(validated.snow_in_hr)

        overall_risk = max(
            (wind_risk, rain_risk, snow_risk),
            key=lambda level: level.severity_rank,
        )

        reasons: list[str] = []
        if wind_risk != RiskLevel.LOW:
            reasons.append(f"Wind {validated.wind_speed_mph:.1f} mph ({wind_risk.value})")
        if rain_risk != RiskLevel.LOW:
            reasons.append(f"Rain {validated.rain_in_hr:.2f} in/hr ({rain_risk.value})")
        if snow_risk != RiskLevel.LOW:
            reasons.append(f"Snow {validated.snow_in_hr:.2f} in/hr ({snow_risk.value})")

        # High wind gusts rule (> 35 mph)
        if wind_gust_mph is not None and wind_gust_mph > 35.0:
            gust_level = (
                RiskLevel.SEVERE
                if wind_gust_mph >= 55.0
                else RiskLevel.HIGH
                if wind_gust_mph > 45.0
                else RiskLevel.MODERATE
            )
            if gust_level.severity_rank > overall_risk.severity_rank:
                overall_risk = gust_level
            reasons.append(f"Wind Gusts {wind_gust_mph:.1f} mph ({gust_level.value})")

        # Freezing moisture / Black ice rule (<= 34°F with precip or high humidity)
        has_moisture = (
            validated.rain_in_hr > 0.0
            or validated.snow_in_hr > 0.0
            or (humidity_pct is not None and humidity_pct >= 85.0)
        )
        if temperature_f is not None and temperature_f <= 34.0 and has_moisture:
            ice_level = RiskLevel.SEVERE if validated.rain_in_hr >= 0.25 else RiskLevel.HIGH
            if ice_level.severity_rank > overall_risk.severity_rank:
                overall_risk = ice_level
            reasons.append(
                f"Black Ice / Freezing Moisture Risk at {temperature_f:.1f}°F"
            )

        # Dense fog / low visibility rule (< 0.5 mi dense fog, < 0.25 mi whiteout)
        if visibility_miles is not None:
            if visibility_miles < 0.25:
                overall_risk = RiskLevel.NO_TRAVEL
                reasons.append(
                    f"Whiteout / Dense Fog: Visibility {visibility_miles:.2f} mi (<0.25 mi)"
                )
            elif visibility_miles < 0.5:
                if RiskLevel.HIGH.severity_rank > overall_risk.severity_rank:
                    overall_risk = RiskLevel.HIGH
                reasons.append(
                    f"Dense Fog: Visibility {visibility_miles:.2f} mi (<0.5 mi)"
                )
            elif visibility_miles < 1.0:
                if RiskLevel.MODERATE.severity_rank > overall_risk.severity_rank:
                    overall_risk = RiskLevel.MODERATE
                reasons.append(
                    f"Low Visibility: {visibility_miles:.2f} mi (<1.0 mi)"
                )

        # Severe WMO weather codes (fog, freezing rain, thunderstorm/hail)
        if condition_code in {"56", "57", "66", "67"}:
            if RiskLevel.HIGH.severity_rank > overall_risk.severity_rank:
                overall_risk = RiskLevel.HIGH
            reasons.append("Freezing Rain / Ice Advisory (WMO)")
        elif condition_code in {"95", "96", "99"}:
            if RiskLevel.HIGH.severity_rank > overall_risk.severity_rank:
                overall_risk = RiskLevel.HIGH
            reasons.append("Thunderstorm / Severe Squall Alert (WMO)")
        elif condition_code in {"45", "48"}:
            if RiskLevel.MODERATE.severity_rank > overall_risk.severity_rank:
                overall_risk = RiskLevel.MODERATE
            reasons.append("Fog / Rime Fog Condition (WMO)")

        # Active government weather alert (NWS / IMD)
        if active_alert:
            alert_lower = active_alert.lower()
            alert_level = (
                RiskLevel.SEVERE
                if any(k in alert_lower for k in ("warning", "blizzard", "cyclone", "tornado", "ice"))
                else RiskLevel.HIGH
            )
            if alert_level.severity_rank > overall_risk.severity_rank:
                overall_risk = alert_level
            reasons.append(f"Active Weather Alert: {active_alert}")

        load_rule_triggered: str | None = None

        # Apply Load Rules explicitly
        if validated.wind_speed_mph >= 55.0:
            overall_risk = RiskLevel.NO_TRAVEL
            load_rule_triggered = "55+ mph wind: Always No Travel"
            reasons.append(load_rule_triggered)
        elif 45.0 <= validated.wind_speed_mph < 55.0 and validated.load_weight_lbs > 30_000:
            overall_risk = RiskLevel.NO_TRAVEL
            load_rule_triggered = (
                f"45-54 mph wind with load {validated.load_weight_lbs:,.0f} lbs (>30,000 lbs): "
                "Elevated to No Travel"
            )
            reasons.append(load_rule_triggered)
        elif 35.0 <= validated.wind_speed_mph < 45.0 and validated.load_weight_lbs > 40_000:
            if RiskLevel.SEVERE.severity_rank > overall_risk.severity_rank:
                overall_risk = RiskLevel.SEVERE
            load_rule_triggered = (
                f"35-44 mph wind with load {validated.load_weight_lbs:,.0f} lbs (>40,000 lbs): "
                "Elevated to Severe"
            )
            reasons.append(load_rule_triggered)
        elif (
            0.0 < validated.load_weight_lbs < 15_000.0
            and 38.0 <= validated.wind_speed_mph < 55.0
        ):
            if RiskLevel.SEVERE.severity_rank > overall_risk.severity_rank:
                overall_risk = RiskLevel.SEVERE
            load_rule_triggered = (
                f"Light/Empty Trailer ({validated.load_weight_lbs:,.0f} lbs <15,000 lbs) "
                f"in {validated.wind_speed_mph:.1f} mph wind: Elevated rollover risk"
            )
            reasons.append(load_rule_triggered)

        if not reasons:
            reasons.append("Clear/favorable conditions across wind, rain, snow, and load weight.")

        score = self._tier_score(
            overall_risk,
            validated.wind_speed_mph,
            validated.rain_in_hr,
            validated.snow_in_hr,
        )

        return RiskAssessment(
            risk_level=overall_risk,
            risk_score=score,
            color_hex=overall_risk.color_hex,
            wind_risk=wind_risk,
            rain_risk=rain_risk,
            snow_risk=snow_risk,
            load_rule_triggered=load_rule_triggered,
            reasons=tuple(reasons),
        )
