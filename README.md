# Weather-Aware Truck Routing

A full-stack web application that helps a truck driver choose the safest route based on
weather, load weight and travel time.

- **Backend** — Django 4.2 + Django REST Framework, modular class-based architecture
  (`backend/`). Generates up to 3 routes, samples weather every 10 / 25 / 50 miles at the
  truck's estimated arrival time, applies load-aware risk rules, recommends the best
  route and builds a 0–48 h corridor weather heatmap.
- **Frontend** — React 19 + TypeScript + Vite + Tailwind CSS + Leaflet (`Frontend/`).
  Trip planner, analysed trip workspace with map / route comparison / checkpoints /
  forecast timeline / heatmap, and trip history.

Detailed documentation lives in [`backend/README.md`](backend/README.md) and
[`Frontend/README.md`](Frontend/README.md).

---

## Quick start with Docker Compose

Everything needed to run the app (Python, Django, Node, nginx) is installed inside the
images — no project dependencies are required on the host.

**Prerequisites:** Docker Engine with Docker Compose v2 (`docker compose version`).

```bash
# 1. From the repository root, create your local environment file
cp .env.example .env

# 2. Edit .env and set at least ORS_API_KEY (required for live routing/geocoding)
#    Everything else has working defaults for local Docker use.

# 3. Build the images and start both services
docker compose up --build -d

# 4. Follow logs (optional)
docker compose logs -f
```

Open:

| Service | URL |
| --- | --- |
| Web app (nginx) | http://localhost:8080 |
| Backend API health | http://localhost:8000/api/v1/health/ |
| Swagger UI (proxied through nginx) | http://localhost:8080/api/docs/ |
| Swagger UI (backend directly) | http://localhost:8000/api/docs/ |

Check container health:

```bash
docker compose ps
```

Stop the stack:

```bash
docker compose down          # keeps the SQLite data volume
docker compose down -v       # also removes the SQLite data volume (fresh start)
```

### How the containers talk to each other

```
Browser ──► frontend (nginx :80, published as :8080)
              ├── /            → React production build (SPA fallback to index.html)
              ├── /api/…       → reverse proxy to http://backend:8000 (Docker network "spotter")
              ├── /static/…    → reverse proxy to http://backend:8000 (Swagger UI assets)
              └── /assets/…    → cached hashed Vite assets

Browser ──► backend (gunicorn :8000, published as :8000)  [optional direct API access]
```

- The frontend image is built with `VITE_API_BASE_URL=/api/v1` by default, so the browser
  makes same-origin requests to nginx and **no CORS configuration is needed**.
- If you want the browser to call the backend directly instead, set an absolute URL in
  `.env` before building, for example `VITE_API_BASE_URL=http://localhost:8000/api/v1`,
  and make sure the frontend origin is listed in `CORS_ALLOWED_ORIGINS`.
- `backend` waits on its Django migration entrypoint and a health check
  (`/api/v1/health/`) before `frontend` starts.
- SQLite data is persisted in the named volume `backend_data` mounted at `/app/data`
  (`SQLITE_PATH=/app/data/db.sqlite3` is set by Compose).
- The backend image runs as an unprivileged user; the frontend runtime is nginx serving
  the production Vite bundle. Both images include `HEALTHCHECK` directives.

### Rebuilding after configuration changes

`VITE_API_BASE_URL` is a **build-time** value baked into the frontend bundle. After
changing it, rebuild the frontend:

```bash
docker compose build frontend
docker compose up -d
```

Other backend environment variables are read at container start — `docker compose up -d`
recreates the backend with the new values.

---

## Environment variables

[`.env.example`](.env.example) at the root documents every variable accepted by the
Compose stack (ports, Django, CORS, routing, geocoding, weather, heatmap, gunicorn).

- Copy it to `.env`; **never commit `.env`** (it is git-ignored).
- `ORS_API_KEY` is the recommended value for live trip analysis. Get a free key at
  <https://account.heigit.org>. It is used for both OpenRouteService routing and Photon
  geocoding by default. Open-Meteo weather needs no key on its public non-commercial
  endpoint.
- For a keyless demo/development setup, set `ROUTING_PROVIDER=osrm` and
  `GEOCODING_PROVIDER=nominatim` (both default to keyless public endpoints). The public
  OSRM demo server is shared infrastructure and is not intended for production traffic;
  set `GEOCODING_USER_AGENT` to a descriptive value with contact details for Nominatim.
- If the selected providers are not configured (for example `ORS_API_KEY` is empty while
  `ROUTING_PROVIDER=openrouteservice`), the app still starts and the UI loads, but
  submitting a trip fails with a clear provider-configuration error from the backend.
- For local runs outside Docker, copy `backend/.env.example` → `backend/.env` and
  `Frontend/.env.example` → `Frontend/.env`; see the sub-project READMEs for details.

---

## Running without Docker (development)

Requires Python 3.12+ and Node.js 20+.

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # set SECRET_KEY and ORS_API_KEY
python manage.py migrate
python manage.py runserver 127.0.0.1:8000

# Frontend (another terminal)
cd Frontend
npm ci
cp .env.example .env        # VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1
npm run dev                 # http://127.0.0.1:5173
```

Local development CORS allows `http://localhost:5173` and `http://127.0.0.1:5173` by
default. See [`backend/README.md`](backend/README.md) for the API reference and
[`Frontend/README.md`](Frontend/README.md) for frontend architecture, scripts and UX
notes.

---

## Tests

```bash
# Backend test suite (Django test runner)
cd backend
python manage.py test

# Frontend type-check and production build
cd Frontend
npm run typecheck
npm run build
```

The backend tests cover the risk engine, routing/weather/geocoding adapters, trip
creation and persistence, recommendation logic, heatmap/forecast endpoints, operations
endpoints and architectural constraints; all external providers are mocked. The frontend
production build is type-checked and bundled by Vite.

---

## Project structure

```
.
├── docker-compose.yml        # backend + frontend services, network, volume, healthchecks
├── .env.example              # all Docker Compose environment variables (documented)
├── backend/
│   ├── Dockerfile            # python:3.12-slim → gunicorn, migrations on start
│   ├── docker-entrypoint.sh
│   ├── .dockerignore
│   ├── requirements.txt
│   ├── config/               # settings (base / development / production / test), urls, wsgi
│   └── apps/
│       ├── core/             # health check, errors, middleware, logging, pagination
│       ├── routing/          # routing providers (OpenRouteService, OSRM) + geocoders
│       ├── weather/          # Open-Meteo, corridor sampling, heatmap
│       ├── risk_engine/      # wind / rain / snow / load rules and aggregation
│       ├── recommendations/  # route ranking
│       └── trips/            # trip models, APIs, orchestration
└── Frontend/
    ├── Dockerfile            # node build stage → nginx runtime stage
    ├── nginx.conf            # SPA serving + /api and /static reverse proxy
    ├── .dockerignore
    └── src/                  # pages, components, hooks, services, types, styles
```

---

## Production notes

- For a public deployment switch `DJANGO_SETTINGS_MODULE=config.settings.production`
  and set a strong random `SECRET_KEY`, explicit `ALLOWED_HOSTS`, and HTTPS termination
  in front of the stack. `SECURE_SSL_REDIRECT` defaults to `True` in production settings.
- The Compose stack serves plain HTTP on port 8080/8000 for local use. Put a TLS
  termination proxy (or reverse proxy with HTTPS) in front for production and make sure
  `X-Forwarded-Proto` is forwarded.
- SQLite + a local-memory cache keep the stack simple and portable; for multi-replica or
  high-traffic production deployments use a shared database and cache.
- Timeouts: `gunicorn` defaults to 180 s because trip analysis may call external
  routing/weather providers; the frontend uses 90 s timeouts for long analysis requests.
- External providers: routing/geocoding use OpenRouteService / Photon (HeiGIT), weather
  uses Open-Meteo. Respect each provider's terms and usage limits.
