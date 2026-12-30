"""Test settings: fast, self-contained and free of external calls."""

from .base import *  # noqa: F401,F403

DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Throttling is exercised explicitly where needed; disable globally for tests.
REST_FRAMEWORK = {  # noqa: F405
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_THROTTLE_CLASSES": [],
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "weather-truck-routing-test-cache",
    }
}

LOGGING["root"]["level"] = "CRITICAL"  # noqa: F405
for _logger in LOGGING.get("loggers", {}).values():  # noqa: F405
    _logger["level"] = "CRITICAL"

# Tests always mock external providers; placeholder values make accidental
# real calls fail fast instead of leaking to the network.
ORS_API_KEY = "test-ors-key"
PHOTON_API_KEY = "test-ors-key"
BUILD_HEATMAP_ON_TRIP_CREATE = True
