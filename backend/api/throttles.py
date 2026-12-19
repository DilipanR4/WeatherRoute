"""Custom rate-limiting throttles for sensitive auth and route planning endpoints."""

from rest_framework.throttling import SimpleRateThrottle


class AuthRateThrottle(SimpleRateThrottle):
    scope = "auth"

    def get_cache_key(self, request, view):  # type: ignore[no-untyped-def]
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


class RoutePlanRateThrottle(SimpleRateThrottle):
    scope = "route_plan"

    def get_cache_key(self, request, view):  # type: ignore[no-untyped-def]
        ident = (
            str(request.user.pk)
            if request.user and request.user.is_authenticated
            else self.get_ident(request)
        )
        return self.cache_format % {"scope": self.scope, "ident": ident}
