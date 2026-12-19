"""Test settings using fast local cache and deterministic SQLite/Postgres."""

from config.settings.base import *  # noqa: F403

DEBUG = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "wtr-test-cache",
    }
}
CELERY_TASK_ALWAYS_EAGER = True
ROUTING_PROVIDER = "osrm"
GEOCODING_PROVIDER = "nominatim"
WEATHER_PROVIDER = "open_meteo"
OSRM_BASE_URL = "https://router.project-osrm.org"
NOMINATIM_BASE_URL = "https://nominatim.openstreetmap.org"
OPEN_METEO_BASE_URL = "https://api.open-meteo.com"
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {  # noqa: F405
    "anon": "10000/min",
    "user": "10000/min",
    "auth": "10000/min",
    "route_plan": "10000/min",
}
