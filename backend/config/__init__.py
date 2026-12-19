"""Django config package exposing Celery app."""

from config.celery import app as celery_app

__all__ = ("celery_app",)
