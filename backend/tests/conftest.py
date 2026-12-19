"""Shared pytest fixtures for unit, integration, and API tests."""

from __future__ import annotations

import pytest
from django.core.cache import cache

from services.resilience.circuit_breaker import circuit_breaker_registry


@pytest.fixture(autouse=True)
def _reset_cache_and_breakers() -> None:
    cache.clear()
    for name in list(circuit_breaker_registry.snapshot().keys()):
        circuit_breaker_registry.get(name).reset()
