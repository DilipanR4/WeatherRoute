"""DRF REST API views (pure presentation layer; zero domain business logic)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from asgiref.sync import async_to_sync
from django.contrib.auth import authenticate
from django.core.cache import cache
from django.db import connection
from django.http import HttpResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from api.pagination import StandardResultsSetPagination
from api.permissions import IsDispatcherOrAdmin, IsDriverOrAbove
from api.serializers import (
    AuditLogSerializer,
    LoginSerializer,
    LogoutSerializer,
    RefreshTokenInputSerializer,
    RegisterSerializer,
    RoutePlanRequestSerializer,
    UserProfileSerializer,
    WeatherQuerySerializer,
)
from api.throttles import AuthRateThrottle, RoutePlanRateThrottle
from apps.common.idempotency import (
    compute_payload_hash,
    get_idempotent_response,
    store_idempotent_response,
)
from apps.common.logging import get_correlation_id
from apps.common.metrics import ROUTE_PLANS_TOTAL
from apps.routing.models import Trip
from apps.users.models import AuditLog, User
from domain.entities import Coordinate
from domain.exceptions import AuthorizationError, DomainValidationError, EntityNotFoundError
from repositories.audit_repository import DjangoAuditLogRepository
from repositories.trip_repository import DjangoTripRepository
from services.container import build_container, resolve_weather_provider
from services.resilience.circuit_breaker import circuit_breaker_registry
from services.route_planning_service import PlanRouteCommand, RoutePlanningApplicationService
from services.weather_heatmap_service import WeatherApplicationService

logger = logging.getLogger(__name__)


def _client_ip(request: Request) -> str | None:
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return str(xff.split(",")[0].strip())
    return request.META.get("REMOTE_ADDR")


class HealthCheckView(APIView):
    """Liveness and readiness probe checking database, cache, and circuit breakers."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Observability"], summary="System health check")
    def get(self, request: Request) -> Response:
        db_ok = False
        cache_ok = False
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                db_ok = cursor.fetchone() is not None
        except Exception as exc:  # noqa: BLE001
            logger.error("Database health check failed: %s", exc)

        try:
            cache.set("wtr:health", "ok", timeout=10)
            cache_ok = cache.get("wtr:health") == "ok"
        except Exception as exc:  # noqa: BLE001
            logger.error("Cache health check failed: %s", exc)

        overall_ok = db_ok and cache_ok
        return Response(
            {
                "status": "healthy" if overall_ok else "degraded",
                "timestamp_utc": datetime.now(UTC).isoformat(),
                "checks": {
                    "database": "up" if db_ok else "down",
                    "cache": "up" if cache_ok else "down",
                    "circuit_breakers": circuit_breaker_registry.snapshot(),
                },
            },
            status=status.HTTP_200_OK if overall_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class MetricsView(APIView):
    """Exposes Prometheus-formatted operational metrics."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["Observability"], summary="Prometheus metrics scrape endpoint")
    def get(self, request: Request) -> HttpResponse:
        return HttpResponse(generate_latest(), content_type=CONTENT_TYPE_LATEST)


class RegisterView(APIView):
    """Registers a new Driver account with strong password hashing."""

    permission_classes = [AllowAny]
    throttle_classes = [AuthRateThrottle]

    @extend_schema(tags=["Authentication"], request=RegisterSerializer, summary="Register a new driver account")
    def post(self, request: Request) -> Response:
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        user = User.objects.create_user(
            username=data["username"],
            email=data["email"],
            password=data["password"],
            role=User.Role.DRIVER,
            fleet_unit_number=data.get("fleet_unit_number", ""),
            phone_number=data.get("phone_number", ""),
        )
        DjangoAuditLogRepository().record(
            user_id=user.id,
            action="USER_REGISTERED",
            resource_type="User",
            resource_id=str(user.id),
            ip_address=_client_ip(request),
            correlation_id=get_correlation_id(),
            metadata={"username": user.username, "role": user.role},
        )
        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": UserProfileSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """Authenticates credentials and returns short-lived JWT access + rotating refresh token."""

    permission_classes = [AllowAny]
    throttle_classes = [AuthRateThrottle]

    @extend_schema(tags=["Authentication"], request=LoginSerializer, summary="Authenticate and obtain JWT pair")
    def post(self, request: Request) -> Response:
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request=request._request,
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        if user is None:
            DjangoAuditLogRepository().record(
                user_id=None,
                action="LOGIN_FAILED",
                resource_type="User",
                resource_id=serializer.validated_data["username"],
                ip_address=_client_ip(request),
                correlation_id=get_correlation_id(),
                metadata={"username": serializer.validated_data["username"]},
            )
            return Response(
                {"error": {"code": "invalid_credentials", "message": "Invalid username or password."}},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        refresh = RefreshToken.for_user(user)
        DjangoAuditLogRepository().record(
            user_id=user.id,
            action="USER_LOGIN",
            resource_type="User",
            resource_id=str(user.id),
            ip_address=_client_ip(request),
            correlation_id=get_correlation_id(),
            metadata={"role": user.role},
        )
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": UserProfileSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    """Revokes (blacklists) the supplied refresh token."""

    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["Authentication"], request=LogoutSerializer, summary="Logout and revoke refresh token")
    def post(self, request: Request) -> Response:
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            token = RefreshToken(serializer.validated_data["refresh"])
            token.blacklist()
        except TokenError:
            return Response(
                {"error": {"code": "invalid_token", "message": "Refresh token is invalid or already revoked."}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        DjangoAuditLogRepository().record(
            user_id=request.user.id,
            action="USER_LOGOUT",
            resource_type="User",
            resource_id=str(request.user.id),
            ip_address=_client_ip(request),
            correlation_id=get_correlation_id(),
            metadata={},
        )
        return Response({"detail": "Successfully logged out."}, status=status.HTTP_200_OK)


class RefreshTokenView(APIView):
    """Rotates a valid refresh token into a new access + refresh token pair."""

    permission_classes = [AllowAny]
    throttle_classes = [AuthRateThrottle]

    @extend_schema(tags=["Authentication"], request=RefreshTokenInputSerializer, summary="Rotate JWT refresh token")
    def post(self, request: Request) -> Response:
        serializer = RefreshTokenInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            old_refresh = RefreshToken(serializer.validated_data["refresh"])
            user_id = old_refresh.payload.get("user_id")
            user = User.objects.get(id=user_id, is_active=True)
            old_refresh.blacklist()
            new_refresh = RefreshToken.for_user(user)
            return Response(
                {
                    "access": str(new_refresh.access_token),
                    "refresh": str(new_refresh),
                },
                status=status.HTTP_200_OK,
            )
        except (TokenError, User.DoesNotExist):
            return Response(
                {"error": {"code": "invalid_refresh_token", "message": "Invalid or expired refresh token."}},
                status=status.HTTP_401_UNAUTHORIZED,
            )


class CurrentUserView(APIView):
    """Returns the authenticated user's profile and RBAC role."""

    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["Authentication"], summary="Get current user profile")
    def get(self, request: Request) -> Response:
        return Response(UserProfileSerializer(request.user).data, status=status.HTTP_200_OK)


class RoutesCollectionView(APIView):
    """
    POST /routes: Generate 3 weather-evaluated routes and recommend the safest.
    GET /routes: List paginated, filterable trips respecting RBAC ownership.
    """

    permission_classes = [IsDriverOrAbove]

    def get_throttles(self):  # type: ignore[no-untyped-def]
        if self.request.method == "POST":
            return [RoutePlanRateThrottle()]
        return super().get_throttles()

    @extend_schema(
        tags=["Routing"],
        request=RoutePlanRequestSerializer,
        summary="Evaluate 3 alternative truck routes against forecast weather & load rules",
    )
    def post(self, request: Request) -> Response:
        serializer = RoutePlanRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        idempotency_key = request.headers.get("Idempotency-Key", "").strip()
        payload_hash = compute_payload_hash(data)
        if idempotency_key:
            cached = get_idempotent_response(
                user_scope=str(request.user.id),
                idempotency_key=idempotency_key,
                payload_hash=payload_hash,
            )
            if cached is not None:
                return Response(cached, status=status.HTTP_200_OK)

        container = build_container(
            routing_provider=data.get("routing_provider"),
            weather_provider=data.get("weather_provider"),
        )
        service = RoutePlanningApplicationService(
            geocoding_service=container.geocoding_service,
            routing_service=container.routing_service,
            weather_service=container.weather_service,
            timezone_resolver=container.timezone_resolver,
            trip_repository=DjangoTripRepository(),
            audit_repository=DjangoAuditLogRepository(),
        )

        origin_coords = (
            Coordinate(lat=data["origin_coords"]["lat"], lon=data["origin_coords"]["lon"])
            if data.get("origin_coords")
            else None
        )
        dest_coords = (
            Coordinate(lat=data["destination_coords"]["lat"], lon=data["destination_coords"]["lon"])
            if data.get("destination_coords")
            else None
        )

        cmd = PlanRouteCommand(
            origin=data["origin"],
            destination=data["destination"],
            departure_time=data["departure_time"],
            load_weight_lbs=float(data["load_weight_lbs"]),
            checkpoint_interval_miles=int(data.get("checkpoint_interval_miles", 25)),
            expected_speed_mph=data.get("expected_speed_mph"),
            avoid_tolls=bool(data.get("avoid_tolls", False)),
            waypoints=tuple(data.get("waypoints", [])),
            origin_coords=origin_coords,
            destination_coords=dest_coords,
            user_id=request.user.id,
            ip_address=_client_ip(request),
            correlation_id=get_correlation_id(),
        )
        result = service.execute(cmd)

        rec_route = next((r for r in result["routes"] if r["is_recommended"]), result["routes"][0])
        ROUTE_PLANS_TOTAL.labels(
            max_risk_level=rec_route["risk_summary"]["max_risk_level"],
            has_no_travel_warning=str(result["recommendation"]["has_no_travel_warning"]).lower(),
        ).inc()

        if idempotency_key:
            store_idempotent_response(
                user_scope=str(request.user.id),
                idempotency_key=idempotency_key,
                payload_hash=payload_hash,
                response_data=result,
            )

        return Response(result, status=status.HTTP_201_CREATED)

    @extend_schema(
        tags=["Routing"],
        parameters=[
            OpenApiParameter(name="risk_level", type=str, required=False),
            OpenApiParameter(name="search", type=str, required=False),
            OpenApiParameter(name="page", type=int, required=False),
            OpenApiParameter(name="page_size", type=int, required=False),
        ],
        summary="List planned trips with pagination and risk filtering",
    )
    def get(self, request: Request) -> Response:
        page = max(1, int(request.query_params.get("page", 1)))
        page_size = min(100, max(1, int(request.query_params.get("page_size", 20))))
        risk_level = request.query_params.get("risk_level")
        search = request.query_params.get("search")

        scoped_user_id = (
            None
            if request.user.role in {User.Role.DISPATCHER, User.Role.ADMIN}
            else request.user.id
        )
        items, total = DjangoTripRepository().list_trips(
            user_id=scoped_user_id,
            risk_level=risk_level,
            search=search,
            page=page,
            page_size=page_size,
        )
        return Response(
            {
                "count": total,
                "page": page,
                "page_size": page_size,
                "results": items,
            },
            status=status.HTTP_200_OK,
        )


class RouteDetailView(APIView):
    """GET /route/{id}: Fetch a single route (or full trip) by UUID with RBAC enforcement."""

    permission_classes = [IsDriverOrAbove]

    @extend_schema(tags=["Routing"], summary="Retrieve evaluated route or trip by ID")
    def get(self, request: Request, id: UUID) -> Response:
        repo = DjangoTripRepository()
        route_data = repo.get_route_by_id(id)
        if route_data is not None:
            trip_obj = Trip.objects.filter(id=route_data["trip"]["id"]).first()
            if (
                trip_obj
                and request.user.role == User.Role.DRIVER
                and trip_obj.user_id not in (None, request.user.id)
            ):
                raise AuthorizationError("Drivers may only view their own routes.")
            return Response(route_data, status=status.HTTP_200_OK)

        trip_data = repo.get_trip_by_id(id)
        if trip_data is not None:
            if (
                request.user.role == User.Role.DRIVER
                and trip_data["user_id"] not in (None, str(request.user.id))
            ):
                raise AuthorizationError("Drivers may only view their own trips.")
            return Response(trip_data, status=status.HTTP_200_OK)

        raise EntityNotFoundError(f"Route or Trip '{id}' was not found.")


class WeatherView(APIView):
    """GET /weather: Fetch point forecast with risk evaluation OR 48-hour corridor heatmap."""

    permission_classes = [IsDriverOrAbove]

    @extend_schema(
        tags=["Weather"],
        parameters=[
            OpenApiParameter(name="mode", type=str, required=False, description="point or heatmap"),
            OpenApiParameter(name="lat", type=float, required=False),
            OpenApiParameter(name="lon", type=float, required=False),
            OpenApiParameter(name="eta", type=str, required=False),
            OpenApiParameter(name="load_weight_lbs", type=float, required=False),
            OpenApiParameter(name="sw_lat", type=float, required=False),
            OpenApiParameter(name="sw_lon", type=float, required=False),
            OpenApiParameter(name="ne_lat", type=float, required=False),
            OpenApiParameter(name="ne_lon", type=float, required=False),
            OpenApiParameter(name="hours", type=int, required=False),
        ],
        summary="Fetch weather forecast point or 48-hour heatmap grid",
    )
    def get(self, request: Request) -> Response:
        serializer = WeatherQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data

        weather_provider = resolve_weather_provider(params.get("weather_provider"))
        service = WeatherApplicationService(weather_provider)

        if params["mode"] == "heatmap":
            result = async_to_sync(service.get_48h_heatmap)(
                sw_lat=params["sw_lat"],
                sw_lon=params["sw_lon"],
                ne_lat=params["ne_lat"],
                ne_lon=params["ne_lon"],
                hours=params.get("hours", 48),
            )
            return Response(result, status=status.HTTP_200_OK)

        result = async_to_sync(service.get_point_forecast)(
            lat=params["lat"],
            lon=params["lon"],
            target_time_utc=params.get("eta"),
            load_weight_lbs=params.get("load_weight_lbs", 40_000.0),
        )
        return Response(result, status=status.HTTP_200_OK)


class RecommendationView(APIView):
    """GET /recommendation: Retrieve ranked route recommendation and safety explanation."""

    permission_classes = [IsDriverOrAbove]

    @extend_schema(
        tags=["Recommendation"],
        parameters=[OpenApiParameter(name="trip_id", type=str, required=False)],
        summary="Get safety-first route recommendation for a trip",
    )
    def get(self, request: Request) -> Response:
        trip_id_param = request.query_params.get("trip_id")
        repo = DjangoTripRepository()

        if trip_id_param:
            try:
                trip_uuid = UUID(trip_id_param)
            except ValueError as exc:
                raise EntityNotFoundError("Invalid trip_id UUID.") from exc
        else:
            qs = Trip.objects.all()
            if request.user.role == User.Role.DRIVER:
                qs = qs.filter(user=request.user)
            latest = qs.order_by("-created_at").first()
            if latest is None:
                raise EntityNotFoundError("No trips found to provide a recommendation.")
            trip_uuid = latest.id

        trip_obj = Trip.objects.filter(id=trip_uuid).first()
        if trip_obj is None:
            raise EntityNotFoundError(f"Trip '{trip_uuid}' not found.")
        if (
            request.user.role == User.Role.DRIVER
            and trip_obj.user_id not in (None, request.user.id)
        ):
            raise AuthorizationError("Drivers may only access recommendations for their own trips.")

        rec = repo.get_recommendation_for_trip(trip_uuid)
        if rec is None:
            raise EntityNotFoundError(f"Recommendation for trip '{trip_uuid}' not found.")
        return Response(rec, status=status.HTTP_200_OK)


class AuditLogListView(APIView):
    """Paginated audit log stream restricted to Dispatchers and Admins."""

    permission_classes = [IsDispatcherOrAdmin]

    @extend_schema(tags=["Security & Audit"], summary="List security and routing audit logs")
    def get(self, request: Request) -> Response:
        qs = AuditLog.objects.select_related("user").all()
        action = request.query_params.get("action")
        if action:
            qs = qs.filter(action__iexact=action)
        paginator = StandardResultsSetPagination()
        page = paginator.paginate_queryset(qs, request)
        serializer = AuditLogSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class DepartureWindowView(APIView):
    """POST /routes/departure-windows: Sweep departure offsets to find safest window."""

    permission_classes = [IsDriverOrAbove]
    throttle_classes = [RoutePlanRateThrottle]

    @extend_schema(
        tags=["Routing"],
        request=RoutePlanRequestSerializer,
        summary="Evaluate candidate departure windows (+0h to +12h) for safest corridor timing",
    )
    def post(self, request: Request) -> Response:
        serializer = RoutePlanRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        container = build_container(
            routing_provider=data.get("routing_provider"),
            weather_provider=data.get("weather_provider"),
        )
        service = RoutePlanningApplicationService(
            geocoding_service=container.geocoding_service,
            routing_service=container.routing_service,
            weather_service=container.weather_service,
            timezone_resolver=container.timezone_resolver,
            trip_repository=DjangoTripRepository(),
            audit_repository=DjangoAuditLogRepository(),
        )
        origin_coords = (
            Coordinate(lat=data["origin_coords"]["lat"], lon=data["origin_coords"]["lon"])
            if data.get("origin_coords")
            else None
        )
        dest_coords = (
            Coordinate(lat=data["destination_coords"]["lat"], lon=data["destination_coords"]["lon"])
            if data.get("destination_coords")
            else None
        )
        cmd = PlanRouteCommand(
            origin=data["origin"],
            destination=data["destination"],
            departure_time=data["departure_time"],
            load_weight_lbs=float(data["load_weight_lbs"]),
            checkpoint_interval_miles=int(data.get("checkpoint_interval_miles", 25)),
            expected_speed_mph=data.get("expected_speed_mph"),
            avoid_tolls=bool(data.get("avoid_tolls", False)),
            waypoints=tuple(data.get("waypoints", [])),
            origin_coords=origin_coords,
            destination_coords=dest_coords,
            user_id=request.user.id,
            ip_address=_client_ip(request),
            correlation_id=get_correlation_id(),
        )
        result = service.evaluate_departure_windows(cmd)
        return Response(result, status=status.HTTP_200_OK)


class SafeStopsView(APIView):
    """GET /safe-stops?lat=...&lon=...: Find nearby truck rest areas and fuel plazas."""

    permission_classes = [IsDriverOrAbove]

    @extend_schema(
        tags=["Routing"],
        parameters=[
            OpenApiParameter(name="lat", type=float, required=True),
            OpenApiParameter(name="lon", type=float, required=True),
        ],
        summary="Find nearby safe pull-over rest areas and fuel stations near a coordinate",
    )
    def get(self, request: Request) -> Response:
        from services.safe_stops_service import find_nearby_safe_stops

        try:
            lat = float(request.query_params["lat"])
            lon = float(request.query_params["lon"])
        except (KeyError, ValueError) as exc:
            raise DomainValidationError("Valid 'lat' and 'lon' query parameters are required.") from exc
        if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
            raise DomainValidationError("Coordinates out of valid WGS84 bounds.")

        result = find_nearby_safe_stops(lat=lat, lon=lon)
        return Response(result, status=status.HTTP_200_OK)


class GeocodeAutocompleteView(APIView):
    """GET /geocode/autocomplete?q=...: Google Maps-style place & city suggestions."""

    permission_classes = [IsDriverOrAbove]

    @extend_schema(
        tags=["Routing"],
        parameters=[OpenApiParameter(name="q", type=str, required=True)],
        summary="Return up to 5 geocoded place/city suggestions for autocomplete",
    )
    def get(self, request: Request) -> Response:
        import os

        from django.conf import settings as django_settings
        from django.core.cache import cache

        from services.location_search import fuzzy_suggest_locations
        from services.resilience.http_client import ResilientHttpClient

        query = request.query_params.get("q", "").strip()
        if len(query) < 2:
            return Response({"suggestions": []}, status=status.HTTP_200_OK)

        try:
            bias_lat = float(request.query_params.get("lat", 20.5937))
            bias_lon = float(request.query_params.get("lon", 78.9629))
        except ValueError:
            bias_lat, bias_lon = 20.5937, 78.9629

        cache_key = f"geo_ac:v3:{query.lower()}:{round(bias_lat, 1)}:{round(bias_lon, 1)}"
        cached = cache.get(cache_key)
        if cached is not None:
            return Response({"suggestions": cached}, status=status.HTTP_200_OK)

        is_short_city_query = len(query.split()) <= 2 and "," not in query
        fuzzy_matches = fuzzy_suggest_locations(query, limit=3) if is_short_city_query else []

        client = ResilientHttpClient(timeout_seconds=8.0, max_retries=1)
        provider = getattr(django_settings, "GEOCODING_PROVIDER", "nominatim").lower()
        mapbox_token = getattr(django_settings, "MAPBOX_ACCESS_TOKEN", "") or os.getenv("MAPBOX_ACCESS_TOKEN", "")
        suggestions: list[dict[str, Any]] = []

        async def _fetch() -> list[dict[str, Any]]:
            preferred_types = {"city", "town", "village", "county", "district", "state", "place", "locality", "region"}
            # Primary: Photon OSM autocomplete (handles Indian city spellings & aliases fast)
            try:
                photon_data = await client.request_json(
                    provider="photon",
                    method="GET",
                    url="https://photon.komoot.io/api/",
                    params={"q": query, "limit": 8, "lat": bias_lat, "lon": bias_lon},
                )
                photon_out: list[dict[str, Any]] = []
                seen_labels: set[str] = set()
                for f in photon_data.get("features", []):
                    lon, lat = f["geometry"]["coordinates"]
                    props = f.get("properties", {})
                    parts = [
                        props.get("name"),
                        props.get("city") if props.get("city") != props.get("name") else None,
                        props.get("state"),
                        props.get("country"),
                    ]
                    label = ", ".join(str(p) for p in parts if p)
                    if not label or label.lower() in seen_labels:
                        continue
                    seen_labels.add(label.lower())
                    ptype = str(props.get("type") or "place")
                    photon_out.append(
                        {
                            "label": label,
                            "lat": float(lat),
                            "lon": float(lon),
                            "place_type": ptype,
                        }
                    )
                if photon_out:
                    if is_short_city_query:
                        photon_out.sort(
                            key=lambda item: 0 if item["place_type"].lower() in preferred_types else 1
                        )
                    return photon_out[:5]
            except Exception as exc:  # noqa: BLE001
                logger.debug("Photon autocomplete fallback: %s", exc)

            if provider == "mapbox" and mapbox_token:
                data = await client.request_json(
                    provider="mapbox",
                    method="GET",
                    url="https://api.mapbox.com/search/geocode/v6/forward",
                    params={
                        "q": query,
                        "limit": 5,
                        "autocomplete": "true",
                        "access_token": mapbox_token,
                    },
                )
                out: list[dict[str, Any]] = []
                for f in data.get("features", []):
                    lon, lat = f["geometry"]["coordinates"]
                    props = f.get("properties", {})
                    out.append(
                        {
                            "label": str(props.get("full_address") or props.get("name") or query),
                            "lat": float(lat),
                            "lon": float(lon),
                            "place_type": str(props.get("feature_type") or "place"),
                        }
                    )
                if out:
                    out.sort(key=lambda item: 0 if item["place_type"].lower() in preferred_types else 1)
                    return out

            nom_base = getattr(django_settings, "NOMINATIM_BASE_URL", "https://nominatim.openstreetmap.org").rstrip("/")
            data = await client.request_json(
                provider="nominatim",
                method="GET",
                url=f"{nom_base}/search",
                params={"q": query, "format": "jsonv2", "limit": 5},
            )
            out = []
            for item in data.get("items", []):
                out.append(
                    {
                        "label": str(item.get("display_name") or query),
                        "lat": float(item["lat"]),
                        "lon": float(item["lon"]),
                        "place_type": str(item.get("type") or "place"),
                    }
                )
            return out

        try:
            remote_suggestions = async_to_sync(_fetch)()
        except Exception:  # noqa: BLE001
            remote_suggestions = []

        merged: list[dict[str, Any]] = []
        seen_keys: set[str] = set()
        for item in [*fuzzy_matches, *remote_suggestions]:
            k = str(item["label"]).split(",")[0].strip().lower()
            if k in seen_keys:
                continue
            seen_keys.add(k)
            merged.append(item)
            if len(merged) >= 5:
                break

        suggestions = merged
        if suggestions:
            cache.set(cache_key, suggestions, timeout=86400)

        return Response({"suggestions": suggestions}, status=status.HTTP_200_OK)
