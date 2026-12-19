"""API URL patterns exposing both /api/v1/* and exact REST root routes."""

from django.urls import path

from api.views import (
    AuditLogListView,
    CurrentUserView,
    DepartureWindowView,
    GeocodeAutocompleteView,
    HealthCheckView,
    LoginView,
    LogoutView,
    MetricsView,
    RecommendationView,
    RefreshTokenView,
    RegisterView,
    RouteDetailView,
    RoutesCollectionView,
    SafeStopsView,
    WeatherView,
)

urlpatterns = [
    # Observability
    path("health", HealthCheckView.as_view(), name="health"),
    path("metrics", MetricsView.as_view(), name="metrics"),
    # Auth (exact + versioned)
    path("auth/register", RegisterView.as_view(), name="auth-register"),
    path("auth/login", LoginView.as_view(), name="auth-login"),
    path("auth/logout", LogoutView.as_view(), name="auth-logout"),
    path("refresh-token", RefreshTokenView.as_view(), name="auth-refresh-root"),
    path("api/v1/auth/register", RegisterView.as_view(), name="v1-auth-register"),
    path("api/v1/auth/login", LoginView.as_view(), name="v1-auth-login"),
    path("api/v1/auth/logout", LogoutView.as_view(), name="v1-auth-logout"),
    path("api/v1/auth/refresh-token", RefreshTokenView.as_view(), name="v1-auth-refresh"),
    path("api/v1/auth/me", CurrentUserView.as_view(), name="v1-auth-me"),
    # Routing, Weather, Recommendation (exact + versioned)
    path("routes", RoutesCollectionView.as_view(), name="routes"),
    path("routes/departure-windows", DepartureWindowView.as_view(), name="routes-departure-windows"),
    path("safe-stops", SafeStopsView.as_view(), name="safe-stops"),
    path("geocode/autocomplete", GeocodeAutocompleteView.as_view(), name="geocode-autocomplete"),
    path("route/<uuid:id>", RouteDetailView.as_view(), name="route-detail"),
    path("weather", WeatherView.as_view(), name="weather"),
    path("recommendation", RecommendationView.as_view(), name="recommendation"),
    path("api/v1/routes", RoutesCollectionView.as_view(), name="v1-routes"),
    path("api/v1/routes/departure-windows", DepartureWindowView.as_view(), name="v1-routes-departure-windows"),
    path("api/v1/safe-stops", SafeStopsView.as_view(), name="v1-safe-stops"),
    path("api/v1/geocode/autocomplete", GeocodeAutocompleteView.as_view(), name="v1-geocode-autocomplete"),
    path("api/v1/route/<uuid:id>", RouteDetailView.as_view(), name="v1-route-detail"),
    path("api/v1/trips/<uuid:id>", RouteDetailView.as_view(), name="v1-trip-detail"),
    path("api/v1/weather", WeatherView.as_view(), name="v1-weather"),
    path("api/v1/recommendation", RecommendationView.as_view(), name="v1-recommendation"),
    path("api/v1/audit-logs", AuditLogListView.as_view(), name="v1-audit-logs"),
]
