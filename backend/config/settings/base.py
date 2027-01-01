"""
Base Django settings for the Weather-Aware Truck Routing backend.

Every deployment-specific or credential value is read from environment
variables (or a local ``.env`` file).  See ``.env.example`` for the complete
list of supported variables.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# backend/config/settings/base.py -> backend/
BASE_DIR = Path(__file__).resolve().parent.parent.parent

load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def env_list(name: str, default: list[str] | None = None) -> list[str]:
    raw = os.environ.get(name)
    if raw is None:
        return list(default or [])
    return [item.strip() for item in raw.split(",") if item.strip()]


# ---------------------------------------------------------------------------
# Core Django configuration
# ---------------------------------------------------------------------------

SECRET_KEY = os.environ.get("SECRET_KEY", "django-insecure-development-only-key")

DEBUG = env_bool("DEBUG", False)

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", ["localhost", "127.0.0.1"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party applications
    "rest_framework",
    "drf_spectacular",
    "drf_spectacular_sidecar",
    "corsheaders",
    # Local business modules
    "apps.core",
    "apps.routing",
    "apps.weather",
    "apps.risk_engine",
    "apps.recommendations",
    "apps.trips",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.RequestLoggingMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("SQLITE_PATH", str(BASE_DIR / "db.sqlite3")),
        "OPTIONS": {"timeout": 20},
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ---------------------------------------------------------------------------
# Internationalisation / time zone
# ---------------------------------------------------------------------------

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static files
# ---------------------------------------------------------------------------

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# ---------------------------------------------------------------------------
# Cache (weather observations are additionally persisted in the database)
# ---------------------------------------------------------------------------

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "weather-truck-routing-cache",
        "TIMEOUT": env_int("CACHE_DEFAULT_TIMEOUT_SECONDS", 300),
        "OPTIONS": {"MAX_ENTRIES": 5000},
    }
}

# ---------------------------------------------------------------------------
# Logging (structured JSON logs; never log credentials or request bodies)
# ---------------------------------------------------------------------------

LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {"()": "apps.core.log_formatters.JsonFormatter"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
        },
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "django.request": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "apps": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
    },
}

# ---------------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------------

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "anon": os.environ.get("API_THROTTLE_RATE", "120/min"),
    },
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardResultsPagination",
    "PAGE_SIZE": 20,
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Weather-Aware Truck Routing API",
    "DESCRIPTION": (
        "Backend API for the Weather-Aware Truck Routing platform.\n\n"
        "Submit a trip (origin, destination, departure time and truck load weight) and the "
        "service generates up to three alternative routes from a routing provider, samples "
        "weather along each route at the truck's estimated arrival time at each checkpoint, "
        "classifies weather risk with the load-aware risk rules, aggregates risk-weighted "
        "miles and recommends the safest route using the documented lexicographic priority "
        "order.\n\n"
        "All distances are in miles, durations in minutes/seconds, wind speed in mph, "
        "rain and snow intensity in inches/hour, load weight in pounds and timestamps are "
        "ISO 8601 in UTC.\n\n"
        "**Error envelope**: every non-2xx response has the shape "
        "`{\"error\": {\"code\": \"...\", \"message\": \"...\", \"details\": {...}}}`."
    ),
    "VERSION": "1.0.0",
    "TAGS_SORTER": "alpha",
    "COMPONENT_SPLIT_REQUEST": True,
    "SORT_OPERATIONS": False,
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
    "REDOC_DIST": "SIDECAR",
    "ENUM_NAME_OVERRIDES": {
        "RiskLevelEnum": "apps.risk_engine.rules.RiskLevel",
        "CheckpointWeatherStatusEnum": "apps.trips.models.WeatherStatus",
    },
}

# ---------------------------------------------------------------------------
# CORS (for the React frontend developed in Phase 2)
# ---------------------------------------------------------------------------

CORS_ALLOW_ALL_ORIGINS = env_bool("CORS_ALLOW_ALL_ORIGINS", False)
CORS_ALLOWED_ORIGINS = env_list(
    "CORS_ALLOWED_ORIGINS",
    ["http://localhost:5173", "http://127.0.0.1:5173"],
)

# ---------------------------------------------------------------------------
# External providers
# ---------------------------------------------------------------------------

# Shared HTTP behaviour for all external calls.
EXTERNAL_HTTP_TIMEOUT_SECONDS = env_float("EXTERNAL_HTTP_TIMEOUT_SECONDS", 20.0)
EXTERNAL_HTTP_CONNECT_TIMEOUT_SECONDS = env_float("EXTERNAL_HTTP_CONNECT_TIMEOUT_SECONDS", 5.0)
EXTERNAL_HTTP_MAX_RETRIES = env_int("EXTERNAL_HTTP_MAX_RETRIES", 2)
EXTERNAL_HTTP_BACKOFF_SECONDS = env_float("EXTERNAL_HTTP_BACKOFF_SECONDS", 0.5)
EXTERNAL_HTTP_MAX_RETRY_AFTER_SECONDS = env_float("EXTERNAL_HTTP_MAX_RETRY_AFTER_SECONDS", 3.0)

# Routing: OpenRouteService (HeiGIT) by default, or OSRM (keyless; public demo
# server or self-hosted) for environments without an ORS key.
# The legacy api.openrouteservice.org host was shut down on 2026-11-24; the
# current ORS host is api.heigit.org.
ROUTING_PROVIDER = os.environ.get("ROUTING_PROVIDER", "openrouteservice")
ORS_API_KEY = os.environ.get("ORS_API_KEY", "")
ORS_BASE_URL = os.environ.get("ORS_BASE_URL", "https://api.heigit.org").rstrip("/")
ORS_PROFILE = os.environ.get("ORS_PROFILE", "driving-hgv")
ORS_ALTERNATIVE_TARGET_COUNT = min(3, env_int("ORS_ALTERNATIVE_TARGET_COUNT", 3))
ORS_ALTERNATIVE_WEIGHT_FACTOR = env_float("ORS_ALTERNATIVE_WEIGHT_FACTOR", 1.4)
ORS_ALTERNATIVE_SHARE_FACTOR = env_float("ORS_ALTERNATIVE_SHARE_FACTOR", 0.6)
OSRM_BASE_URL = os.environ.get("OSRM_BASE_URL", "https://router.project-osrm.org").rstrip("/")
OSRM_PROFILE = os.environ.get("OSRM_PROFILE", "driving")

# Geocoding: Photon (HeiGIT, uses the same key as ORS) or Nominatim (keyless).
GEOCODING_PROVIDER = os.environ.get("GEOCODING_PROVIDER", "photon")
GEOCODING_CACHE_TTL_SECONDS = env_int("GEOCODING_CACHE_TTL_SECONDS", 24 * 60 * 60)
GEOCODING_LANGUAGE = os.environ.get("GEOCODING_LANGUAGE", "en")
GEOCODING_USER_AGENT = os.environ.get(
    "GEOCODING_USER_AGENT", "weather-truck-routing-assessment/1.0"
)
PHOTON_BASE_URL = os.environ.get("PHOTON_BASE_URL", "https://api.heigit.org/photon/v1").rstrip("/")
PHOTON_API_KEY = os.environ.get("PHOTON_API_KEY", "") or ORS_API_KEY
NOMINATIM_BASE_URL = os.environ.get("NOMINATIM_BASE_URL", "https://nominatim.openstreetmap.org").rstrip("/")

# Weather: Open-Meteo (keyless on the free non-commercial endpoint).
WEATHER_PROVIDER = os.environ.get("WEATHER_PROVIDER", "open_meteo")
OPEN_METEO_BASE_URL = os.environ.get("OPEN_METEO_BASE_URL", "https://api.open-meteo.com/v1").rstrip("/")
OPEN_METEO_API_KEY = os.environ.get("OPEN_METEO_API_KEY", "")
OPEN_METEO_REQUEST_BATCH_SIZE = env_int("OPEN_METEO_REQUEST_BATCH_SIZE", 50)
# Open-Meteo serves hourly forecasts up to 16 days ahead (including today).
WEATHER_FORECAST_DAYS = env_int("WEATHER_FORECAST_DAYS", 16)
# Weather observations persisted in the database are reused for this long.
WEATHER_OBSERVATION_CACHE_TTL_MINUTES = env_int("WEATHER_OBSERVATION_CACHE_TTL_MINUTES", 60)
WEATHER_COORDINATE_PRECISION = env_int("WEATHER_COORDINATE_PRECISION", 3)

# ---------------------------------------------------------------------------
# Trip / routing business configuration
# ---------------------------------------------------------------------------

DEFAULT_CHECKPOINT_INTERVAL_MILES = 25
CHECKPOINT_INTERVAL_CHOICES = (10, 25, 50)
# Regular checkpoints closer than this to the destination are replaced by the
# destination checkpoint to avoid duplicate / near-duplicate checkpoints.
TRIP_MIN_CHECKPOINT_SEPARATION_MILES = 0.5
# Departures slightly in the past are accepted to tolerate clock skew.
TRIP_DEPARTURE_PAST_TOLERANCE_SECONDS = 60
# Sanity upper bounds for request validation (not weather/load risk rules).
MAX_TRUCK_LOAD_LBS = 1_000_000
NUMBER_OF_ALTERNATIVE_ROUTES = 3

# ---------------------------------------------------------------------------
# Heatmap / corridor forecast configuration
# ---------------------------------------------------------------------------

HEATMAP_FORECAST_HOURS = 48
HEATMAP_SAMPLE_SPACING_MILES = env_float("HEATMAP_SAMPLE_SPACING_MILES", 25.0)
HEATMAP_LATERAL_OFFSET_MILES = env_float("HEATMAP_LATERAL_OFFSET_MILES", 25.0)
HEATMAP_MAX_CORRIDOR_CELLS = env_int("HEATMAP_MAX_CORRIDOR_CELLS", 400)
BUILD_HEATMAP_ON_TRIP_CREATE = env_bool("BUILD_HEATMAP_ON_TRIP_CREATE", True)
