# System Architecture & Diagrams

## 1. Clean Architecture Layering

```
Presentation (backend/api/, frontend/src/pages & components)
      │
      ▼
Application (backend/services/route_planning_service.py, weather_heatmap_service.py)
      │
      ▼
Domain (backend/domain/rules/, entities.py, interfaces.py, repositories.py)  <-- Zero framework imports
      ▲
      │  (Dependency Inversion)
Infrastructure (backend/services/providers/, repositories/, apps/*/models.py)
```

## 2. High-Level System Architecture

```mermaid
flowchart LR
    Driver["Driver / Dispatcher (React + Vite SPA)"] -->|HTTPS / JWT| Nginx["Nginx Reverse Proxy"]
    Nginx -->|/routes, /weather, /auth| API["Django REST Framework + Gunicorn"]
    API -->|Cache & Idempotency| Redis["Redis 7"]
    API -->|Normalized Persistence| PG["PostgreSQL 16"]
    API -->|Route & Geocode| RoutingAPI["Routing Providers (ORS / Mapbox / HERE / GraphHopper / OSRM)"]
    API -->|Async Batch Weather| WeatherAPI["Weather Providers (Tomorrow.io / WeatherAPI / OpenWeather / Open-Meteo)"]
    Celery["Celery Worker & Beat"] -->|30-min Forecast Refresh| WeatherAPI
    Celery --> PG
    Celery --> Redis
```

## 3. Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    User ||--o{ Trip : "plans"
    User ||--o{ AuditLog : "triggers"
    Trip ||--|{ Route : "has 3 alternatives"
    Trip ||--|| Recommendation : "produces"
    Route ||--o{ Recommendation : "selected by"
    Route ||--|{ Checkpoint : "sampled every 10/25/50 mi"
    Checkpoint ||--|| WeatherObservation : "observes at ETA"

    User {
        uuid id PK
        string username
        string email
        string role
        string fleet_unit_number
    }
    Trip {
        uuid id PK
        string origin_query
        string destination_query
        datetime departure_time_utc
        float load_weight_lbs
        int checkpoint_interval_miles
    }
    Route {
        uuid id PK
        uuid trip_id FK
        int rank
        boolean is_recommended
        float distance_miles
        int traffic_duration_seconds
        float severe_miles
        float high_miles
        float average_risk_score
        string max_risk_level
    }
    Checkpoint {
        uuid id PK
        uuid route_id FK
        int sequence_index
        float distance_from_origin_miles
        datetime eta_utc
        string timezone_name
        string risk_level
        float risk_score
    }
    WeatherObservation {
        uuid id PK
        uuid checkpoint_id FK
        float wind_speed_mph
        float rain_in_hr
        float snow_in_hr
        float temperature_f
        string provider
    }
    Recommendation {
        uuid id PK
        uuid trip_id FK
        uuid recommended_route_id FK
        text explanation
        boolean has_no_travel_warning
    }
```

## 4. Route Planning Sequence Diagram

```mermaid
sequenceDiagram
    actor User
    participant API as DRF /routes
    participant App as RoutePlanningService
    participant Geo as GeocodingService
    participant Rte as RoutingService
    participant Dom as Domain Engines
    participant Wx as WeatherService
    participant DB as PostgreSQL

    User->>API: POST /routes (origin, dest, departure, load_lbs, interval)
    API->>App: execute(PlanRouteCommand)
    App->>Geo: geocode(origin, destination) concurrently
    Geo-->>App: Coordinates
    App->>Rte: get_alternative_routes(origin, dest, alternatives=3)
    Rte-->>App: 3 RawRouteData corridors
    App->>Dom: CheckpointEngine + ETAEngine
    Dom-->>App: Milepost coordinates + UTC/Local ETAs
    App->>Wx: get_batch_forecasts(coords, ETAs) with Redis cache
    Wx-->>App: Forecast points
    App->>Dom: RiskEngine(weather, load_lbs) + RecommendationEngine
    Dom-->>App: Ranked routes + explanation
    App->>DB: Atomic save (Trip, Routes, Checkpoints, Weather, Recommendation, AuditLog)
    API-->>User: 201 Created (Full evaluated trip JSON)
```
