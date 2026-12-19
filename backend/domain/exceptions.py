"""Domain-level exceptions decoupled from HTTP or database frameworks."""


class DomainError(Exception):
    """Base exception for all domain-layer errors."""

    def __init__(self, message: str, code: str = "domain_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class DomainValidationError(DomainError):
    """Raised when input invariants or business rules are violated."""

    def __init__(self, message: str, code: str = "validation_error") -> None:
        super().__init__(message, code=code)


class EntityNotFoundError(DomainError):
    """Raised when a requested domain aggregate cannot be found."""

    def __init__(self, message: str, code: str = "not_found") -> None:
        super().__init__(message, code=code)


class AuthorizationError(DomainError):
    """Raised when a principal lacks permissions for an operation."""

    def __init__(self, message: str, code: str = "forbidden") -> None:
        super().__init__(message, code=code)


class ExternalProviderError(DomainError):
    """Raised when an external weather, routing, or geocoding provider fails."""

    def __init__(
        self,
        message: str,
        provider: str = "unknown",
        retryable: bool = True,
        code: str = "external_provider_error",
    ) -> None:
        super().__init__(message, code=code)
        self.provider = provider
        self.retryable = retryable


class CircuitBreakerOpenError(ExternalProviderError):
    """Raised when calls to a degraded external provider are short-circuited."""

    def __init__(self, provider: str) -> None:
        super().__init__(
            message=f"Circuit breaker is open for provider '{provider}'.",
            provider=provider,
            retryable=False,
            code="circuit_breaker_open",
        )


class IdempotencyConflictError(DomainError):
    """Raised when an idempotency key is reused with a mismatched payload."""

    def __init__(self, message: str = "Idempotency key conflict.") -> None:
        super().__init__(message, code="idempotency_conflict")
