"""Maps domain and framework exceptions to standardized JSON error responses."""

from __future__ import annotations

from typing import Any

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from apps.common.logging import get_correlation_id
from domain.exceptions import (
    AuthorizationError,
    CircuitBreakerOpenError,
    DomainValidationError,
    EntityNotFoundError,
    ExternalProviderError,
    IdempotencyConflictError,
)


def custom_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    response = exception_handler(exc, context)
    correlation_id = get_correlation_id()

    if response is not None:
        return Response(
            {
                "error": {
                    "code": getattr(exc, "default_code", "api_error"),
                    "message": "Request could not be processed.",
                    "details": response.data,
                    "correlation_id": correlation_id,
                }
            },
            status=response.status_code,
        )

    mapping: list[tuple[type[Exception], int]] = [
        (DomainValidationError, status.HTTP_400_BAD_REQUEST),
        (AuthorizationError, status.HTTP_403_FORBIDDEN),
        (EntityNotFoundError, status.HTTP_404_NOT_FOUND),
        (IdempotencyConflictError, status.HTTP_409_CONFLICT),
        (CircuitBreakerOpenError, status.HTTP_503_SERVICE_UNAVAILABLE),
        (ExternalProviderError, status.HTTP_502_BAD_GATEWAY),
    ]
    for exc_type, http_status in mapping:
        if isinstance(exc, exc_type):
            return Response(
                {
                    "error": {
                        "code": getattr(exc, "code", "error"),
                        "message": str(exc),
                        "correlation_id": correlation_id,
                    }
                },
                status=http_status,
            )

    return None
