# API Reference & Example Responses

Interactive OpenAPI / Swagger documentation is served by the backend at:
- Swagger UI: `/api/docs/`
- ReDoc: `/api/redoc/`
- Raw OpenAPI 3.0 Schema: `/api/schema/`

## Endpoints Summary

| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/auth/register` | Public | Register Driver account |
| `POST` | `/auth/login` | Public | Obtain JWT access + refresh pair |
| `POST` | `/refresh-token` | Public | Rotate refresh token & blacklist previous |
| `POST` | `/auth/logout` | Bearer | Blacklist refresh token |
| `GET` | `/api/v1/auth/me` | Bearer | Current user profile & RBAC role |
| `POST` | `/routes` | Bearer | Evaluate 3 alternative routes + recommend safest |
| `GET` | `/routes` | Bearer | Paginated & filterable trip history |
| `GET` | `/route/{id}` | Bearer | Detailed route or trip with checkpoints & weather |
| `GET` | `/weather` | Bearer | Point forecast (`mode=point`) or 48h heatmap (`mode=heatmap`) |
| `GET` | `/recommendation` | Bearer | Ranked route comparison & explanation |
| `GET` | `/api/v1/audit-logs` | Dispatcher/Admin | Paginated security & dispatch audit trail |
| `GET` | `/health` | Public | Database, Redis, and circuit breaker health |
| `GET` | `/metrics` | Public | Prometheus metrics |

## Example `POST /routes` Request

```json
{
  "origin": "Denver, CO",
  "destination": "Cheyenne, WY",
  "departure_time": "2026-12-17T15:00:00Z",
  "load_weight_lbs": 42000,
  "checkpoint_interval_miles": 25,
  "expected_speed_mph": 58,
  "avoid_tolls": false
}
```

## Example `POST /routes` Response (`201 Created`)

```json
{
  "id": "5f9b4c96-0b6a-4fb7-8a1e-f217b7e5921c",
  "origin": {
    "query": "Denver, CO",
    "label": "Denver, Colorado, United States",
    "lat": 39.7392,
    "lon": -104.9903
  },
  "destination": {
    "query": "Cheyenne, WY",
    "label": "Cheyenne, Wyoming, United States",
    "lat": 41.14,
    "lon": -104.8202
  },
  "departure_time_utc": "2026-12-17T15:00:00+00:00",
  "load_weight_lbs": 42000.0,
  "checkpoint_interval_miles": 25,
  "routes": [
    {
      "id": "a72a7d79-1a55-4b78-8e4c-001122334455",
      "rank": 1,
      "is_recommended": true,
      "name": "Route A: I-25 North Front Range",
      "distance_miles": 102.4,
      "duration_seconds": 5700,
      "traffic_duration_seconds": 6100,
      "risk_summary": {
        "low_miles": 68.2,
        "moderate_miles": 34.2,
        "high_miles": 0.0,
        "severe_miles": 0.0,
        "no_travel_miles": 0.0,
        "average_risk_score": 18.4,
        "max_risk_level": "Moderate",
        "max_risk_color": "#EAB308"
      }
    }
  ],
  "recommendation": {
    "recommended_route_id": "a72a7d79-1a55-4b78-8e4c-001122334455",
    "explanation": "Recommended 'Route A: I-25 North Front Range' for a 42,000 lb load with 0.0 severe miles, 0.0 high-risk miles, an average risk score of 18.4/100 (Moderate peak), and an estimated travel time of 1h 41m across 102.4 miles.",
    "has_no_travel_warning": false,
    "load_weight_lbs": 42000.0
  }
}
```
