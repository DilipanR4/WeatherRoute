"""Security headers, correlation ID tracing, and structured request logging middleware."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

from apps.common.logging import reset_correlation_id, set_correlation_id
from apps.common.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL

logger = logging.getLogger("apps.common.http")


def _normalize_path_group(path: str) -> str:
    if path.startswith("/api/v1/routes") or path.startswith("/routes"):
        return "/routes"
    if path.startswith("/api/v1/route/") or path.startswith("/route/"):
        return "/route/{id}"
    if path.startswith("/api/v1/weather") or path.startswith("/weather"):
        return "/weather"
    if path.startswith("/api/v1/recommendation") or path.startswith("/recommendation"):
        return "/recommendation"
    if path.startswith("/api/v1/auth") or path.startswith("/auth") or path.startswith("/refresh-token"):
        return "/auth"
    if path.startswith("/health"):
        return "/health"
    if path.startswith("/metrics"):
        return "/metrics"
    return "/other"


class CorrelationIdMiddleware:
    """Propagates or generates X-Correlation-ID on every request and response."""

    HEADER = "HTTP_X_CORRELATION_ID"

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        incoming = request.META.get(self.HEADER, "").strip()
        correlation_id = incoming[:64] if incoming else str(uuid.uuid4())
        request.correlation_id = correlation_id  # type: ignore[attr-defined]
        token = set_correlation_id(correlation_id)
        try:
            response = self.get_response(request)
        finally:
            reset_correlation_id(token)
        response["X-Correlation-ID"] = correlation_id
        return response


class RequestLoggingMiddleware:
    """Records structured request telemetry and Prometheus HTTP metrics."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        started = time.perf_counter()
        response = self.get_response(request)
        elapsed = time.perf_counter() - started
        path_group = _normalize_path_group(request.path)

        HTTP_REQUESTS_TOTAL.labels(
            method=request.method,
            path_group=path_group,
            status_code=str(response.status_code),
        ).inc()
        HTTP_REQUEST_DURATION_SECONDS.labels(
            method=request.method,
            path_group=path_group,
        ).observe(elapsed)

        if not request.path.startswith("/health") and not request.path.startswith("/metrics"):
            logger.info(
                "http_request",
                extra={
                    "method": request.method,
                    "path": request.path,
                    "status_code": response.status_code,
                    "duration_ms": round(elapsed * 1000, 2),
                    "user_id": str(getattr(getattr(request, "user", None), "id", "anonymous")),
                },
            )
        return response


class SecurityHeadersMiddleware:
    """Applies OWASP defensive response headers including CSP."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("X-Frame-Options", "DENY")
        response.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.setdefault("Permissions-Policy", "geolocation=(self), microphone=(), camera=()")
        # Allow Swagger UI CDN scripts/styles on /api/docs/ while enforcing strict API CSP elsewhere
        if request.path.startswith("/api/docs") or request.path.startswith("/api/redoc"):
            response.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https:;",
            )
        else:
            response.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'; base-uri 'self';",
            )
        return response
