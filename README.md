# Weather-Aware Truck Routing

Enterprise-grade, full-stack logistics routing and weather safety decision platform. Evaluates three alternative heavy-truck routes against ETA-aligned weather forecasts, deterministic cargo load-weight safety rules, and safety-first ranking.

## Key Capabilities

- **Multi-Provider Routing & Geocoding (DI-Configurable)**:
  - Routing: OpenRouteService (`driving-hgv`), Mapbox (`driving-traffic`), HERE (`truck`), GraphHopper (`truck`), and OSRM.
  - Geocoding: Nominatim, Mapbox, OpenRouteService, HERE.
- **Checkpoint & ETA Engine**:
  - Samples route polylines every **10 / 25 / 50 miles** (or custom interval).
  - Computes UTC and local IANA timezone ETAs using route distance, expected speed, and traffic duration.
- **Multi-Provider Weather Engine & 48-Hour Heatmap**:
  - Weather providers: **Tomorrow.io**, **WeatherAPI**, **OpenWeather**, and **Open-Meteo**.
  - Concurrent async batch fetching with Redis grid-hour caching, circuit breakers, exponential retries, and SSRF protection.
- **Deterministic Domain Risk & Load Rules**:
  - Evaluates Wind (mph), Rain (in/hr), Snow (in/hr), and cargo weight overrides (`>30,000 lbs` at 45–54 mph -> No Travel; `>40,000 lbs` at 35–44 mph -> Severe; `55+ mph` -> Always No Travel).
- **Safety-First Recommendation Engine**:
  - Ranks routes by: (1) Fewest Severe/No-Travel Miles -> (2) Fewest High Miles -> (3) Lowest Average Risk -> (4) Shortest Travel Time.
- **Interactive Leaflet Map & UI**:
  - 3 colored route polylines with animated selection halo, checkpoint markers with weather popups, 48-hour forecast slider & heatmap layer, dark mode, responsive layout, ARIA/keyboard navigation, and code splitting.
- **Security & Observability**:
  - JWT authentication with refresh rotation & token blacklisting, RBAC (`Driver`, `Dispatcher`, `Admin`), OWASP security headers & CSP, idempotency keys, structured JSON logs with `X-Correlation-ID`, Prometheus `/metrics`, `/health`, and Swagger UI (`/api/docs/`).

## Quick Start (Docker Compose)

```bash
cp .env.example .env
docker compose up --build
```

Seed sample users (`admin`, `dispatcher`, `driver1`) and a realistic Denver -> Cheyenne corridor trip:

```bash
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py seed_data
```

- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/api/docs/`
- Health Check: `http://localhost:8000/health`
- Prometheus Metrics: `http://localhost:8000/metrics`

## Documentation Index

- [Architecture, ER Diagram & Sequence Diagrams](docs/ARCHITECTURE.md)
- [API Reference & Example Responses](docs/API_EXAMPLES.md)
- [Deployment Guide (Vercel, Render, Fly.io, Docker Prod)](docs/DEPLOYMENT.md)
- [Developer Guide & Local Setup](docs/DEVELOPER_GUIDE.md)
