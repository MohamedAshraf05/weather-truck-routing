# Weather-Aware Truck Routing — Backend (Phase 1)

Django REST Framework backend for planning truck trips around weather risk. Given an origin, destination, timezone-aware departure time and truck load weight, the service:

1. geocodes address inputs (or accepts coordinates);
2. requests up to **three** alternative routes from a routing provider;
3. places checkpoints along each route's real geometry at a configurable 10/25/50-mile interval;
4. estimates arrival time at every checkpoint and fetches hourly weather forecasts for the checkpoint coordinates at those arrival times;
5. classifies wind, rain and snow risk with the assessment thresholds and applies the truck load rules to wind only;
6. aggregates distance-weighted risk miles and average risk per route;
7. ranks routes lexicographically by safety before travel time and recommends one route (or reports that no safe route exists);
8. persists the full analysis and serves route, checkpoint, risk, recommendation, 0–48h heatmap and selected-hour forecast data.

This repository contains the **backend only**. The React frontend is Phase 2 and has not been started.

- OpenAPI schema: [`docs/openapi.yaml`](docs/openapi.yaml)
- Interactive docs (running server): `/api/docs/` (Swagger UI) and `/api/redoc/` (Redoc)

---

## Table of contents

1. [Architecture](#architecture)
2. [Project structure](#project-structure)
3. [Installation and local setup](#installation-and-local-setup)
4. [Configuration and environment variables](#configuration-and-environment-variables)
5. [Database and migrations](#database-and-migrations)
6. [Running the server](#running-the-server)
7. [API reference and examples](#api-reference-and-examples)
8. [External integrations](#external-integrations)
9. [Risk calculation methodology](#risk-calculation-methodology)
10. [Recommendation methodology](#recommendation-methodology)
11. [Heatmap and forecast methodology](#heatmap-and-forecast-methodology)
12. [Data model and persistence](#data-model-and-persistence)
13. [Validation, errors and status codes](#validation-errors-and-status-codes)
14. [Caching, performance and resilience](#caching-performance-and-resilience)
15. [Methodology assumptions A1–A6](#methodology-assumptions-a1a6)
16. [Tests](#tests)
17. [Known limitations and external API requirements](#known-limitations-and-external-api-requirements)

---

## Architecture

The backend is a **Django modular monolith**. Business capabilities are isolated into small Django apps with one-directional dependencies, and every external provider sits behind an abstract interface and a registry, so providers can be swapped without touching the risk or recommendation engines.

```
config/
  settings/{base,development,production,test}.py   environment-driven Django settings
  urls.py                                          API, docs, admin, JSON 404/500 handlers

apps/
  core/            shared HTTP client, domain errors, exception handler, geo helpers,
                   time utilities, JSON logging, middleware, pagination, health check
  routing/         provider contracts + OpenRouteService / Photon / Nominatim adapters,
                   routing or orchestration, geocoding cache, checkpoint planner
  weather/         provider contract + Open-Meteo adapter, DB-backed weather cache,
                   corridor sampler, heatmap/forecast presentation
  risk_engine/     pure risk rules, load rules, checkpoint risk calculator, route aggregator
  recommendations/ pure route candidate, lexicographic ranking and explanation engine
  trips/           Trip/Route/Checkpoint/RouteRiskSummary/CorridorCell models,
                   analysis orchestration, serializers, views, API docs, assumptions A1–A6
```

Dependency direction:

```
trips ──> recommendations ──> (pure Python)
  │
  ├────> risk_engine ──────> (pure Python)
  ├────> routing ──────────> core
  ├────> weather ──────────> core
  │          └──────────────> trips models (CorridorCell)
  └────> core
```

`WeatherObservation` lives in `apps.weather`; `Trip`, `Route`, `Checkpoint`, `RouteRiskSummary` and `CorridorCell` live in `apps.trips`. The provider layers know nothing about risk or recommendation logic. `risk_engine` and `recommendations` contain no Django models and are unit-tested as pure Python.

**Synchronous by design.** Trip analysis runs entirely in the request, within one synchronous flow. There is no Celery, Redis or background worker (per assessment scope). SQLite is the database and Django's local-memory cache is used for geocoding results and API throttling; hourly weather observations are additionally persisted in the database so they are shared across processes.

### Request flow for `POST /api/v1/trips/`

1. `TripCreateSerializer` validates fields (timezone-aware departure, load, interval, coordinates/addresses, origin ≠ destination).
2. `GeocodingService` resolves strings via Photon (or Nominatim) with a Django-cache lookup; coordinate inputs bypass geocoding.
3. `RoutingService` asks the routing provider for up to three routes. Returned geometries are validated and duplicates removed; routes are never fabricated.
4. `CheckpointService` plans checkpoints per route along the polyline using cumulative haversine geometry scaled to the provider's driving distance. It computes ETAs by linear interpolation of provider duration and Voronoi midpoint weights for risk aggregation.
5. `WeatherService` fetches (and caches) hourly forecasts for all checkpoint coordinates in one batched request per provider batch, covering the earliest to latest checkpoint ETA.
6. Each checkpoint ETA is matched to its closest forecast hour. `RiskCalculator` classifies wind (base and load-adjusted), rain and snow. Missing/incomplete weather becomes fail-safe **No Travel**.
7. `RiskAggregator` sums checkpoint weights by risk level and computes the distance-weighted average risk score.
8. `RecommendationEngine` ranks routes lexicographically and chooses a recommendation (or `no_safe_route`).
9. `Trip`, `Route`, `Checkpoint` and `RouteRiskSummary` rows are written in a single database transaction. Provider failures abort before any trip is persisted.
10. If enabled (`BUILD_HEATMAP_ON_TRIP_CREATE=True`), the 0–48h corridor heatmap is built on a best-effort basis. If that build fails, the trip still succeeds and the heatmap is built lazily on first heatmap/forecast request.

---

## Project structure

```text
weather-truck-routing/
├── backend/
│   ├── manage.py
│   ├── requirements.txt
│   ├── .env.example              # all supported environment variables (no real secrets)
│   ├── .gitignore
│   ├── README.md
│   ├── docs/
│   │   └── openapi.yaml          # generated OpenAPI 3.0.3 schema (validated)
│   ├── config/
│   │   ├── asgi.py
│   │   ├── wsgi.py
│   │   ├── urls.py
│   │   └── settings/{base,development,production,test}.py
│   └── apps/
│       ├── core/
│       │   ├── exceptions.py     # DomainError hierarchy + api_exception_handler
│       │   ├── http.py           # ExternalApiClient (timeouts, retries, backoff)
│       │   ├── geo.py            # haversine, bearing, coordinate keys, polyline codec
│       │   ├── time_utils.py
│       │   ├── log_formatters.py # JSON structured logs
│       │   ├── middleware.py     # request ID + structured request log
│       │   ├── pagination.py
│       │   ├── serializers/      # one schema serializer per file
│       │   ├── views/            # HealthCheckView + class-based JSON 404/500 handlers
│       │   └── tests/            # includes architecture guards
│       ├── routing/
│       │   ├── services/
│       │   │   ├── providers/    # base.py, openrouteservice.py, photon.py,
│       │   │   │                 # nominatim.py, registry.py
│       │   │   ├── route_processing.py
│       │   │   ├── geocoding_service.py
│       │   │   ├── routing_service.py
│       │   │   └── checkpoint_service.py
│       │   └── tests/
│       ├── weather/
│       │   ├── models/weather_observation.py
│       │   ├── migrations/0001_initial.py
│       │   ├── services/
│       │   │   ├── weather_provider.py
│       │   │   ├── open_meteo.py
│       │   │   ├── registry.py
│       │   │   ├── weather_service.py
│       │   │   ├── corridor_service.py
│       │   │   └── heatmap_service.py
│       │   └── tests/
│       ├── risk_engine/
│       │   ├── rules.py          # stable facade over levels/bands/condition services
│       │   ├── levels.py         # RiskLevel enum, ordering, A2 scores
│       │   ├── bands.py          # exact decimal interval classification
│       │   ├── services/{wind_risk_service,rain_risk_service,snow_risk_service,
│       │   │             load_risk_service,risk_calculator,risk_aggregation_service}.py
│       │   └── tests/
│       ├── recommendations/
│       │   ├── services/{route_scoring,recommendation_engine,recommendation_result}.py
│       │   └── tests/
│       └── trips/
│           ├── models/{trip,route,checkpoint,route_risk_summary,corridor_cell,weather_status}.py
│           ├── migrations/0001_initial.py
│           ├── services/{trip_analysis_service,trip_lookup_service,
│           │             trip_persistence_service,checkpoint_assessment_service,
│           │             analysis_drafts}.py
│           ├── serializers/      # one serializer class per file + payload_builders.py
│           ├── views/            # one APIView class per file
│           ├── docs/{common,trip_docs,route_docs,heatmap_docs}.py
│           ├── methodology.py    # A1–A6 + METHODOLOGY_VERSION
│           ├── urls.py
│           ├── admin.py
│           └── tests/test_trip_api.py
```

---

## Installation and local setup

Requirements: **Python 3.12+**, pip, and a virtual environment tool. No Node.js is needed for the backend.

```bash
cd /home/m7mda4rf/myapps/weather-truck-routing/backend

python3 -m venv .venv
source .venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt

cp .env.example .env
# edit .env and set at minimum SECRET_KEY and ORS_API_KEY
```

Pinned dependencies (`requirements.txt`):

| Package | Version | Purpose |
|---|---|---|
| Django | 4.2.25 | web framework, ORM, migrations |
| djangorestframework | 3.15.2 | REST API, validation, pagination |
| drf-spectacular | 0.28.0 | OpenAPI 3 schema generation |
| drf-spectacular-sidecar | 2025.6.1 | offline Swagger UI / Redoc assets |
| django-cors-headers | 4.9.0 | CORS for the Phase 2 React app |
| python-dotenv | 1.0.1 | reads `backend/.env` |
| requests | 2.32.4 | external HTTP calls |
| gunicorn | 23.0.0 | production WSGI server |

> `.env` is git-ignored and is **not** included. Only `.env.example` with placeholder values is checked in. Never commit real keys; never put keys in responses or logs.

---

## Configuration and environment variables

All settings are read from environment variables (or `backend/.env`). The authoritative list with copyable placeholders is [`.env.example`](.env.example). Credentials are empty or placeholders there and are never returned by the API.

### Django and operations

| Variable | Default | Notes |
|---|---|---|
| `DJANGO_SETTINGS_MODULE` | `config.settings.development` in `.env.example` | Use `config.settings.production` in production; tests use `config.settings.test` |
| `SECRET_KEY` | insecure dev placeholder | **Required in production.** `production.py` refuses the dev placeholder |
| `DEBUG` | `True` in development, `False` in base/production | Never enable in production |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated. Required in production |
| `LOG_LEVEL` | `INFO` | JSON structured logs to stdout |
| `SQLITE_PATH` | `backend/db.sqlite3` | Optional absolute path for the SQLite file |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated frontend origins |
| `CORS_ALLOW_ALL_ORIGINS` | `False` | Do not enable in production without reason |
| `CACHE_DEFAULT_TIMEOUT_SECONDS` | `300` | Default locmem cache timeout |
| `API_THROTTLE_RATE` | `120/min` | DRF anonymous throttle rate |
| `SECURE_SSL_REDIRECT` | `True` (production only) | HTTPS redirect setting |
| `SECURE_HSTS_SECONDS` | `3600` (production only) | HSTS max-age |

### Routing and geocoding

| Variable | Default | Notes |
|---|---|---|
| `ROUTING_PROVIDER` | `openrouteservice` | `openrouteservice` (keyed) or `osrm` (keyless; public demo server or self-hosted) |
| `ORS_API_KEY` | empty | **Required when routing is `openrouteservice`, and for Photon geocoding.** Sent in the `Authorization` header; never logged or returned |
| `ORS_BASE_URL` | `https://api.heigit.org` | HeiGIT host; legacy `api.openrouteservice.org` was shut down on 2026-11-24 |
| `ORS_PROFILE` | `driving-hgv` | OpenRouteService routing profile |
| `ORS_ALTERNATIVE_TARGET_COUNT` | `3` | Clamped to `1..3`; includes the primary route |
| `ORS_ALTERNATIVE_WEIGHT_FACTOR` | `1.4` | Alternative route search parameter (`weight_factor`) |
| `ORS_ALTERNATIVE_SHARE_FACTOR` | `0.6` | Alternative route search parameter (`share_factor`) |
| `OSRM_BASE_URL` | `https://router.project-osrm.org` | OSRM base URL (used when `ROUTING_PROVIDER=osrm`); public demo server is not for production traffic |
| `OSRM_PROFILE` | `driving` | OSRM routing profile |
| `GEOCODING_PROVIDER` | `photon` | `photon` or `nominatim` |
| `PHOTON_BASE_URL` | `https://api.heigit.org/photon/v1` | Photon API base URL |
| `PHOTON_API_KEY` | falls back to `ORS_API_KEY` | Photon uses the same HeiGIT key |
| `NOMINATIM_BASE_URL` | `https://nominatim.openstreetmap.org` | Nominatim base URL |
| `GEOCODING_USER_AGENT` | `weather-truck-routing-assessment/1.0` | **Nominatim requires a descriptive User-Agent with contact info.** Set this in `.env` |
| `GEOCODING_LANGUAGE` | `en` | Result language hint |
| `GEOCODING_CACHE_TTL_SECONDS` | `86400` | Django-cache TTL for successful geocoding lookups |

### Weather

| Variable | Default | Notes |
|---|---|---|
| `WEATHER_PROVIDER` | `open_meteo` | Only supported weather provider currently |
| `OPEN_METEO_BASE_URL` | `https://api.open-meteo.com/v1` | Free non-commercial endpoint. Commercial use: `https://customer-api.open-meteo.com/v1` |
| `OPEN_METEO_API_KEY` | empty | Optional; sent as `apikey` when set |
| `WEATHER_FORECAST_DAYS` | `16` | Provider horizon used for validation and cache cutoff |
| `OPEN_METEO_REQUEST_BATCH_SIZE` | `50` | Coordinates per provider request |
| `WEATHER_OBSERVATION_CACHE_TTL_MINUTES` | `60` | Age after which persisted observations are refetched |
| `WEATHER_COORDINATE_PRECISION` | `3` | Decimal places used for coordinate keys/deduplication |

### External HTTP, trip and heatmap behaviour

| Variable | Default | Notes |
|---|---|---|
| `EXTERNAL_HTTP_TIMEOUT_SECONDS` | `20` | Read timeout per external request |
| `EXTERNAL_HTTP_CONNECT_TIMEOUT_SECONDS` | `5` | Connect timeout |
| `EXTERNAL_HTTP_MAX_RETRIES` | `2` | Retries after the first attempt for transient errors |
| `EXTERNAL_HTTP_BACKOFF_SECONDS` | `0.5` | Exponential backoff base |
| `EXTERNAL_HTTP_MAX_RETRY_AFTER_SECONDS` | `3` | Cap on honoured `Retry-After` delay |
| `HEATMAP_SAMPLE_SPACING_MILES` | `25` | Corridor sampling spacing along each route |
| `HEATMAP_LATERAL_OFFSET_MILES` | `25` | Lateral offsets on both sides of each route |
| `HEATMAP_MAX_CORRIDOR_CELLS` | `400` | Upper bound on unique corridor cells per trip |
| `BUILD_HEATMAP_ON_TRIP_CREATE` | `True` | Eager best-effort build; lazy build always available |

Non-environment business constants live in `config/settings/base.py` (for example checkpoint intervals `(10, 25, 50)`, default interval `25`, minimum checkpoint separation `0.5` mi, past-departure tolerance `60` s, max load validation bound `1,000,000` lb, and max alternatives `3`).

---

## Database and migrations

SQLite is configured by default. Two migrations exist:

- `apps/weather/migrations/0001_initial.py` — `WeatherObservation`
- `apps/trips/migrations/0001_initial.py` — `Trip`, `Route`, `Checkpoint`, `RouteRiskSummary`, `CorridorCell`

From `backend/` with the virtual environment active:

```bash
python manage.py migrate
python manage.py makemigrations --check --dry-run   # verify no model drift
python manage.py createsuperuser                    # optional, for /admin/
```

Tests use an in-memory SQLite database and run migrations automatically. The checked-in local `db.sqlite3` is git-ignored; if absent, `migrate` creates it.

---

## Running the server

Development:

```bash
cd backend
source .venv/bin/activate
python manage.py runserver 0.0.0.0:8000
```

Useful URLs:

| URL | Purpose |
|---|---|
| `http://127.0.0.1:8000/` | Redirects to `/api/docs/` |
| `http://127.0.0.1:8000/api/docs/` | Swagger UI |
| `http://127.0.0.1:8000/api/redoc/` | Redoc |
| `http://127.0.0.1:8000/api/schema/` | Live OpenAPI 3 schema |
| `http://127.0.0.1:8000/api/v1/health/` | Health, DB status and non-sensitive provider configuration flags |
| `http://127.0.0.1:8000/admin/` | Django admin (optional) |

Production example:

```bash
export DJANGO_SETTINGS_MODULE=config.settings.production
export SECRET_KEY='<strong random value>'
export ALLOWED_HOSTS='api.example.com'
export ORS_API_KEY='<real key>'
python manage.py migrate --noinput
python manage.py collectstatic --noinput
gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3
```

`production.py` enforces a real `SECRET_KEY` and non-empty `ALLOWED_HOSTS`. Terminate TLS at the proxy and forward `X-Forwarded-Proto: https`.

---

## API reference and examples

### Conventions

- Base URL: `/api/v1/`
- JSON request/response bodies, `Content-Type: application/json`.
- Units: distances **miles**, durations **seconds/minutes**, wind **mph**, rain and snow **inches/hour**, load **pounds (lb)**.
- Timestamps: ISO 8601 UTC, rendered with `Z` (for example `2026-12-29T14:00:00Z`). Submitted `departure_time` must include an explicit offset or `Z`; it is normalised to UTC.
- Error envelope for every non-2xx response:

  ```json
  {"error": {"code": "validation_error", "message": "Request validation failed.", "details": {"field": ["..."]}}}
  ```

- No API authentication is required in Phase 1; anonymous requests are rate limited (`API_THROTTLE_RATE`). CORS is enabled for configured frontend origins.
- Each response includes `X-Request-ID` (echoed from the request header if supplied, otherwise generated).
- Route ordering in responses is provider/alternative order (`alternative_index` 0, 1, 2…); `rank` gives recommendation order.

### Endpoint summary

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/health/` | Liveness/readiness, provider names and credential-configured booleans |
| `POST` | `/api/v1/trips/` | Validate input, run full analysis, persist and return the trip |
| `GET` | `/api/v1/trips/` | Paginated trip history, newest first (`page`, `page_size` max 100) |
| `GET` | `/api/v1/trips/{trip_id}/` | Full stored trip analysis |
| `GET` | `/api/v1/trips/{trip_id}/routes/` | Route alternatives with geometry and risk summaries (no checkpoints) |
| `GET` | `/api/v1/trips/{trip_id}/routes/{route_id}/` | One route with geometry, polyline, checkpoints and risk summary |
| `GET` | `/api/v1/trips/{trip_id}/routes/{route_id}/checkpoints/` | Ordered checkpoints with matched weather and risk |
| `GET` | `/api/v1/trips/{trip_id}/routes/{route_id}/risks/` | Distance-weighted risk summary for one route |
| `GET` | `/api/v1/trips/{trip_id}/recommendation/` | Recommendation, reason, rankings, comparisons |
| `GET` | `/api/v1/trips/{trip_id}/heatmap/` | Full 0–48h corridor heatmap; optional `?hour_offset=0..48` snapshot |
| `GET` | `/api/v1/trips/{trip_id}/forecast/?hour_offset=N` | Forecast snapshot for one hour offset (required integer 0–48) |
| `GET` | `/api/schema/` | OpenAPI schema (YAML) |
| `GET` | `/api/docs/` | Swagger UI |
| `GET` | `/api/redoc/` | Redoc |

Trip and route IDs are UUIDs returned as `id` when resources are created. Unknown or malformed IDs return `404` with the error envelope.

### Submit a trip

`POST /api/v1/trips/`

Request fields:

| Field | Type | Required | Rules |
|---|---|---|---|
| `origin` | string or object | yes | Address/place string to geocode, or `{"latitude": -90..90, "longitude": -180..180, "label": "optional"}` |
| `destination` | string or object | yes | Same as `origin`; must differ from origin |
| `departure_time` | string | yes | ISO 8601 with timezone, not in the past (60 s tolerance), not beyond `now + (WEATHER_FORECAST_DAYS - 1)` days |
| `load_weight_lbs` | number | yes | `0.01` to `1,000,000` lb inclusive |
| `checkpoint_interval_miles` | integer | no | One of `10`, `25`, `50`; default `25` |

Coordinates example (used in the test-fixture samples below):

```bash
curl -sS -X POST http://127.0.0.1:8000/api/v1/trips/ \
  -H 'Content-Type: application/json' \
  -d '{
    "origin": {"latitude": 32.0, "longitude": -97.0},
    "destination": {"latitude": 33.0, "longitude": -97.0},
    "departure_time": "2026-12-29T14:00:00Z",
    "load_weight_lbs": 20000,
    "checkpoint_interval_miles": 25
  }'
```

Address example:

```bash
curl -sS -X POST http://127.0.0.1:8000/api/v1/trips/ \
  -H 'Content-Type: application/json' \
  -d '{
    "origin": "Dallas, TX",
    "destination": "Austin, TX",
    "departure_time": "2026-12-29T14:00:00Z",
    "load_weight_lbs": 45000
  }'
```

Response `201 Created` — top-level fields (excerpt from a fixture run with three fake routes; see `apps/trips/tests/test_trip_api.py`):

```json
{
  "id": "a4f7482b-2704-4d35-a88a-db6d453a7ebf",
  "status": "completed",
  "origin": {
    "query": null,
    "label": "32.00000, -97.00000",
    "latitude": 32.0,
    "longitude": -97.0,
    "geocoded": false
  },
  "destination": {
    "query": null,
    "label": "33.00000, -97.00000",
    "latitude": 33.0,
    "longitude": -97.0,
    "geocoded": false
  },
  "departure_time": "2026-12-29T14:00:00Z",
  "load_weight_lbs": 20000.0,
  "checkpoint_interval_miles": 25,
  "recommendation_status": "recommended",
  "recommended_route_id": "9e699d6c-9a2f-44e6-93cd-69e20f9098ce",
  "recommended_route_label": "Route 2",
  "route_count": 3,
  "created_at": "2026-12-29T12:58:30.422995Z",
  "updated_at": "2026-12-29T12:58:30.428447Z",
  "routes": ["...3 RouteDetail objects, one excerpt below..."],
  "recommendation": {"...": "see GET recommendation below"},
  "providers": {
    "routing": "fake_routing",
    "routing_profile": null,
    "geocoding": "photon",
    "weather": "open_meteo"
  },
  "analysis_metadata": {
    "methodology_version": "1.0",
    "alternatives_requested": 3,
    "alternatives_returned": 3,
    "provider_limitations": [],
    "checkpoint_counts_by_route": {
      "00523f8e-e9e4-4837-aefa-8792f5e0d298": 5,
      "9e699d6c-9a2f-44e6-93cd-69e20f9098ce": 5,
      "be7af169-cb6d-42e0-b538-ca4759884889": 5
    },
    "total_checkpoints": 15,
    "weather": {
      "provider": "open_meteo",
      "forecast_horizon_days": 16,
      "checkpoints_with_missing_weather": 0,
      "load_rule_adjusted_checkpoints": 0
    },
    "heatmap": {"status": "pending"}
  },
  "assumptions": ["A1 ... A6 (see assumptions section)"],
  "methodology_version": "1.0"
}
```

With live OpenRouteService the `providers` block reports `"routing": "openrouteservice"` and `"routing_profile": "driving-hgv"` (or the configured profile).

`status` is `completed` when a route is recommended, or `no_safe_route` when every route contains No-Travel conditions (the trip and all routes are still persisted and returned, with `recommended_route_id: null`).

#### Route and checkpoint object excerpts

One route from `routes` (test fixture, geometry shortened for readability):

```json
{
  "id": "00523f8e-e9e4-4837-aefa-8792f5e0d298",
  "label": "Route 1",
  "alternative_index": 0,
  "provider_route_id": "primary",
  "rank": 3,
  "is_recommended": false,
  "has_no_travel_conditions": false,
  "distance_miles": 100.0,
  "duration_seconds": 3600.0,
  "duration_minutes": 60.0,
  "eta": "2026-12-29T15:00:00Z",
  "bounds": {
    "min_latitude": 32.0,
    "min_longitude": -97.0,
    "max_latitude": 33.0,
    "max_longitude": -97.0
  },
  "geometry": {"type": "LineString", "coordinates": [[-97.0, 32.0], [-97.0, 33.0]]},
  "encoded_polyline": "__ibE~h`oQ_ibE?",
  "provider_summary": {"distance_meters": 160934.4, "duration_seconds": 3600.0},
  "risk_summary": {
    "risk_miles": {"low": 25.0, "moderate": 0.0, "high": 25.0, "severe": 50.0, "no_travel": 0.0},
    "checkpoint_counts": {"low": 2, "moderate": 0, "high": 1, "severe": 2, "no_travel": 0},
    "total_checkpoints": 5,
    "average_risk_score": 2.0,
    "max_risk_level": "severe",
    "max_risk_score": 3,
    "total_distance_miles": 100.0,
    "duration_seconds": 3600.0,
    "duration_minutes": 60.0,
    "eta": "2026-12-29T15:00:00Z",
    "weather_data_complete": true,
    "missing_weather_checkpoints": 0,
    "load_rule_adjusted_checkpoints": 0,
    "total_represented_miles": 100.0
  },
  "checkpoints": ["...5 Checkpoint objects; one excerpt below..."]
}
```

A checkpoint from `routes[0].checkpoints` (and from `GET .../checkpoints/`):

```json
{
  "sequence": 2,
  "distance_from_origin_miles": 50.0,
  "segment_length_miles": 25.0,
  "latitude": 32.5,
  "longitude": -97.0,
  "estimated_arrival_time": "2026-12-29T14:30:00Z",
  "is_destination": false,
  "weather": {
    "status": "available",
    "available": true,
    "forecast_time": "2026-12-29T15:00:00Z",
    "wind_speed_mph": 46.0,
    "rain_inches_per_hour": 0.0,
    "snow_inches_per_hour": 0.0,
    "weather_code": 0
  },
  "risk": {
    "risk_level": "severe",
    "risk_score": 3,
    "base_risk_level": "severe",
    "wind_risk": "severe",
    "wind_risk_with_load": "severe",
    "rain_risk": "low",
    "snow_risk": "low",
    "load_rule_applied": "",
    "risk_basis": ["wind"],
    "base_risk_basis": ["wind"]
  }
}
```

The checkpoint ETA is 14:30 UTC; the nearest hourly forecast slot is 15:00 UTC (equidistant 14:00/15:00 resolves to the later slot, assumption A5).

### Trip history

```bash
curl -sS 'http://127.0.0.1:8000/api/v1/trips/?page=1&page_size=20'
```

```json
{
  "count": 2,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "a4f7482b-2704-4d35-a88a-db6d453a7ebf",
      "status": "completed",
      "origin": {"query": null, "label": "32.00000, -97.00000", "latitude": 32.0, "longitude": -97.0, "geocoded": false},
      "destination": {"query": null, "label": "33.00000, -97.00000", "latitude": 33.0, "longitude": -97.0, "geocoded": false},
      "departure_time": "2026-12-29T14:00:00Z",
      "load_weight_lbs": 20000.0,
      "checkpoint_interval_miles": 25,
      "recommendation_status": "recommended",
      "recommended_route_id": "9e699d6c-9a2f-44e6-93cd-69e20f9098ce",
      "recommended_route_label": "Route 2",
      "route_count": 3,
      "created_at": "2026-12-29T12:58:30.422995Z",
      "updated_at": "2026-12-29T12:58:30.428447Z"
    }
  ]
}
```

List items omit `routes`, `checkpoints`, `recommendation`, `providers`, `analysis_metadata` and `assumptions`; fetch the detail endpoint for the full analysis.

### Retrieve a trip

```bash
curl -sS http://127.0.0.1:8000/api/v1/trips/{trip_id}/
```

Returns the same shape as the creation response (`TripDetailSerializer`), including `routes` with checkpoints, `recommendation`, `providers`, `analysis_metadata`, `assumptions` and `methodology_version`.

### Routes, checkpoints and risks

```bash
curl -sS http://127.0.0.1:8000/api/v1/trips/{trip_id}/routes/
curl -sS http://127.0.0.1:8000/api/v1/trips/{trip_id}/routes/{route_id}/
curl -sS http://127.0.0.1:8000/api/v1/trips/{trip_id}/routes/{route_id}/checkpoints/
curl -sS http://127.0.0.1:8000/api/v1/trips/{trip_id}/routes/{route_id}/risks/
```

- `GET .../routes/` returns `{"trip_id", "route_count", "routes": [...]}` where each route includes geometry, encoded polyline, bounds, provider summary and `risk_summary` but **not** `checkpoints`.
- `GET .../routes/{route_id}/` returns one route **with** its ordered `checkpoints`.
- `GET .../checkpoints/` returns `{"trip_id", "route_id", "checkpoint_count", "checkpoints": [...]}`.
- `GET .../risks/` returns `{"trip_id", "route_id", "risk_summary": {...}}`.

```json
{
  "trip_id": "a4f7482b-2704-4d35-a88a-db6d453a7ebf",
  "route_id": "00523f8e-e9e4-4837-aefa-8792f5e0d298",
  "risk_summary": {
    "risk_miles": {"low": 25.0, "moderate": 0.0, "high": 25.0, "severe": 50.0, "no_travel": 0.0},
    "checkpoint_counts": {"low": 2, "moderate": 0, "high": 1, "severe": 2, "no_travel": 0},
    "total_checkpoints": 5,
    "average_risk_score": 2.0,
    "max_risk_level": "severe",
    "max_risk_score": 3,
    "total_distance_miles": 100.0,
    "duration_seconds": 3600.0,
    "duration_minutes": 60.0,
    "eta": "2026-12-29T15:00:00Z",
    "weather_data_complete": true,
    "missing_weather_checkpoints": 0,
    "load_rule_adjusted_checkpoints": 0,
    "total_represented_miles": 100.0
  }
}
```

### Recommendation

```bash
curl -sS http://127.0.0.1:8000/api/v1/trips/{trip_id}/recommendation/
```

Fixture excerpt (Route 2 has the fewest Severe miles, even though Route 1 and Route 3 are faster):

```json
{
  "trip_id": "a4f7482b-2704-4d35-a88a-db6d453a7ebf",
  "recommendation": {
    "status": "recommended",
    "available": true,
    "recommended_route_id": "9e699d6c-9a2f-44e6-93cd-69e20f9098ce",
    "recommended_route_label": "Route 2",
    "decided_by": "severe_miles",
    "reason": "Route 2 is recommended: fewest Severe-risk miles among eligible routes (25.00 mi vs 45.00 mi for Route 3).",
    "criteria": ["severe_miles", "high_miles", "average_risk_score", "duration_minutes"],
    "no_travel_route_ids": [],
    "all_routes_have_no_travel": false,
    "rankings": [
      {"route_id": "9e699d6c-9a2f-44e6-93cd-69e20f9098ce", "label": "Route 2", "alternative_index": 1, "rank": 1, "eligible": true, "priority_group": "eligible", "is_recommended": true},
      {"route_id": "be7af169-cb6d-42e0-b538-ca4759884889", "label": "Route 3", "alternative_index": 2, "rank": 2, "eligible": true, "priority_group": "eligible", "is_recommended": false},
      {"route_id": "00523f8e-e9e4-4837-aefa-8792f5e0d298", "label": "Route 1", "alternative_index": 0, "rank": 3, "eligible": true, "priority_group": "eligible", "is_recommended": false}
    ],
    "comparisons": [
      {
        "route_id": "9e699d6c-9a2f-44e6-93cd-69e20f9098ce",
        "label": "Route 2",
        "rank": 1,
        "eligible": true,
        "has_no_travel_conditions": false,
        "is_recommended": true,
        "metrics": {"severe_miles": 25.0, "high_miles": 25.0, "average_risk_score": 1.5625, "duration_minutes": 166.67, "no_travel_miles": 0.0},
        "delta_vs_recommended": null,
        "comparison_summary": "Recommended route."
      },
      {
        "route_id": "be7af169-cb6d-42e0-b538-ca4759884889",
        "label": "Route 3",
        "rank": 2,
        "eligible": true,
        "has_no_travel_conditions": false,
        "is_recommended": false,
        "metrics": {"severe_miles": 45.0, "high_miles": 25.0, "average_risk_score": 2.0556, "duration_minutes": 70.0, "no_travel_miles": 0.0},
        "delta_vs_recommended": {"severe_miles": 20.0, "high_miles": 0.0, "average_risk_score": 0.4931, "duration_minutes": -96.67},
        "comparison_summary": "20.00 more Severe-risk miles; 0.4931 higher average risk; 96.7 min shorter relative to the recommended Route 2."
      }
    ]
  }
}
```

When **every** route contains No-Travel conditions, the same endpoint returns `status: "no_safe_route"`, `available: false`, `recommended_route_id: null`, `recommended_route_label: null`, `decided_by: null`, `all_routes_have_no_travel: true`, and all route IDs in `no_travel_route_ids`. Routes are still ranked with safety criteria and returned.

### Heatmap and selected-hour forecast

```bash
# All corridor cells, each with its full 0..48h series
curl -sS http://127.0.0.1:8000/api/v1/trips/{trip_id}/heatmap/

# Single selected-hour snapshot via heatmap (optional hour_offset)
curl -sS 'http://127.0.0.1:8000/api/v1/trips/{trip_id}/heatmap/?hour_offset=18'

# Dedicated forecast endpoint (hour_offset required)
curl -sS 'http://127.0.0.1:8000/api/v1/trips/{trip_id}/forecast/?hour_offset=18'
```

Heatmap top-level (excerpt; 5 cells in the reduced fixture configuration):

```json
{
  "trip_id": "a4f7482b-2704-4d35-a88a-db6d453a7ebf",
  "base_time": "2026-12-29T14:00:00Z",
  "forecast_horizon_hours": 48,
  "hour_offsets": [0, 1, 2, "...", 48],
  "load_weight_lbs": 20000.0,
  "cell_count": 5,
  "risk_legend": [
    {"risk_level": "low", "score": 0},
    {"risk_level": "moderate", "score": 1},
    {"risk_level": "high", "score": 2},
    {"risk_level": "severe", "score": 3},
    {"risk_level": "no_travel", "score": 4}
  ],
  "selection": null,
  "cells": [
    {
      "cell_id": "3f62c334-a552-42bd-a081-71b128fde7cc",
      "cell_key": "32.000,-97.000",
      "latitude": 32.0,
      "longitude": -97.0,
      "hours": [
        {
          "hour_offset": 0,
          "forecast_time": "2026-12-29T14:00:00Z",
          "weather_status": "available",
          "weather": {
            "wind_speed_mph": 10.0,
            "rain_inches_per_hour": 0.0,
            "snow_inches_per_hour": 0.0,
            "weather_code": 0
          },
          "risk": {
            "risk_level": "low",
            "risk_score": 0,
            "base_risk_level": "low",
            "wind_risk": "low",
            "wind_risk_with_load": "low",
            "rain_risk": "low",
            "snow_risk": "low",
            "load_rule_applied": null,
            "risk_basis": ["wind", "rain", "snow"]
          }
        }
      ]
    }
  ]
}
```

Each cell's `hours` array has one entry per offset `0..48`. `weather` is `null` and `risk` is the fail-safe No-Travel classification (`risk_basis: ["missing_weather"]`) when an hour is unavailable.

Forecast snapshot (`GET .../forecast/?hour_offset=0`; the same structure is returned by `GET .../heatmap/?hour_offset=0` plus `forecast_horizon_hours`, `hour_offsets`, `risk_legend`):

```json
{
  "trip_id": "a4f7482b-2704-4d35-a88a-db6d453a7ebf",
  "base_time": "2026-12-29T14:00:00Z",
  "load_weight_lbs": 20000.0,
  "cell_count": 5,
  "selection": {
    "hour_offset": 0,
    "target_time": "2026-12-29T14:00:00Z",
    "available_cells": 5,
    "unavailable_cells": 0
  },
  "risk_summary": {
    "cells_by_risk_level": {"low": 2, "moderate": 0, "high": 0, "severe": 3, "no_travel": 0},
    "available_cells": 5,
    "unavailable_cells": 0
  },
  "cells": [
    {
      "cell_id": "3f62c334-a552-42bd-a081-71b128fde7cc",
      "cell_key": "32.000,-97.000",
      "latitude": 32.0,
      "longitude": -97.0,
      "hour_offset": 0,
      "forecast_time": "2026-12-29T14:00:00Z",
      "weather_status": "available",
      "weather": {
        "wind_speed_mph": 10.0,
        "rain_inches_per_hour": 0.0,
        "snow_inches_per_hour": 0.0,
        "weather_code": 0
      },
      "risk": {
        "risk_level": "low",
        "risk_score": 0,
        "base_risk_level": "low",
        "wind_risk": "low",
        "wind_risk_with_load": "low",
        "rain_risk": "low",
        "snow_risk": "low",
        "load_rule_applied": null,
        "risk_basis": ["wind", "rain", "snow"]
      }
    }
  ]
}
```

Invalid or missing required `hour_offset` returns `400`:

```json
{"error": {"code": "validation_error", "message": "Request validation failed.", "details": {"hour_offset": ["Must be an integer between 0 and 48."]}}}
```

### Health check

```bash
curl -sS http://127.0.0.1:8000/api/v1/health/
```

```json
{
  "status": "ok",
  "time": "2026-12-29T13:00:00.000000Z",
  "database": "ok",
  "providers": {"routing": "openrouteservice", "geocoding": "photon", "weather": "open_meteo"},
  "configured": {"routing_api_key": true, "geocoding_api_key": true, "weather_api_key": true},
  "forecast_days": 16
}
```

Only booleans are returned for credentials; keys are never echoed.

### Error response examples

Validation error (`400`):

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed.",
    "details": {
      "departure_time": ["Datetime must include a timezone offset or 'Z' (naive datetimes are rejected)."]
    }
  }
}
```

Unknown resource (`404`):

```json
{"error": {"code": "not_found", "message": "Resource not found.", "details": {}}}
```

Geocoding miss (`400`): code `validation_error`, `details.origin` (or `details.destination`) contains a message including the unresolved query.

Provider failures: `502 provider_error` / `invalid_route_geometry`, `503 provider_unavailable` / `provider_rate_limit` / `provider_not_configured`, `504 provider_timeout`. A `Retry-After` header is included when the provider supplied one for a rate limit. Unexpected errors return `500 internal_error` without stack traces or provider details.

---

## External integrations

All external HTTP goes through `apps.core.http.ExternalApiClient`:
connect timeout 5 s, read timeout 20 s by default; transient failures (timeouts, connection errors, HTTP 429 and 5xx) are retried up to `EXTERNAL_HTTP_MAX_RETRIES` with exponential backoff; `Retry-After` is honoured up to a cap. Provider credentials are only placed in request headers/params by provider adapters and are never logged, included in exception messages or returned to API clients.

### Routing — OpenRouteService (HeiGIT)

- **Configured endpoint:** `POST {ORS_BASE_URL}/openrouteservice/v2/directions/{ORS_PROFILE}/geojson` with `ORS_BASE_URL=https://api.heigit.org` and `ORS_PROFILE=driving-hgv` by default.
- **Host change:** the legacy `api.openrouteservice.org` host was shut down on 2026-11-24; heiGIT now serves ORS from `https://api.heigit.org`. A free key is created at `https://account.heigit.org` and sent raw in the `Authorization` header.
- **Alternatives:** request body uses `alternative_routes: {target_count, weight_factor, share_factor}`. OpenRouteService accepts `target_count` from 1 to 3 **including the primary route**, so three routes total is the hard maximum. `ORS_ALTERNATIVE_TARGET_COUNT` is clamped to `1..3`.
- **Hosted alternative limit:** the public hosted service only computes route alternatives for trips up to an approximated distance of about **100 km**. For longer trips the provider rejects the alternatives request; the provider adapter detects this specific `400` response, retries once for the primary route only, and records a limitation in `analysis_metadata.provider_limitations`. The trip still succeeds with one route.
- **No fabrication:** route features are validated (GeoJSON LineString, finite valid WGS84 coordinates, positive distance/duration). Duplicate geometries are removed and recorded as a limitation. If fewer routes than requested come back, the actual number is returned and the shortfall is recorded; routes are never copied or invented to reach three.
- **Units:** ORS returns meters and seconds; the adapter converts distance to miles and keeps duration in seconds.
- **Swap-ability:** `apps.routing.services.providers.registry.get_routing_provider` is the single factory; business code depends only on `RoutingProvider`/`RoutingResult`/`RouteAlternative`.

### Routing — OSRM (keyless alternative)

- **When to use:** set `ROUTING_PROVIDER=osrm` to run without an ORS key. The default `OSRM_BASE_URL=https://router.project-osrm.org` is the public demo server (shared infrastructure, car profile, no SLA, not for production traffic); point `OSRM_BASE_URL` at a self-hosted OSRM instance for production.
- **Configured endpoint:** `GET {OSRM_BASE_URL}/route/v1/{OSRM_PROFILE}/{origin_lon},{origin_lat};{dest_lon},{dest_lat}?overview=full&geometries=geojson&steps=false&alternatives={1..3|false}`.
- **Alternatives:** requests up to 3 routes (`alternatives=3`; `false` when one route is requested). The public demo server may return fewer alternatives depending on the road network; duplicates are removed and the actual count plus any shortfall is recorded in `analysis_metadata.provider_limitations`. Routes are never fabricated.
- **Units and validation:** OSRM returns meters and seconds; the adapter converts distance to miles and validates GeoJSON LineString geometry, finite coordinates, and positive distance/duration exactly like the ORS adapter.
- **Health:** keyless OSRM, Nominatim and public Open-Meteo are reported as configured (`true`) by `/api/v1/health/`; ORS and Photon report whether their key is present.

### Geocoding — Photon (default) or Nominatim

- **Photon (default):** `GET {PHOTON_BASE_URL}/api?q=...&limit=...&lang=...` with the HeiGIT key in `Authorization`. `PHOTON_API_KEY` defaults to `ORS_API_KEY`, since both are HeiGIT services. The default base URL is `https://api.heigit.org/photon/v1`; HTTP requests go to `{base}/api`. HeiGIT deprecated the old Pelias endpoint (`/pelias/v1`) on 2026-12-18 in favour of Photon (`/photon/v1`).
- **Nominatim (keyless alternative):** select with `GEOCODING_PROVIDER=nominatim`; `GET {NOMINATIM_BASE_URL}/search?q=...&format=jsonv2&limit=...` with a mandatory descriptive `User-Agent` (`GEOCODING_USER_AGENT`) and `Accept-Language`. Follow the OSM Nominatim usage policy (low request rate; set a real contact address in the User-Agent). Results are cached by the service.
- **Caching:** successful lookups are cached in the Django cache by `(provider, normalised lowercase query)` for `GEOCODING_CACHE_TTL_SECONDS` (default 24 h). Misses are not cached.
- **Missing place:** raises `LocationNotFoundError`, rendered as `400 validation_error` with `details.origin` or `details.destination`; nothing is persisted and routing/weather are not called.

### Weather — Open-Meteo

- **Endpoint:** `GET {OPEN_METEO_BASE_URL}/forecast`; defaults to the free non-commercial endpoint `https://api.open-meteo.com/v1` (no key). Commercial use requires the customer endpoint/base URL and `OPEN_METEO_API_KEY` (sent as `apikey`).
- **Horizon:** hourly forecasts up to **16 days** ahead, including today (`WEATHER_FORECAST_DAYS=16`). No data is requested or fabricated beyond that horizon.
- **Request:** multiple coordinates in one call via comma-separated `latitude` / `longitude` (batch size 50 by default); `hourly=wind_speed_10m,rain,showers,snowfall,weather_code`; `wind_speed_unit=mph`; `timezone=UTC`; `start_hour` / `end_hour` as `YYYY-MM-DDTHH:MM`. `forecast_days` is not sent because Open-Meteo treats it as mutually exclusive with `start_hour`/`end_hour`. Responses are a JSON list for multi-location requests and an object for a single location; the adapter handles both and rejects a mismatched location count.
- **Unit conversion (provider-owned):** requested units are mph, mm precipitation and cm snowfall. Rain = `(rain + showers) / 25.4` inches/hour (showers missing => rain missing); snow = `snowfall / 2.54` inches/hour. Alternative response units (`km/h`, `m/s`, `kn`, `inch`/`in`, `mm` snowfall) are converted; unsupported units raise a provider response error. `null` values stay `null` (never coerced to zero).
- **Missing data:** missing variables are padded with `None`; only timestamps returned by the provider are stored. See assumption A3.

---

## Risk calculation methodology

The risk engine is pure, deterministic Python in `apps/risk_engine` and does not depend on provider or Django code. Thresholds are evaluated with `Decimal` conversions of numeric inputs so boundary values classify exactly.

### Canonical units

| Quantity | Unit |
|---|---|
| Wind speed | miles per hour (mph) |
| Rain intensity | inches per hour (in/hr) |
| Snow intensity | inches per hour (in/hr) |
| Load weight | pounds (lb) |
| Route/checkpoint distance | miles |
| Duration | seconds (minutes in summaries) |

### Base weather thresholds

Boundary values belong to the higher band when the lower band's stated range ends there.

| Classification | Score | Wind (mph) | Rain (in/hr) | Snow (in/hr) |
|---|---:|---|---|---|
| `low` | 0 | `< 25` | `< 0.10` | `< 0.5` |
| `moderate` | 1 | `25 <= w < 35` (PDF "25–34") | `0.10 <= r < 0.25` | `0.5 <= s < 1.0` |
| `high` | 2 | `35 <= w < 45` (PDF "35–44") | `0.25 <= r < 0.50` | `1.0 <= s < 2.0` |
| `severe` | 3 | `45 <= w < 55` (PDF "45–54") | `0.50 <= r <= 1.00` | `2.0 <= s <= 3.0` |
| `no_travel` | 4 | `>= 55` | `> 1.00` (exactly 1.00 is `severe`) | `> 3.0` (exactly 3.0 is `severe`) |

### Load rules (wind only)

Applied to the wind classification using the raw wind speed and load weight; thresholds are strict:

| Wind speed | Load condition | Adjusted wind risk | Rule ID (`load_rule_applied`) |
|---|---|---|---|
| `>= 55 mph` | any load | `no_travel` | `wind_55_plus_any_load` |
| `45 <= wind < 55 mph` | `load > 30,000 lb` | `no_travel` | `wind_45_to_54_load_over_30000` |
| `35 <= wind < 45 mph` | `load > 40,000 lb` | `severe` | `wind_35_to_44_load_over_40000` |

- A load of exactly **30,000 lb** does not trigger the 45–54 mph rule; a load of exactly **40,000 lb** does not trigger the 35–44 mph rule.
- Load rules are **never** applied to rain or snow. No other load rules are implemented.
- The base (load-unaware) wind classification and the adjusted wind classification are both stored (`wind_risk`, `wind_risk_with_load`), as are the overall base and final overall risk levels (`base_risk_level`, `risk_level`). A load rule can never reduce a risk classification.

### Combining conditions at a checkpoint (A1)

A checkpoint's overall risk is the **maximum severity** among the final wind classification (after load rules), rain classification and snow classification. No averaging or weighting between conditions is used. `risk_basis` lists every condition tied at the final maximum (e.g. `["wind"]` or `["rain", "snow"]`); `base_risk_basis` does the same using base wind. This is documented as assumption **A1**.

### Checkpoint risk calculation

1. Match the checkpoint ETA to the closest hourly forecast slot for that coordinate (ties resolve to the later slot, **A5**). A slot more than one hour away is not a usable forecast for that time, so it is treated as missing rather than clamped or extrapolated.
2. If a usable slot exists and wind, rain and snow are all present, classify with the rules above using the trip's `load_weight_lbs`.
3. If no usable slot exists or any of the three values is missing, the checkpoint is `no_travel` with `risk_basis: ["missing_weather"]`, `weather.status: "unavailable"`, all individual condition risks `null`, and no load rule (**A3**). Missing weather is never treated as safe.
4. `risk_score` is the score of the final level: low 0, moderate 1, high 2, severe 3, no_travel 4.

### Checkpoint placement and ETA

- Checkpoints are placed along the actual route geometry (GeoJSON LineString), not a straight line. Cumulative haversine distance along the polyline is scaled to the provider's reported driving distance so checkpoint distances match route distance.
- Distances are `0, interval, 2*interval, ...` miles, with the destination always the final checkpoint. A regular checkpoint within `TRIP_MIN_CHECKPOINT_SEPARATION_MILES` (0.5 mi) of the destination is dropped in favour of the destination, so there are no duplicate or near-duplicate checkpoints.
- Interval choices are `10`, `25` or `50` miles (`checkpoint_interval_miles`, default 25).
- ETA at distance `d` on a route of distance `D` and duration `T` is `departure_time + (d / D) * T`. Weather is evaluated at this ETA, not at request time.
- Coordinates at each checkpoint come from linear interpolation along the geometry segment containing `d`.

### Distance-weighted aggregation (A2)

Each checkpoint receives a **midpoint / Voronoi cell weight** (`segment_length_miles`, `represented_miles`) over the route distance. For checkpoint distances `0 = d0 < d1 < ... < dn = D`:

- origin weight `w0 = d1 / 2`;
- interior checkpoint weight `wi = (d(i+1) - d(i-1)) / 2`;
- destination weight `wn = (D - d(n-1)) / 2`.

The weights sum exactly to the route distance `D`, regardless of interval or partial end segments. Risk miles are **distance-based**, not checkpoint-count × interval:

- `risk_miles[level] = sum(w_i for checkpoints whose final risk is level)`, rounded to 2 decimals;
- `checkpoint_counts[level]` = number of checkpoints classified as level;
- `max_risk_level` = most severe checkpoint level;
- `average_risk_score = sum(score(level_i) * w_i) / D`, rounded to 4 decimals (**A2**, proposed score scale above);
- `weather_data_complete` = true only when no checkpoint used missing weather;
- `missing_weather_checkpoints`, `load_rule_adjusted_checkpoints`, `total_checkpoints` and `total_represented_miles` are reported for transparency.

`total_represented_miles` equals the sum of checkpoint weights (the route distance), and `risk_miles` sums to route distance.

---

## Recommendation methodology

Implemented in `apps/recommendations/services/recommendation_engine.py` and `route_scoring.py`.

### Eligibility (A4)

A route is flagged `has_no_travel_conditions: true` and is **ineligible** for recommendation if it has any No-Travel miles. Eligible routes are always ranked ahead of ineligible routes. If at least one eligible route exists, the recommended route is the highest-ranked eligible route. If **every** available route contains No-Travel conditions, no route is recommended: `status = "no_safe_route"`, `available = false`, `recommended_route_id = null`, `decided_by = null`, `all_routes_have_no_travel = true`, and the trip `status` is `no_safe_route`. All routes are still returned and ranked. This is assumption **A4**.

### Priority order

Among eligible routes, compare lexicographically and stop at the first difference:

1. **Fewest Severe-risk miles** (`severe_miles`)
2. **Fewest High-risk miles** (`high_miles`)
3. **Lowest average risk score** (`average_risk_score`)
4. **Shortest travel time** (`duration_minutes`)

Safety criteria always dominate travel time: a faster route with more Severe or High miles, or a worse average risk score, never beats a safer route. Travel time is consulted only when criteria 1–3 are tied.

### Precision and tie-break (A6)

Criteria are compared at the precision at which they are reported: miles are rounded to 2 decimals, average risk score to 4 decimals, duration to 2 decimals. This prevents floating-point noise from silently deciding a comparison. If all four criteria are equal, the route returned earlier by the provider (lower `alternative_index`) wins deterministically (`decided_by: "tie_break"`). If only one route is eligible, `decided_by: "only_eligible_route"`; with no eligible routes, `decided_by: null`.

Rankings of ineligible routes (when a recommendation exists or not) use the same criteria order followed by `alternative_index`.

### Response explanation

`decided_by` is one of `severe_miles`, `high_miles`, `average_risk_score`, `duration_minutes`, `tie_break`, `only_eligible_route`, or `null`. `reason` is a human-readable sentence explaining the decision and, where applicable, says that other routes contain No-Travel conditions. `rankings` lists all routes in ranked order with `eligible`, `priority_group` (`eligible` or `contains_no_travel`) and `is_recommended`. `comparisons` reports each route's metrics, `delta_vs_recommended` relative to the baseline (recommended route, or top-ranked route when none is recommended), and a summary sentence; comparison values are informational and never affect the ranking. `no_travel_route_ids` lists all flagged routes.

---

## Heatmap and forecast methodology

### Corridor sampling

- Each route in the trip is sampled along its real geometry every `HEATMAP_SAMPLE_SPACING_MILES` (default 25 mi), including the origin and destination.
- If `HEATMAP_LATERAL_OFFSET_MILES > 0` (default 25 mi), each centerline sample also produces points offset perpendicular to the local route bearing at `-lateral` and `+lateral` miles, approximating a corridor around the route.
- All points are deduplicated by rounded coordinate key (`WEATHER_COORDINATE_PRECISION`, default 3 decimal places) and capped at `HEATMAP_MAX_CORRIDOR_CELLS` (default 400). If the cap is reached, later samples are skipped.
- Cells are stored per trip as `CorridorCell` rows with a `cell_key`, coordinates and a 49-entry `hours` array (offsets `0..48`). The array stores raw, complete weather values in canonical units or marks the hour `unavailable`; it never stores fabricated values.

### Forecast time base (A5)

- `base_time` is the trip's `departure_time` (UTC), and `hour_offsets` is `0..48` inclusive (49 hourly steps).
- Offset `h` targets `departure_time + h hours`. The weather matched for that target is the closest hourly provider slot within one hour (ties resolve to the later slot). The slot's own `forecast_time` is reported for every matched entry, so a target that used an adjacent hour is visible; a target more than one hour from every returned slot has no usable forecast.
- The corridor is fetched in one batched weather lookup covering all corridor cells and the full 0–48h range, using the same weather cache/batching as checkpoints. Hours beyond the provider horizon or not returned by the provider are stored as unavailable with `forecast_time: null` (no clamping to distant edge data and no extrapolation).

### Load-aware classification on read

`CorridorCell.hours` stores raw matched weather only. `HeatmapService` classifies each cell/hour on read using the trip's `load_weight_lbs` and the same `RiskCalculator` as checkpoints, so heatmap colors and checkpoint risk agree for the same conditions. Unavailable hours return `weather: null` and a fail-safe `no_travel` risk with `risk_basis: ["missing_weather"]`, `risk_score: 4`.

### Eager vs lazy build and caching

- With `BUILD_HEATMAP_ON_TRIP_CREATE=True` (default), the corridor is built immediately after the trip is committed, best-effort. Success sets `analysis_metadata.heatmap` to `{"status": "ready", "cell_count": N, "built_during": "trip_creation", "forecast_horizon_hours": 48}`. A failure (e.g. provider timeout) does **not** fail the trip; metadata records `status: "unavailable"`, `error_code` and a message that it will be built on first request.
- If no cells exist when `/heatmap/` or `/forecast/` is first requested, `HeatmapService` builds them lazily and updates `analysis_metadata.heatmap` to `{"status": "ready", "cell_count": N, "built_during": "first_request", "forecast_horizon_hours": 48}`. Basic statuses returned by trip creation are `{"status": "pending"}` when eager build is disabled.
- Persisted cells serve all later heatmap/forecast requests without provider calls. Weather observations are also reused through the DB cache TTL. If a lazy build fails due to a provider error, the error is mapped to the standard `502`/`503`/`504` envelope.

### Heatmap payload shapes

- Full heatmap (`GET /heatmap/` without `hour_offset`): `trip_id`, `base_time`, `forecast_horizon_hours` (48), `hour_offsets` (0..48), `load_weight_lbs`, `cell_count`, `risk_legend`, `selection: null`, and `cells` where each cell has `cell_id`, `cell_key`, `latitude`, `longitude`, `hours` (49 entries).
- Selected snapshot (`GET /heatmap/?hour_offset=N`): the same base fields plus `selection`, `risk_summary` and `cells`; each cell has `hour_offset`, `forecast_time`, `weather_status`, `weather` and `risk` (no nested `hours`).
- Forecast (`GET /forecast/?hour_offset=N`, required): `trip_id`, `base_time`, `load_weight_lbs`, `cell_count`, `selection`, `risk_summary`, `cells`.
- `selection`: `hour_offset`, `target_time`, `available_cells`, `unavailable_cells`.
- `risk_summary`: `cells_by_risk_level` (counts for all five levels), `available_cells`, `unavailable_cells`.

The structure is directly renderable by a map layer: one heat point per cell per selected hour with `[latitude, longitude]`, risk level/score, and weather values.

---

## Data model and persistence

All primary keys are internal auto-increment integers; API-exposed entities also have a unique indexed UUID `public_id` (exposed as `id`). All tables have `created_at` and `updated_at`. All timestamps are stored in UTC.

| Model | App | Key fields | Relationships / constraints |
|---|---|---|---|
| `Trip` | trips | `public_id` (UUID, unique, indexed); origin/destination query, label, latitude, longitude, geocoded flag; `departure_time` (indexed); `load_weight_lbs` (decimal 2 dp); `checkpoint_interval_miles`; `status` (`completed` / `no_safe_route`); `providers`; `analysis_metadata`; `recommendation_status`, `recommendation_reason`, `recommendation_decided_by`, `recommendation_details`; `recommended_route` FK | `recommended_route -> Route` is `SET_NULL`; indexes on `status + created_at`, `departure_time`; ordering newest first |
| `Route` | trips | `public_id` (UUID); `provider_route_id`; `alternative_index`; `rank`; `label` ("Route N"); `is_recommended`; `has_no_travel_conditions`; `geometry` (GeoJSON LineString); `encoded_polyline`; `bounds`; `distance_miles`; `duration_seconds`; `eta`; `provider_summary` | FK `trip -> Trip` **CASCADE** (`related_name="routes"`); unique `(trip, alternative_index)`; index `(trip, rank)`; ordering `trip_id, alternative_index` |
| `Checkpoint` | trips | `sequence`; `distance_from_origin_miles`; `segment_length_miles` (Voronoi weight); `latitude`; `longitude`; `estimated_arrival_time`; `is_destination`; weather snapshot (`weather_status`, `forecast_timestamp`, `wind_speed_mph`, `rain_inches_per_hour`, `snow_inches_per_hour`, `weather_code`); risk details (`wind_risk`, `wind_risk_with_load`, `rain_risk`, `snow_risk`, `base_risk_level`, `risk_level`, `load_rule_applied`, `risk_basis`, `base_risk_basis`) | FK `route -> Route` **CASCADE** (`related_name="checkpoints"`); FK `weather -> WeatherObservation` `SET_NULL` (`related_name="checkpoints"`); unique `(route, sequence)`; indexes `(route, sequence)`, `risk_level` |
| `RouteRiskSummary` | trips | `risk_miles`; `checkpoint_counts`; `total_checkpoints`; `average_risk_score`; `max_risk_level`; `total_distance_miles`; `duration_seconds`; `eta`; `weather_data_complete`; `missing_weather_checkpoints`; `load_rule_adjusted_checkpoints`; `total_represented_miles` | One-to-one FK `route -> Route` **CASCADE** (`related_name="risk_summary"`) |
| `CorridorCell` | trips | `public_id` (UUID); `cell_index`; `cell_key`; `latitude`; `longitude`; `hours` (JSON list of 49 hourly entries) | FK `trip -> Trip` **CASCADE** (`related_name="corridor_cells"`); unique `(trip, cell_key)`; ordering `trip_id, cell_index` |
| `WeatherObservation` | weather | `public_id` (UUID); `provider`; `coordinate_key`; `latitude`; `longitude`; `forecast_time`; `wind_speed_mph`; `rain_inches_per_hour`; `snow_inches_per_hour`; `weather_code`; `fetched_at` | Unique `(provider, coordinate_key, forecast_time)`; indexes on `coordinate_key`, `forecast_time`, `fetched_at`; rows with `None` values are preserved so "fetched but unavailable" differs from "never fetched" |

Deletion behaviour:

- Deleting a `Trip` cascades to its `Route`s, `CorridorCell`s; deleting a `Route` cascades to its `Checkpoint`s and `RouteRiskSummary`.
- `Checkpoint.weather` uses `SET_NULL`, and `WeatherObservation` rows are an independent, shared forecast cache keyed by provider/coordinate/hour; they are not deleted when a trip or checkpoint is deleted.
- `Trip.recommended_route` uses `SET_NULL` to avoid a circular delete dependency.
- Trip persistence is atomic: all routes, checkpoints and summaries are created inside one transaction after external calls succeed. Failures in routing, geocoding or checkpoint weather leave no partial trip rows.

The admin site registers the models for inspection.

---

## Validation, errors and status codes

### Input validation (`POST /api/v1/trips/`)

- Missing required fields (`origin`, `destination`, `departure_time`, `load_weight_lbs`) return `400` with field errors.
- `departure_time` must be valid ISO 8601 and include a timezone (`Z` or offset); naive datetimes are rejected. Valid offsets (e.g. `+02:00`) are converted to UTC.
- Departures older than `now - 60 s` are rejected ("in the past"). Departures beyond `now + (WEATHER_FORECAST_DAYS - 1)` days are rejected as beyond the forecast horizon.
- `checkpoint_interval_miles` must be `10`, `25` or `50` (default `25`).
- `load_weight_lbs` must be numeric from `0.01` to `1,000,000` inclusive.
- Coordinates must be finite numeric WGS84 values (`latitude` -90..90, `longitude` -180..180) when supplied as `{latitude, longitude}`. Address inputs must be non-empty strings (max 300 chars). Coordinates and query strings are two accepted forms; no mixed form is required.
- Origin and destination must differ: identical query strings (case-insensitive) and identical coordinates are rejected at serialization; geocoded points closer than `0.05` miles are rejected by the analysis service.
- Validation failures make no routing or weather calls and persist nothing.

### Error codes and HTTP statuses

| HTTP | `error.code` | When |
|---:|---|---|
| 400 | `validation_error` | Serializer/field validation, invalid `hour_offset`, geocoding miss (`details.origin`/`destination` location error) |
| 400 | `location_not_found` | Only from service-level `LocationNotFoundError` without a field context; API resolution includes the field and maps to `validation_error` |
| 404 | `not_found` | Unknown/malformed trip or route UUID, unknown URL |
| 429 | `throttled` (DRF) in error envelope | DRF anonymous throttle exceeded |
| 500 | `internal_error` | Unexpected server error (details logged, never exposed) |
| 502 | `provider_error`, `invalid_route_geometry` | Provider returned invalid JSON/response or unusable geometry; request rejected by provider with non-retryable 4xx |
| 503 | `provider_unavailable`, `provider_rate_limit`, `provider_not_configured` | Connection failure/prolonged 5xx, rate limit, missing configuration such as absent `ORS_API_KEY`; `Retry-After` header when known |
| 504 | `provider_timeout` | External request timed out after retries |

Every response — including 404/500 from URL resolution or unhandled errors — uses `{"error": {"code", "message", "details"}}`. External provider failures during trip creation abort the trip without persisting anything. Eager heatmap failures are the exception: they are recorded in `analysis_metadata.heatmap` and do not fail trip creation; a later explicit heatmap/forecast request may still return a provider error if its lazy build fails.

---

## Caching, performance and resilience

- **Geocoding cache:** Django cache keyed by provider and normalised query, TTL 24 h by default, reducing external calls for repeated locations.
- **Weather cache:** `WeatherObservation` rows keyed by `(provider, coordinate_key, forecast_time)` with fresh window `WEATHER_OBSERVATION_CACHE_TTL_MINUTES` (default 60). A cached coordinate is reused only if fresh rows exist for every expected hour in the requested window; otherwise it is fetched again. Rows with missing values are kept so repeated lookups do not refetch known-unavailable slots within TTL.
- **Deduplication:** rounding coordinates to `WEATHER_COORDINATE_PRECISION` (3 dp) deduplicates checkpoint and corridor points; identical points are fetched once per request. Checkpoint analysis uses one batched lookup for all routes; corridor building uses one batched lookup for 0–48h across unique cells.
- **Batching:** Open-Meteo requests are split into batches of at most `OPEN_METEO_REQUEST_BATCH_SIZE` (50) coordinates.
- **Corridor reuse:** once `CorridorCell` rows exist they are reused for every heatmap and forecast request; no provider calls are made on read unless a lazy build is needed.
- **Eager/lazy heatmap:** building on trip creation is best-effort; failure degrades gracefully and the first heatmap/forecast request retries lazily.
- **HTTP resilience:** connect/read timeouts; bounded retries with exponential backoff for timeouts, connection errors, 429 and 5xx; `Retry-After` capped; provider error mapping described above.
- **Throttling:** DRF anonymous throttle at `API_THROTTLE_RATE` (default `120/min`).
- **Logging:** JSON logs from `apps.core.log_formatters.JsonFormatter` include request ID, method, path, status, duration and provider/event fields. Request bodies, query strings, headers and credentials are never logged. Unhandled exceptions log tracebacks server-side only.
- **No background processing:** everything is synchronous in the request; there is no Celery/Redis dependency.

---

## Methodology assumptions A1–A6

These are the explicit proposals required because the specification leaves the following details open. They are implemented as defaults, are surfaced verbatim in the `assumptions` array of every trip detail response, and are centralised in `apps/trips/methodology.py` (version `1.0`). Code constants (`TRIP_MIN_CHECKPOINT_SEPARATION_MILES`, `WEATHER_COORDINATE_PRECISION`, `HEATMAP_MAX_CORRIDOR_CELLS`, etc.) and the scoring map in `apps/risk_engine/rules.py` are the configurable points.

| ID | Topic | Adopted decision |
|---|---|---|
| **A1** | Combining multiple weather conditions at one checkpoint | Overall checkpoint risk is the **most severe** of wind (after load adjustment), rain and snow. No averaging or weighting between conditions. Base wind risk and base overall risk are stored alongside the final risk, and `risk_basis` lists every condition tied at the maximum. |
| **A2** | Numerical average risk score | Scores: `low=0, moderate=1, high=2, severe=3, no_travel=4`. Route `average_risk_score` is the distance-weighted mean using checkpoint midpoint/Voronoi weights, rounded to 4 decimals. Risk miles are the sum of those weights grouped by final level, rounded to 2 decimals. The score is also used to order the heatmap legend. |
| **A3** | Missing or incomplete weather | Never treated as safe. If a checkpoint has no matched forecast slot, or any of wind/rain/snow is `None`, it is classified `no_travel`, `weather.status="unavailable"`, `risk_basis=["missing_weather"]`, with no load rule. Missing hours in corridor cells are also `no_travel` / unavailable and no data is fabricated beyond the provider horizon. |
| **A4** | Routes containing No Travel | Any route with No-Travel miles is flagged `has_no_travel_conditions=true` and is ineligible for recommendation while an eligible route exists. If all routes contain No-Travel conditions, no route is recommended (`recommendation.status="no_safe_route"`, `recommended_route=null`); all routes remain returned and ranked. |
| **A5** | Forecast timestamp matching and heatmap time base | Each checkpoint ETA and corridor hour is matched to the closest hourly forecast slot within one hour (`MAX_FORECAST_MATCH_GAP`); ties resolve to the later slot. A slot more than one hour away is not a usable forecast, so the target is treated as missing weather (fail-safe `no_travel`/unavailable) rather than clamped or extrapolated. Heatmap offsets `0..48` are relative to `departure_time` (offset 0 = departure time). |
| **A6** | Deterministic comparison and tie-break | Recommendation compares the four criteria lexicographically using values at reported precision (miles 2 dp, average score 4 dp, duration minutes 2 dp). If all four are equal, the route with the lower provider `alternative_index` (returned earlier) wins. |

Additional documented defaults that follow from these assumptions:

- Checkpoints are placed at exact multiples of the interval along route driving distance; a regular checkpoint within 0.5 mi of the destination is replaced by the destination checkpoint instead of creating near-duplicate points.
- ETA interpolation is linear in distance over the provider's total duration.
- Heatmap classification is computed at read time so it always uses the trip's actual load weight; stored corridor data holds only raw weather values and availability status.
- Geocoding uses the top provider result (limit 1) and caches successes for 24 h.
- The trip request is rejected if its departure is beyond the forecast validation horizon, rather than accepting a trip that cannot be evaluated.

---

## Tests

Tests are self-contained and use deterministic in-memory fakes for routing, geocoding and weather providers. **No external or paid API calls are made by the test suite.** Run with the test settings (fast hashers, throttling disabled, locmem cache, placeholder provider keys, `BUILD_HEATMAP_ON_TRIP_CREATE=True` by default, overridden per test class where needed):

```bash
cd backend
source .venv/bin/activate

# Full suite
python manage.py test --settings=config.settings.test

# Per app
python manage.py test apps.core --settings=config.settings.test
python manage.py test apps.routing --settings=config.settings.test
python manage.py test apps.weather --settings=config.settings.test
python manage.py test apps.risk_engine --settings=config.settings.test
python manage.py test apps.recommendations --settings=config.settings.test
python manage.py test apps.trips --settings=config.settings.test
```

Coverage map:

| Test module | Focus |
|---|---|
| `apps/risk_engine/tests/test_rules.py` | Every wind/rain/snow classification and exact boundary; load rules at exact and just-over thresholds, any load ≥55, rule never reduces risk, load rules do not alter rain/snow; A1 combination and basis; missing weather assessment; distance-weighted aggregation and Voronoi weights |
| `apps/recommendations/tests/test_recommendation.py` | Lexicographic priority order, travel time never outweighing safety, rounding precision, deterministic tie-break, all-No-Travel `no_safe_route`, rankings/comparisons/reasons |
| `apps/routing/tests/test_openrouteservice.py`, `test_osrm.py`, `test_routing_service.py` | ORS/OSRM request params, target clamping, ORS 100 km fallback + limitation, duplicate removal, malformed geometry, no fabricated routes, provider errors |
| `apps/routing/tests/test_geocoding.py`, `test_route_processing.py`, `test_checkpoint_service.py` | Photon/Nominatim parsing, geocoding cache and errors; haversine/interpolation/polyline; checkpoint placement, ETAs, destination handling, no duplicates, weights sum to distance |
| `apps/weather/tests/test_open_meteo.py`, `test_weather_service.py`, `test_corridor_heatmap.py` | Open-Meteo request/response parsing, single vs list payloads, unit conversions, missing values remain None, unmatched counts/units errors; DB cache freshness/TTL, horizon cap, nearest-slot tie-to-later, one-hour matching gap, batched dedupe; corridor sampling/dedupe/cap, 0–48h persistence, hours beyond the returned provider horizon stored as unavailable, heatmap/forecast payloads and lazy build |
| `apps/core/tests/test_http.py`, `test_operations_endpoints.py` | Retry/backoff/Retry-After/timeouts, no credentials in messages, health check flags, schema paths, Swagger/Redoc, JSON 404 envelope |
| `apps/trips/tests/test_trip_api.py` | End-to-end API: create/detail/list, 3 alternatives, checkpoint intervals 10/25/50, ETAs, risk miles, ranking, all-No-Travel and partial No-Travel, missing/incomplete weather, load rules, geocoding + cache, validation errors, provider errors and no partial persistence, fewer than 3 routes, 404s, pagination, checkpoints/risks/recommendation endpoints, lazy/eager heatmap, selected-hour forecast, invalid `hour_offset` |

Latest run summary: **201 tests passed** (`python manage.py test --settings=config.settings.test`), `manage.py check` clean, `makemigrations --check --dry-run` reports no changes, and OpenAPI schema validation passes. Counts per app: core 19, routing 53, weather 55, risk_engine 24, recommendations 16, trips 34.

### Regenerating the OpenAPI schema

```bash
cd backend
python manage.py spectacular --validate --file docs/openapi.yaml --settings=config.settings.test
```

The live schema is also served at `/api/schema/`. The `--validate` run completes with no warnings.

---

## Known limitations and external API requirements

### External services and account requirements

- **OpenRouteService API key is required** when `ROUTING_PROVIDER=openrouteservice` (the default) for routing (`ORS_API_KEY`) and for the default Photon geocoder (same HeiGIT key via `PHOTON_API_KEY` or fallback to `ORS_API_KEY`). Without it, trip creation fails with `503 provider_not_configured` and the health endpoint reports `configured.routing_api_key: false`. For keyless local demos, `ROUTING_PROVIDER=osrm` with `GEOCODING_PROVIDER=nominatim` uses public keyless services; the OSRM demo server has no SLA and is not for production, and OSRM does not model truck-specific restrictions. The provider adapters are covered by mocked HTTP/unit tests.
- **OpenRouteService hosted alternative limit:** public hosted alternative routing only works for trips of roughly 100 km or less. Longer trips receive only the primary route, with the reason recorded in `analysis_metadata.provider_limitations`. OpenRouteService also caps `target_count` at 3 including the primary route, so three alternatives is the maximum. Shorter trips can still return one or two routes depending on the provider's road network; the API reports the actual count and never duplicates routes.
- **ORS host dependency:** the backend targets the current HeiGIT host (`https://api.heigit.org`) because `api.openrouteservice.org` was shut down on 2026-11-24. If HeiGIT changes its API path or auth scheme, update `apps/routing/services/providers/openrouteservice.py` and the related base URLs in settings.
- **Photon / Nominatim:** Photon depends on the HeiGIT key and the current `/photon/v1` path; old Pelias paths are deprecated. Nominatim is keyless but subject to the OSM usage policy, requires a descriptive `User-Agent` with real contact details, and has no SLA — use caching and low request rates. Geocoding ambiguity is resolved by taking the top result; users should supply a more specific address or coordinates for ambiguous places.
- **Open-Meteo horizon:** forecasts cover roughly 16 days including today (`WEATHER_FORECAST_DAYS=16`). Trip departures beyond `now + 15 days` are rejected at validation. Checkpoints or heatmap hours whose ETA/offset falls outside the provider's returned horizon become fail-safe `no_travel`/unavailable rather than being extrapolated. The free endpoint is for non-commercial use; commercial deployments must use the customer endpoint and key.
- **Provider behaviour can change:** retry, rate-limit and unit handling are defensive, but any upstream schema/unit change may require adapter updates.

### Application limitations

- **No frontend** is included in this phase; the React app is intentionally not started.
- **No authentication/authorisation** is implemented in Phase 1; the API is public aside from anonymous throttling. Add authentication before exposing it in an untrusted production environment.
- **SQLite and local-memory cache:** SQLite is suitable for development and moderate load, not high write concurrency. `LocMemCache` is per-process, so geocoding cache entries and DRF throttle counters are not shared across multiple Gunicorn workers. Weather observations are database-backed and therefore shared, but a shared cache backend would be needed for global geocoding/throttle state in a multi-worker deployment without introducing Celery/Redis into this phase.
- **Synchronous analysis:** trip creation makes several dependent external calls (geocoding up to two, routing once or twice on alternative fallback, one or more weather calls, plus optional eager heatmap). Worst-case latency is bounded by provider timeouts and retries; no async job queue exists by design.
- **Eager heatmap cost:** with defaults (25-mile spacing and ±25-mile offsets across up to 3 routes), building the corridor can add many coordinates and a second weather lookup during `POST /trips/`. It is batched and cached, and can be disabled with `BUILD_HEATMAP_ON_TRIP_CREATE=False` for lazy building; `HEATMAP_MAX_CORRIDOR_CELLS` (default 400) bounds memory and provider load.
- **OpenRouteService route summary/instructions:** route geometry, distance, duration and provider summary are stored; turn-by-turn instructions are not requested or returned.
- **Test fixture vs live numbers:** API examples in this README come from deterministic fake-provider fixtures, so route distances and weather values are illustrative; live values depend on the providers.
- **Assumptions A1–A6 are proposals:** they are documented, configurable in code, exposed through the API, and should be confirmed against operational policy before production use (especially the No-Travel ineligibility policy, the risk score scale and the fail-safe missing-weather policy).
