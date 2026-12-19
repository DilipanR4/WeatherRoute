"""API integration & security tests covering Auth, RBAC, Idempotency, Routing, Weather, and Observability."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest
import respx
from rest_framework.test import APIClient

from apps.users.models import User


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.mark.django_db
def test_health_metrics_and_security_headers(api_client: APIClient) -> None:
    health = api_client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"
    assert "X-Correlation-ID" in health
    assert health["X-Content-Type-Options"] == "nosniff"
    assert health["X-Frame-Options"] == "DENY"
    assert "Content-Security-Policy" in health

    metrics = api_client.get("/metrics")
    assert metrics.status_code == 200
    assert b"wtr_http_requests_total" in metrics.content

    schema = api_client.get("/api/schema/")
    assert schema.status_code == 200


@pytest.mark.django_db
def test_jwt_auth_register_login_refresh_logout_flow(api_client: APIClient) -> None:
    reg = api_client.post(
        "/auth/register",
        {
            "username": "newdriver",
            "email": "newdriver@fleet.io",
            "password": "VeryStrongPassword!2026",
            "fleet_unit_number": "TRK-99",
        },
        format="json",
    )
    assert reg.status_code == 201
    assert reg.json()["user"]["role"] == "Driver"

    login = api_client.post(
        "/auth/login",
        {"username": "newdriver", "password": "VeryStrongPassword!2026"},
        format="json",
    )
    assert login.status_code == 200
    tokens = login.json()
    access = tokens["access"]
    refresh = tokens["refresh"]

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    me = api_client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["username"] == "newdriver"

    # Refresh token rotation
    ref = api_client.post("/refresh-token", {"refresh": refresh}, format="json")
    assert ref.status_code == 200
    new_refresh = ref.json()["refresh"]
    new_access = ref.json()["access"]
    assert new_refresh != refresh

    # Old refresh token must be blacklisted
    reuse_old = api_client.post("/refresh-token", {"refresh": refresh}, format="json")
    assert reuse_old.status_code == 401

    # Logout blacklists the active refresh token
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {new_access}")
    logout = api_client.post("/auth/logout", {"refresh": new_refresh}, format="json")
    assert logout.status_code == 200


@pytest.mark.django_db
@respx.mock
def test_routes_weather_recommendation_idempotency_and_rbac(api_client: APIClient) -> None:
    driver1 = User.objects.create_user(
        username="driver_a", email="a@fleet.io", password="StrongPassword!2026", role=User.Role.DRIVER
    )
    driver2 = User.objects.create_user(
        username="driver_b", email="b@fleet.io", password="StrongPassword!2026", role=User.Role.DRIVER
    )
    dispatcher = User.objects.create_user(
        username="dispatcher_a", email="disp@fleet.io", password="StrongPassword!2026", role=User.Role.DISPATCHER
    )

    # Mock Nominatim, OSRM, Open-Meteo
    respx.get("https://nominatim.openstreetmap.org/search").mock(
        side_effect=[
            httpx.Response(200, json=[{"lat": "39.7392", "lon": "-104.9903", "display_name": "Denver, CO"}]),
            httpx.Response(200, json=[{"lat": "41.1400", "lon": "-104.8202", "display_name": "Cheyenne, WY"}]),
        ]
    )
    line_a = [[-104.9903, 39.7392], [-104.9500, 40.4000], [-104.8202, 41.1400]]
    line_b = [[-104.9903, 39.7392], [-104.7000, 40.4500], [-104.8202, 41.1400]]
    line_c = [[-104.9903, 39.7392], [-105.1000, 40.5000], [-104.8202, 41.1400]]
    respx.get(url__startswith="https://router.project-osrm.org/route/v1/driving/").mock(
        return_value=httpx.Response(
            200,
            json={
                "routes": [
                    {"distance": 160934.4, "duration": 5400, "geometry": {"coordinates": line_a}},
                    {"distance": 170000.0, "duration": 5800, "geometry": {"coordinates": line_b}},
                    {"distance": 180000.0, "duration": 6200, "geometry": {"coordinates": line_c}},
                ]
            },
        )
    )
    respx.get("https://api.open-meteo.com/v1/forecast").mock(
        return_value=httpx.Response(
            200,
            json={
                "hourly": {
                    "time": [
                        "2026-12-17T15:00",
                        "2026-12-17T16:00",
                        "2026-12-17T17:00",
                        "2026-12-17T18:00",
                    ],
                    "temperature_2m": [42.0, 41.0, 40.0, 39.0],
                    "relative_humidity_2m": [50, 52, 54, 55],
                    "rain": [0.0, 0.05, 0.0, 0.0],
                    "snowfall": [0.0, 0.0, 0.0, 0.0],
                    "wind_speed_10m": [14.0, 18.0, 20.0, 15.0],
                    "wind_gusts_10m": [20.0, 24.0, 26.0, 21.0],
                    "visibility": [16093, 16093, 16093, 16093],
                    "weather_code": [1, 2, 2, 1],
                }
            },
        )
    )

    api_client.force_authenticate(user=driver1)
    payload = {
        "origin": "Denver, CO",
        "destination": "Cheyenne, WY",
        "departure_time": datetime(2026, 12, 17, 15, 0, tzinfo=UTC).isoformat(),
        "load_weight_lbs": 38000,
        "checkpoint_interval_miles": 25,
    }

    resp = api_client.post("/routes", payload, format="json", HTTP_IDEMPOTENCY_KEY="idem-key-1")
    assert resp.status_code == 201
    trip = resp.json()
    assert len(trip["routes"]) == 3
    rec_route_id = trip["recommendation"]["recommended_route_id"]

    # Idempotency replay returns 200 with identical trip ID without calling upstream again
    replay = api_client.post("/routes", payload, format="json", HTTP_IDEMPOTENCY_KEY="idem-key-1")
    assert replay.status_code == 200
    assert replay.json()["id"] == trip["id"]

    # Idempotency key reused with different payload returns 409 Conflict
    conflict_payload = {**payload, "load_weight_lbs": 45000}
    conflict = api_client.post("/routes", conflict_payload, format="json", HTTP_IDEMPOTENCY_KEY="idem-key-1")
    assert conflict.status_code == 409

    # GET /route/{id} & GET /recommendation
    route_resp = api_client.get(f"/route/{rec_route_id}")
    assert route_resp.status_code == 200
    assert len(route_resp.json()["checkpoints"]) >= 3

    rec_resp = api_client.get(f"/recommendation?trip_id={trip['id']}")
    assert rec_resp.status_code == 200
    assert rec_resp.json()["recommended_route_id"] == rec_route_id

    # GET /weather (point & heatmap)
    wx_pt = api_client.get("/weather?mode=point&lat=39.7392&lon=-104.9903&load_weight_lbs=38000")
    assert wx_pt.status_code == 200
    assert "risk" in wx_pt.json()

    wx_hm = api_client.get("/weather?mode=heatmap&sw_lat=39.0&sw_lon=-106.0&ne_lat=41.5&ne_lon=-104.0&hours=12")
    assert wx_hm.status_code == 200
    assert len(wx_hm.json()["frames"]) == 12

    # RBAC: driver2 cannot access driver1's route or audit logs
    api_client.force_authenticate(user=driver2)
    forbidden_route = api_client.get(f"/route/{rec_route_id}")
    assert forbidden_route.status_code == 403
    forbidden_audit = api_client.get("/api/v1/audit-logs")
    assert forbidden_audit.status_code == 403

    # RBAC: dispatcher can access fleet routes and audit logs
    api_client.force_authenticate(user=dispatcher)
    assert api_client.get(f"/route/{rec_route_id}").status_code == 200
    assert api_client.get("/api/v1/audit-logs").status_code == 200

    # POST /routes/departure-windows returns 6 candidate windows
    win_resp = api_client.post("/routes/departure-windows", payload, format="json")
    assert win_resp.status_code == 200
    win_data = win_resp.json()
    assert len(win_data["windows"]) == 6
    assert "best_window" in win_data

    # POST /routes with intermediate waypoint
    wp_payload = {**payload, "waypoints": ["Denver, CO"]}
    wp_resp = api_client.post("/routes", wp_payload, format="json")
    assert wp_resp.status_code == 201
    assert len(wp_resp.json()["routes"]) >= 1

    # GET /safe-stops returns nearby truck rest areas / fuel plazas
    respx.post("https://overpass-api.de/api/interpreter").mock(
        return_value=httpx.Response(
            200,
            json={
                "elements": [
                    {
                        "type": "node",
                        "lat": 40.5,
                        "lon": -104.9,
                        "tags": {"highway": "rest_area", "name": "Highway Truck Plaza"},
                    }
                ]
            },
        )
    )
    stops_resp = api_client.get("/safe-stops?lat=40.48&lon=-104.88")
    assert stops_resp.status_code == 200
    assert stops_resp.json()["stops"][0]["name"] == "Highway Truck Plaza"
