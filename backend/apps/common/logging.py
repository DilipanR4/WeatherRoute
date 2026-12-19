"""Correlation ID context management for structured JSON logging."""

from __future__ import annotations

import contextvars
import logging

_correlation_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar(
    "correlation_id", default="-"
)


def set_correlation_id(correlation_id: str) -> contextvars.Token[str]:
    return _correlation_id_ctx.set(correlation_id)


def get_correlation_id() -> str:
    return _correlation_id_ctx.get()


def reset_correlation_id(token: contextvars.Token[str]) -> None:
    _correlation_id_ctx.reset(token)


class CorrelationIdFilter(logging.Filter):
    """Injects the active request correlation ID into every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = get_correlation_id()
        return True
