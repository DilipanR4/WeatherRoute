"""Pure domain Recommendation Engine ranking alternative routes by safety first."""

from __future__ import annotations

from collections.abc import Sequence

from domain.entities import (
    EvaluatedRoute,
    RecommendationResult,
    RiskLevel,
    RouteComparisonEntry,
)
from domain.exceptions import DomainValidationError


class RecommendationEngine:
    """
    Ranks routes using strict safety-first criteria:
      1. Fewest Severe Miles (with No Travel miles always ranked strictly worse than travelable routes)
      2. Fewest High Miles
      3. Lowest Average Risk
      4. Shortest Travel Time
    """

    @staticmethod
    def _sort_key(route: EvaluatedRoute) -> tuple[float, float, float, float, int]:
        effective_time = (
            route.traffic_duration_seconds
            if route.traffic_duration_seconds > 0
            else route.duration_seconds
        )
        return (
            round(route.no_travel_miles, 4),
            round(route.severe_miles, 4),
            round(route.high_miles, 4),
            round(route.average_risk_score, 4),
            effective_time,
        )

    @staticmethod
    def _format_duration(seconds: int) -> str:
        hours, rem = divmod(max(0, seconds), 3600)
        minutes = rem // 60
        return f"{hours}h {minutes}m"

    def recommend(
        self,
        routes: Sequence[EvaluatedRoute],
        load_weight_lbs: float,
    ) -> RecommendationResult:
        if not routes:
            raise DomainValidationError("At least one evaluated route is required to recommend.")

        sorted_routes = sorted(routes, key=self._sort_key)
        ranked = tuple(
            RouteComparisonEntry(
                rank=idx + 1,
                route=route,
                is_recommended=(idx == 0),
            )
            for idx, route in enumerate(sorted_routes)
        )

        best = sorted_routes[0]
        all_no_travel = all(r.no_travel_miles > 0 or r.max_risk_level == RiskLevel.NO_TRAVEL for r in sorted_routes)
        has_no_travel_warning = best.no_travel_miles > 0 or best.max_risk_level == RiskLevel.NO_TRAVEL

        best_time = (
            best.traffic_duration_seconds
            if best.traffic_duration_seconds > 0
            else best.duration_seconds
        )

        explanation_parts: list[str] = []
        if all_no_travel:
            explanation_parts.append(
                "WARNING: All candidate routes encounter 'No Travel' weather or load-restriction "
                f"conditions for a {load_weight_lbs:,.0f} lb load. Dispatchers should delay departure "
                f"or reroute. '{best.name}' is ranked #1 as the least hazardous option"
            )
        elif has_no_travel_warning:
            explanation_parts.append(
                f"WARNING: Recommended route '{best.name}' still contains {best.no_travel_miles:.1f} "
                "'No Travel' miles — delay departure if possible."
            )
        else:
            explanation_parts.append(
                f"Recommended '{best.name}' for a {load_weight_lbs:,.0f} lb load"
            )

        explanation_parts.append(
            f"with {best.severe_miles:.1f} severe miles, {best.high_miles:.1f} high-risk miles, "
            f"an average risk score of {best.average_risk_score:.1f}/100 ({best.max_risk_level.value} peak), "
            f"and an estimated travel time of {self._format_duration(best_time)} across "
            f"{best.distance_miles:.1f} miles."
        )

        if len(sorted_routes) > 1:
            runner_up = sorted_routes[1]
            runner_time = (
                runner_up.traffic_duration_seconds
                if runner_up.traffic_duration_seconds > 0
                else runner_up.duration_seconds
            )
            comparison_reason = self._explain_difference(best, runner_up, best_time, runner_time)
            explanation_parts.append(comparison_reason)

        return RecommendationResult(
            recommended_route_id=best.route_id,
            ranked_routes=ranked,
            explanation=" ".join(explanation_parts),
            has_no_travel_warning=has_no_travel_warning,
            load_weight_lbs=load_weight_lbs,
        )

    def _explain_difference(
        self,
        best: EvaluatedRoute,
        other: EvaluatedRoute,
        best_time: int,
        other_time: int,
    ) -> str:
        if best.no_travel_miles < other.no_travel_miles:
            return (
                f"Outranks '{other.name}' which has {other.no_travel_miles:.1f} 'No Travel' miles."
            )
        if best.severe_miles < other.severe_miles:
            return (
                f"Preferred over '{other.name}' due to fewer severe-risk miles "
                f"({best.severe_miles:.1f} mi vs {other.severe_miles:.1f} mi)."
            )
        if best.high_miles < other.high_miles:
            return (
                f"Preferred over '{other.name}' (tied on severe miles) due to fewer high-risk miles "
                f"({best.high_miles:.1f} mi vs {other.high_miles:.1f} mi)."
            )
        if best.average_risk_score < other.average_risk_score:
            return (
                f"Preferred over '{other.name}' due to lower average risk score "
                f"({best.average_risk_score:.1f} vs {other.average_risk_score:.1f})."
            )
        return (
            f"Preferred over '{other.name}' due to shorter travel time "
            f"({self._format_duration(best_time)} vs {self._format_duration(other_time)})."
        )
