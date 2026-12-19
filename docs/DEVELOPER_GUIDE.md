# Developer Guide

## Local Setup (Without Docker)

### Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .\.venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
python manage.py migrate
python manage.py seed_data
python manage.py runserver
```

### Frontend
```bash
cd frontend
npm ci
npm run dev
```

## Running Tests & Quality Checks

### Backend
```bash
cd backend
ruff check .
mypy domain services repositories
bandit -r domain services repositories apps api -ll
pytest --cov=domain --cov=services --cov=repositories --cov=apps --cov=api --cov-report=term-missing
```

### Frontend
```bash
cd frontend
npm run lint
npm run typecheck
npm run test:coverage
npm run build
```

## Extending Providers

1. Implement `WeatherService`, `RoutingService`, or `GeocodingService` from `backend/domain/interfaces.py`.
2. Register the adapter in `backend/services/container.py`.
3. Add its outbound hostname to `DEFAULT_ALLOWED_HOSTS` in `backend/services/resilience/ssrf.py`.
4. Add unit tests using `respx` in `backend/tests/unit/test_providers.py`.
