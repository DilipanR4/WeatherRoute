"""Prometheus metrics instrumentation for observability."""

from __future__ import annotations

from prometheus_client import Counter, Histogram

HTTP_REQUESTS_TOTAL = Counter(
    "wtr_http_requests_total",
    "Total HTTP requests processed",
    ["method", "path_group", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "wtr_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path_group"],
)

ROUTE_PLANS_TOTAL = Counter(
    "wtr_route_plans_total",
    "Total route plans computed",
    ["max_risk_level", "has_no_travel_warning"],
)
