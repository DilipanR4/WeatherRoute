"""Routing providers: OpenRouteService, Mapbox, HERE, GraphHopper, and OSRM."""

from __future__ import annotations

import logging
import math
from collections.abc import Sequence
from typing import Any

from domain.entities import Coordinate, RawRouteData
from domain.exceptions import DomainValidationError, ExternalProviderError
from domain.interfaces import RoutingService
from services.resilience.http_client import ResilientHttpClient

logger = logging.getLogger(__name__)

METERS_PER_MILE = 1609.344


def _coords_from_geojson(coords: list[list[float]]) -> tuple[Coordinate, ...]:
    return tuple(Coordinate(lat=float(pt[1]), lon=float(pt[0])) for pt in coords)


def _derive_waypoint_offsets(origin: Coordinate, destination: Coordinate) -> list[Coordinate]:
    """Generate two perpendicular corridor midpoint waypoints to query distinct highway alternatives."""
    mid_lat = (origin.lat + destination.lat) / 2.0
    mid_lon = (origin.lon + destination.lon) / 2.0
    dlat = destination.lat - origin.lat
    dlon = destination.lon - origin.lon
    span = math.hypot(dlat, dlon)
    if span < 1e-4:
        return []
    offset = max(0.08, min(0.45, span * 0.14))
    perp_lat = -dlon / span * offset
    perp_lon = dlat / span * offset
    return [
        Coordinate(lat=max(-85.0, min(85.0, mid_lat + perp_lat)), lon=max(-179.0, min(179.0, mid_lon + perp_lon))),
        Coordinate(lat=max(-85.0, min(85.0, mid_lat - perp_lat)), lon=max(-179.0, min(179.0, mid_lon - perp_lon))),
    ]


class OpenRouteServiceRoutingService(RoutingService):
    """OpenRouteService heavy-goods-vehicle (driving-hgv) routing provider."""

    def __init__(self, http_client: ResilientHttpClient, api_key: str) -> None:
        if not api_key:
            raise DomainValidationError("OPENROUTESERVICE_API_KEY is required for ORS routing.")
        self._http = http_client
        self._api_key = api_key

    @property
    def provider_name(self) -> str:
        return "openrouteservice"

    async def get_alternative_routes(
        self,
        origin: Coordinate,
        destination: Coordinate,
        alternatives: int = 3,
        avoid_tolls: bool = False,
        waypoints: Sequence[Coordinate] = (),
    ) -> list[RawRouteData]:
        body: dict[str, Any] = {
            "coordinates": [[origin.lon, origin.lat], [destination.lon, destination.lat]],
            "alternative_routes": {
                "target_count": max(1, min(alternatives, 3)),
                "weight_factor": 1.6,
                "share_factor": 0.6,
            },
            "instructions": False,
        }
        if avoid_tolls:
            body["options"] = {"avoid_features": ["tollways"]}

        data = await self._http.request_json(
            provider=self.provider_name,
            method="POST",
            url="https://api.openrouteservice.org/v2/directions/driving-hgv/geojson",
            headers={"Authorization": self._api_key, "Content-Type": "application/json"},
            json_body=body,
        )
        features = data.get("features", [])
        if not features:
            raise ExternalProviderError("OpenRouteService returned no routes.", provider=self.provider_name)

        routes: list[RawRouteData] = []
        for idx, feature in enumerate(features[:alternatives]):
            props = feature.get("properties", {})
            summary = props.get("summary", {})
            distance_m = float(summary.get("distance", 0.0))
            duration_s = int(round(float(summary.get("duration", 0.0))))
            geom = _coords_from_geojson(feature["geometry"]["coordinates"])
            routes.append(
                RawRouteData(
                    provider=self.provider_name,
                    provider_route_id=f"ors-{idx + 1}",
                    name=f"Corridor {chr(65 + idx)} (ORS HGV)",
                    summary=f"{distance_m / METERS_PER_MILE:.1f} mi via Heavy Truck Route {idx + 1}",
                    distance_miles=round(distance_m / METERS_PER_MILE, 2),
                    duration_seconds=duration_s,
                    traffic_duration_seconds=duration_s,
                    geometry=geom,
                )
            )
        return routes


class MapboxRoutingService(RoutingService):
    """Mapbox Directions driving-traffic routing provider."""

    def __init__(self, http_client: ResilientHttpClient, access_token: str) -> None:
        if not access_token:
            raise DomainValidationError("MAPBOX_ACCESS_TOKEN is required for Mapbox routing.")
        self._http = http_client
        self._token = access_token

    @property
    def provider_name(self) -> str:
        return "mapbox"

    async def get_alternative_routes(
        self,
        origin: Coordinate,
        destination: Coordinate,
        alternatives: int = 3,
        avoid_tolls: bool = False,
        waypoints: Sequence[Coordinate] = (),
    ) -> list[RawRouteData]:
        coords_str = f"{origin.lon},{origin.lat};{destination.lon},{destination.lat}"
        params: dict[str, Any] = {
            "alternatives": "true",
            "geometries": "geojson",
            "overview": "full",
            "access_token": self._token,
        }
        if avoid_tolls:
            params["exclude"] = "toll"

        data = await self._http.request_json(
            provider=self.provider_name,
            method="GET",
            url=f"https://api.mapbox.com/directions/v5/mapbox/driving-traffic/{coords_str}",
            params=params,
        )
        raw_routes = data.get("routes", [])
        if not raw_routes:
            raise ExternalProviderError("Mapbox returned no routes.", provider=self.provider_name)

        routes: list[RawRouteData] = []
        for idx, r in enumerate(raw_routes[:alternatives]):
            distance_m = float(r.get("distance") or 0.0)
            duration_s = int(round(float(r.get("duration") or 0.0)))
            typical_val = r.get("duration_typical")
            typical_s = int(round(float(typical_val))) if typical_val is not None else duration_s
            geom = _coords_from_geojson(r["geometry"]["coordinates"])
            routes.append(
                RawRouteData(
                    provider=self.provider_name,
                    provider_route_id=f"mapbox-{idx + 1}",
                    name=f"Corridor {chr(65 + idx)} (Mapbox)",
                    summary=str(r.get("weight_name", f"Mapbox Route {idx + 1}")),
                    distance_miles=round(distance_m / METERS_PER_MILE, 2),
                    duration_seconds=typical_s,
                    traffic_duration_seconds=duration_s,
                    geometry=geom,
                )
            )
        return routes


class HereRoutingService(RoutingService):
    """HERE Routing v8 truck transportMode provider."""

    def __init__(self, http_client: ResilientHttpClient, api_key: str) -> None:
        if not api_key:
            raise DomainValidationError("HERE_API_KEY is required for HERE routing.")
        self._http = http_client
        self._api_key = api_key

    @property
    def provider_name(self) -> str:
        return "here"

    async def get_alternative_routes(
        self,
        origin: Coordinate,
        destination: Coordinate,
        alternatives: int = 3,
        avoid_tolls: bool = False,
        waypoints: Sequence[Coordinate] = (),
    ) -> list[RawRouteData]:
        params: dict[str, Any] = {
            "transportMode": "truck",
            "origin": f"{origin.lat},{origin.lon}",
            "destination": f"{destination.lat},{destination.lon}",
            "alternatives": max(0, alternatives - 1),
            "return": "summary,polyline",
            "apiKey": self._api_key,
        }
        if avoid_tolls:
            params["avoid[features]"] = "tollRoad"

        data = await self._http.request_json(
            provider=self.provider_name,
            method="GET",
            url="https://router.hereapi.com/v8/routes",
            params=params,
        )
        raw_routes = data.get("routes", [])
        if not raw_routes:
            raise ExternalProviderError("HERE returned no routes.", provider=self.provider_name)

        routes: list[RawRouteData] = []
        for idx, r in enumerate(raw_routes[:alternatives]):
            sections = r.get("sections", [])
            if not sections:
                continue
            total_dist_m = sum(float(s.get("summary", {}).get("length", 0.0)) for s in sections)
            base_dur = sum(int(s.get("summary", {}).get("baseDuration", 0)) for s in sections)
            traffic_dur = sum(int(s.get("summary", {}).get("duration", 0)) for s in sections)
            # Support pre-decoded coordinate lists or fallback straight corridor endpoints
            coords: list[Coordinate] = []
            for s in sections:
                raw_pts = s.get("coordinates")
                if isinstance(raw_pts, list):
                    for pt in raw_pts:
                        coords.append(Coordinate(lat=float(pt[0]), lon=float(pt[1])))
            if len(coords) < 2:
                coords = [origin, destination]
            routes.append(
                RawRouteData(
                    provider=self.provider_name,
                    provider_route_id=str(r.get("id", f"here-{idx + 1}")),
                    name=f"Corridor {chr(65 + idx)} (HERE Truck)",
                    summary=f"HERE Truck Corridor {idx + 1}",
                    distance_miles=round(total_dist_m / METERS_PER_MILE, 2),
                    duration_seconds=base_dur or traffic_dur,
                    traffic_duration_seconds=traffic_dur or base_dur,
                    geometry=tuple(coords),
                )
            )
        return routes


class GraphHopperRoutingService(RoutingService):
    """GraphHopper Routing API with alternative_route algorithm."""

    def __init__(self, http_client: ResilientHttpClient, api_key: str) -> None:
        if not api_key:
            raise DomainValidationError("GRAPHHOPPER_API_KEY is required for GraphHopper routing.")
        self._http = http_client
        self._api_key = api_key

    @property
    def provider_name(self) -> str:
        return "graphhopper"

    async def get_alternative_routes(
        self,
        origin: Coordinate,
        destination: Coordinate,
        alternatives: int = 3,
        avoid_tolls: bool = False,
        waypoints: Sequence[Coordinate] = (),
    ) -> list[RawRouteData]:
        body: dict[str, Any] = {
            "points": [[origin.lon, origin.lat], [destination.lon, destination.lat]],
            "profile": "truck",
            "points_encoded": False,
            "algorithm": "alternative_route",
            "alternative_route.max_paths": alternatives,
            "alternative_route.max_weight_factor": 1.6,
            "alternative_route.max_share_factor": 0.7,
        }
        if avoid_tolls:
            body["ch.disable"] = True

        data = await self._http.request_json(
            provider=self.provider_name,
            method="POST",
            url="https://graphhopper.com/api/1/route",
            params={"key": self._api_key},
            json_body=body,
        )
        paths = data.get("paths", [])
        if not paths:
            raise ExternalProviderError("GraphHopper returned no paths.", provider=self.provider_name)

        routes: list[RawRouteData] = []
        for idx, p in enumerate(paths[:alternatives]):
            dist_m = float(p.get("distance", 0.0))
            dur_s = int(round(float(p.get("time", 0.0)) / 1000.0))
            geom = _coords_from_geojson(p["points"]["coordinates"])
            routes.append(
                RawRouteData(
                    provider=self.provider_name,
                    provider_route_id=f"gh-{idx + 1}",
                    name=f"Corridor {chr(65 + idx)} (GraphHopper)",
                    summary=f"GraphHopper Truck Path {idx + 1}",
                    distance_miles=round(dist_m / METERS_PER_MILE, 2),
                    duration_seconds=dur_s,
                    traffic_duration_seconds=dur_s,
                    geometry=geom,
                )
            )
        return routes


class OSRMRoutingService(RoutingService):
    """
    OSRM public routing adapter (requires no API key).
    Requests up to 3 alternatives and uses corridor waypoint queries if upstream returns fewer.
    """

    def __init__(
        self,
        http_client: ResilientHttpClient,
        base_url: str = "https://router.project-osrm.org",
    ) -> None:
        self._http = http_client
        self._base_url = base_url.rstrip("/")

    @property
    def provider_name(self) -> str:
        return "osrm"

    async def _fetch_osrm(self, coords: list[Coordinate], alternatives: bool) -> list[dict[str, Any]]:
        coord_path = ";".join(f"{c.lon},{c.lat}" for c in coords)
        data = await self._http.request_json(
            provider=self.provider_name,
            method="GET",
            url=f"{self._base_url}/route/v1/driving/{coord_path}",
            params={
                "alternatives": "3" if alternatives else "false",
                "geometries": "geojson",
                "overview": "full",
                "steps": "false",
            },
        )
        return list(data.get("routes", []))

    async def get_alternative_routes(
        self,
        origin: Coordinate,
        destination: Coordinate,
        alternatives: int = 3,
        avoid_tolls: bool = False,
        waypoints: Sequence[Coordinate] = (),
    ) -> list[RawRouteData]:
        stops = [origin, *waypoints, destination]
        raw_routes = await self._fetch_osrm(stops, alternatives=not waypoints)
        if not raw_routes:
            raise ExternalProviderError("OSRM returned no routes.", provider=self.provider_name)

        # If OSRM returns fewer than 3 routes, query perpendicular midpoint corridors
        if len(raw_routes) < alternatives and not waypoints:
            for wp in _derive_waypoint_offsets(origin, destination):
                if len(raw_routes) >= alternatives:
                    break
                try:
                    detour = await self._fetch_osrm([origin, wp, destination], alternatives=False)
                    if detour:
                        cand = detour[0]
                        if not any(abs(float(r["distance"]) - float(cand["distance"])) < 500 for r in raw_routes):
                            raw_routes.append(cand)
                except Exception as exc:  # noqa: BLE001
                    logger.debug("Optional detour query skipped: %s", exc)

        routes: list[RawRouteData] = []
        corridor_labels = ["Primary Highway", "Northern/Alt Corridor", "Southern/Bypass Corridor"]
        for idx, r in enumerate(raw_routes[:alternatives]):
            dist_m = float(r.get("distance", 0.0))
            dur_s = int(round(float(r.get("duration", 0.0))))
            # Apply realistic heavy-truck speed factor (approx +10% transit time vs passenger car)
            truck_dur_s = int(round(dur_s * 1.10))
            geom = _coords_from_geojson(r["geometry"]["coordinates"])
            label = corridor_labels[idx] if idx < len(corridor_labels) else f"Corridor {idx + 1}"
            routes.append(
                RawRouteData(
                    provider=self.provider_name,
                    provider_route_id=f"osrm-{idx + 1}",
                    name=f"Route {chr(65 + idx)}: {label}",
                    summary=f"{dist_m / METERS_PER_MILE:.1f} mi via {label}",
                    distance_miles=round(dist_m / METERS_PER_MILE, 2),
                    duration_seconds=truck_dur_s,
                    traffic_duration_seconds=int(round(truck_dur_s * 1.05)),
                    geometry=geom,
                )
            )

        return routes
