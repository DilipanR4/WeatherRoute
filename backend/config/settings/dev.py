"""Development settings."""

from config.settings.base import *  # noqa: F403

DEBUG = True
CORS_ALLOW_ALL_ORIGINS = False

for _dev_origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
    if _dev_origin not in CORS_ALLOWED_ORIGINS:  # noqa: F405
        CORS_ALLOWED_ORIGINS.append(_dev_origin)  # noqa: F405
    if _dev_origin not in CSRF_TRUSTED_ORIGINS:  # noqa: F405
        CSRF_TRUSTED_ORIGINS.append(_dev_origin)  # noqa: F405
