"""Role-based access control permissions for Driver, Dispatcher, and Admin."""

from __future__ import annotations

from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.users.models import User


class IsDriverOrAbove(BasePermission):
    """Allows authenticated Drivers, Dispatchers, and Admins."""

    def has_permission(self, request: Request, view: APIView) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in {User.Role.DRIVER, User.Role.DISPATCHER, User.Role.ADMIN}
        )


class IsDispatcherOrAdmin(BasePermission):
    """Allows fleet-wide visibility and management for Dispatchers and Admins."""

    def has_permission(self, request: Request, view: APIView) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in {User.Role.DISPATCHER, User.Role.ADMIN}
        )


class IsAdminRole(BasePermission):
    """Restricts administrative endpoints strictly to Admin users."""

    def has_permission(self, request: Request, view: APIView) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role == User.Role.ADMIN
        )
