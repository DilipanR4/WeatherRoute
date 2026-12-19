"""Unit tests for SSRF protection, CircuitBreaker, and ResilientHttpClient retries."""

import httpx
import pytest
import respx

from domain.exceptions import CircuitBreakerOpenError, DomainValidationError, ExternalProviderError
from services.resilience.circuit_breaker import CircuitBreaker, CircuitState
from services.resilience.http_client import ResilientHttpClient
from services.resilience.ssrf import validate_outbound_url


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://api.open-meteo.com/v1/forecast",
        "https://localhost/admin",
        "https://127.0.0.1/secret",
        "https://169.254.169.254/latest/meta-data/",
        "https://10.0.0.5/internal",
        "https://evil.attacker.example.com/steal",
        "file:///etc/passwd",
    ],
)
def test_ssrf_blocks_unsafe_urls(bad_url: str) -> None:
    with pytest.raises(DomainValidationError):
        validate_outbound_url(bad_url)


def test_ssrf_allows_whitelisted_https_provider() -> None:
    url = "https://api.open-meteo.com/v1/forecast"
    assert validate_outbound_url(url) == url


def test_circuit_breaker_transitions() -> None:
    breaker = CircuitBreaker("test-provider", failure_threshold=2, recovery_timeout_seconds=1.0)
    assert breaker.state == CircuitState.CLOSED
    breaker.record_failure()
    assert breaker.state == CircuitState.CLOSED
    breaker.record_failure()
    assert breaker.state == CircuitState.OPEN
    with pytest.raises(CircuitBreakerOpenError):
        breaker.before_call()
    breaker.record_success()
    assert breaker.state == CircuitState.CLOSED


@pytest.mark.asyncio
@respx.mock
async def test_resilient_http_client_retries_and_opens_circuit() -> None:
    client = ResilientHttpClient(timeout_seconds=1.0, max_retries=2, failure_threshold=1, recovery_seconds=30.0)
    route = respx.get("https://api.open-meteo.com/v1/forecast").mock(
        return_value=httpx.Response(503, json={"error": "unavailable"})
    )

    with pytest.raises(ExternalProviderError):
        await client.request_json(
            provider="open_meteo_test_breaker",
            method="GET",
            url="https://api.open-meteo.com/v1/forecast",
        )
    assert route.call_count == 2

    with pytest.raises(CircuitBreakerOpenError):
        await client.request_json(
            provider="open_meteo_test_breaker",
            method="GET",
            url="https://api.open-meteo.com/v1/forecast",
        )
