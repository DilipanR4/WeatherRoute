"""Idempotency helper preventing duplicate trip creation on retried POST /routes calls."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from django.core.cache import cache

from domain.exceptions import IdempotencyConflictError


def compute_payload_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def get_idempotent_response(
    *,
    user_scope: str,
    idempotency_key: str,
    payload_hash: str,
) -> dict[str, Any] | None:
    cache_key = f"idemp:{user_scope}:{idempotency_key}"
    cached = cache.get(cache_key)
    if cached is None:
        return None
    if cached["payload_hash"] != payload_hash:
        raise IdempotencyConflictError(
            "Idempotency-Key was already used with a different request payload."
        )
    return dict(cached["response"])


def store_idempotent_response(
    *,
    user_scope: str,
    idempotency_key: str,
    payload_hash: str,
    response_data: dict[str, Any],
    ttl_seconds: int = 3600,
) -> None:
    cache_key = f"idemp:{user_scope}:{idempotency_key}"
    cache.set(
        cache_key,
        {"payload_hash": payload_hash, "response": response_data},
        timeout=ttl_seconds,
    )
