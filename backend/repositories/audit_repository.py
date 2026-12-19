"""Django ORM implementation of AuditLogRepositoryPort."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from apps.users.models import AuditLog
from domain.repositories import AuditLogRepositoryPort


class DjangoAuditLogRepository(AuditLogRepositoryPort):
    """Writes immutable audit records to PostgreSQL."""

    def record(
        self,
        *,
        user_id: UUID | None,
        action: str,
        resource_type: str,
        resource_id: str,
        ip_address: str | None,
        correlation_id: str,
        metadata: dict[str, Any],
    ) -> None:
        AuditLog.objects.create(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip_address,
            correlation_id=correlation_id[:64],
            metadata=metadata,
        )
