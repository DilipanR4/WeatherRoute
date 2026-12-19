# Production Deployment Guide

## 1. Frontend Deployment (Vercel)

1. Import the repository into Vercel with Root Directory set to `frontend/`.
2. `frontend/vercel.json` configures SPA rewrites and security headers.
3. Set environment variables in Vercel:
   - `VITE_API_BASE_URL`: `https://api.yourdomain.com`
   - `VITE_MAP_TILE_URL`: `https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png`
4. Deploy via `vercel --prod` or push to `main` (handled by `.github/workflows/ci-cd.yml`).

## 2. Backend & Workers Deployment (Render / Fly.io)

### Option A: Render Blueprint (`render.yaml`)
1. Connect repository in Render Dashboard -> Blueprints -> select `render.yaml`.
2. Render provisions:
   - Web Service (`weather-truck-routing-api`) running Gunicorn
   - Celery Worker (`weather-truck-routing-celery`)
   - Managed PostgreSQL 16 & Managed Redis
3. Configure provider keys (`TOMORROW_IO_API_KEY`, `OPENROUTESERVICE_API_KEY`, etc.) or keep `ROUTING_PROVIDER=osrm` and `WEATHER_PROVIDER=open_meteo`.

### Option B: Fly.io (`fly.toml`)
```bash
fly launch --no-deploy
fly secrets set SECRET_KEY="$(openssl rand -hex 32)" JWT_SIGNING_KEY="$(openssl rand -hex 32)" DATABASE_URL="..." REDIS_URL="..."
fly deploy
```

## 3. Self-Hosted Production (Docker Compose + Nginx)

```bash
cp .env.example .env
# Edit .env with strong SECRET_KEY, JWT_SIGNING_KEY, POSTGRES_PASSWORD, DJANGO_SETTINGS_MODULE=config.settings.prod
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```
