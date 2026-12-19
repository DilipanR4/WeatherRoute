"""Pooled, resilient HTTP client with timeouts, retries, circuit breaking, and SSRF protection."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from domain.exceptions import ExternalProviderError
from services.resilience.circuit_breaker import circuit_breaker_registry
from services.resilience.ssrf import validate_outbound_url

logger = logging.getLogger(__name__)


class ResilientHttpClient:
    """Async HTTP client using connection pooling, exponential backoff retries, and circuit breaker."""

    def __init__(
        self,
        timeout_seconds: float = 8.0,
        max_retries: int = 3,
        failure_threshold: int = 5,
        recovery_seconds: float = 30.0,
        max_connections: int = 100,
        max_keepalive_connections: int = 20,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_retries = max(1, max_retries)
        self.failure_threshold = failure_threshold
        self.recovery_seconds = recovery_seconds
        self._limits = httpx.Limits(
            max_connections=max_connections,
            max_keepalive_connections=max_keepalive_connections,
        )

    def _build_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout_seconds, connect=min(8.0, self.timeout_seconds)),
            limits=self._limits,
            follow_redirects=False,
        )

    async def request_json(
        self,
        *,
        provider: str,
        method: str,
        url: str,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        validate_outbound_url(url)
        breaker = circuit_breaker_registry.get(
            provider,
            failure_threshold=self.failure_threshold,
            recovery_timeout_seconds=self.recovery_seconds,
        )
        breaker.before_call()

        last_exc: Exception | None = None
        request_headers = {"User-Agent": "WeatherAwareTruckRouting/1.0"}
        if headers:
            request_headers.update(headers)

        async with self._build_client() as client:
            for attempt in range(1, self.max_retries + 1):
                try:
                    response = await client.request(
                        method=method.upper(),
                        url=url,
                        params=params,
                        json=json_body,
                        headers=request_headers,
                    )
                    if response.status_code >= 500 or response.status_code == 429:
                        raise httpx.HTTPStatusError(
                            f"Upstream {provider} returned HTTP {response.status_code}",
                            request=response.request,
                            response=response,
                        )
                    if response.status_code >= 400:
                        raise ExternalProviderError(
                            f"Provider '{provider}' rejected request ({response.status_code}): "
                            f"{response.text[:300]}",
                            provider=provider,
                            retryable=False,
                        )
                    breaker.record_success()
                    data = response.json()
                    if isinstance(data, list):
                        return {"items": data}
                    return dict(data)
                except ExternalProviderError as exc:
                    if not exc.retryable:
                        raise
                    last_exc = exc
                except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                    last_exc = exc
                    logger.warning(
                        "External provider call failed",
                        extra={
                            "provider": provider,
                            "attempt": attempt,
                            "max_retries": self.max_retries,
                            "error": str(exc),
                        },
                    )
                    if attempt < self.max_retries:
                        await asyncio.sleep(min(0.25 * (2 ** (attempt - 1)), 2.0))

        breaker.record_failure()
        raise ExternalProviderError(
            f"Provider '{provider}' failed after {self.max_retries} attempts: {last_exc}",
            provider=provider,
            retryable=True,
        )
