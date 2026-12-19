"""Celery configuration for asynchronous weather refreshes and fleet alerts."""

from __future__ import annotations

import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("weather_truck_routing")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    "refresh-upcoming-trip-weather-every-30m": {
        "task": "apps.weather.tasks.refresh_upcoming_trips_weather",
        "schedule": crontab(minute="*/30"),
    },
}
