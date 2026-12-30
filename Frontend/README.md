# Spotter — Route Intelligence Frontend

A React + TypeScript single-page app for **weather-aware truck routing**. It lets a dispatcher plan a trip, compare up to three route alternatives checkpoint by checkpoint, inspect a 48-hour weather-risk heatmap along the corridor, and understand exactly why a route was recommended.

Every number on screen comes from the Django backend in [`../backend`](../backend) — nothing is mocked, simulated or hard-coded in the UI. When the backend cannot supply something (missing forecast coverage, unavailable weather cells, unconfigured provider keys), the interface says so instead of inventing data.

---

## Stack

| Concern | Choice |
|---|---|
| UI runtime | React 19 |
| Language | TypeScript 7 (strict, `noUnusedLocals`, `noUnusedParameters`) |
| Build tool | Vite 8 with `@vitejs/plugin-react` |
| Routing | React Router 7 (`BrowserRouter`) |
| Styling | Tailwind CSS v4 via `@tailwindcss/vite` + design tokens in `src/index.css` |
| Map | Leaflet 1.9 (imperative lifecycle, no `react-leaflet` wrapper) + OpenStreetMap raster tiles |
| Icons | `lucide-react` |
| HTTP | Native `fetch` wrapped by a small typed client (`src/services/http.ts`) |

No state-management or data-fetching library is used; server state lives in focused hooks and one small React context (backend health).

---

## Quick start

### 1. Run the backend

Follow [`../backend/README.md`](../backend/README.md). In short:

```bash
cd ../backend
source .venv/bin/activate
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Live trip creation and weather data require real provider keys in `backend/.env` (`ORS_API_KEY`, `PHOTON_API_KEY` or `GEOCODING_PROVIDER`, and `OPEN_METEO_API_KEY` when required). Check `GET http://127.0.0.1:8000/api/v1/health/` — the header's API pill in the UI surfaces the same information. The backend must allow the frontend origin in `CORS_ALLOWED_ORIGINS` (the development settings already allow `http://127.0.0.1:5173`).

### 2. Run the frontend

```bash
cd Frontend
npm install
cp .env.example .env.local   # optional when using the default URL
npm run dev
```

Open **http://127.0.0.1:5173/**.

By default the app calls `http://127.0.0.1:8000/api/v1`. To point at another backend, set `VITE_API_BASE_URL` in `.env.local` (or inline on the command line):

```bash
VITE_API_BASE_URL=http://127.0.0.1:8017/api/v1 npm run dev
```

> `.env.local` is git-ignored. Environment variables already set in the shell take precedence over `.env*` files.

---

## Environment variables

| Variable | Required | Default | Notes |
|---|---|---|---|
| `VITE_API_BASE_URL` | No | `http://127.0.0.1:8000/api/v1` | Must include the `/api/v1` prefix. Trailing slashes are stripped. It is read at dev-server start / build time. |

Only `VITE_*` variables are exposed to the browser. Never put provider keys or backend secrets in the frontend.

`API_DOCS_URL` is derived from the base URL (`/api/docs/` on the same backend origin) and powers the **API docs** link in the header.

---

## Scripts

| Command | Purpose |
|---|---|
| `npm run dev` | Start the Vite dev server on `127.0.0.1:5173` (strict port, bound to loopback). |
| `npm run build` | Type-check with `tsc --noEmit` and emit the production bundle to `dist/`. |
| `npm run preview` | Serve the built bundle on `127.0.0.1:4173` (strict port). Add `http://127.0.0.1:4173` to backend `CORS_ALLOWED_ORIGINS` when previewing against a local API. |
| `npm run typecheck` | `tsc --noEmit` only. |

---

## Routes

| Path | Page | Description |
|---|---|---|
| `/` | `PlannerPage` | Hero, trip planner form, capability cards, severity scale, recent trips, provider/data-gap strip. |
| `/trips` | `HistoryPage` | Paginated trip history (8 per page) with loading skeletons, error/empty states and refresh. |
| `/trips/:tripId` | `TripPage` | Full analysis workspace: summary header, recommendation, route comparison, synchronized map + heatmap, 48-hour forecast, checkpoint explorer, insights, methodology. |
| `*` | `NotFoundPage` | Friendly 404 with a link back to the planner. |

When a trip is created from the planner, the returned trip payload is passed through router state so the workspace renders immediately; a background revalidation still fetches the canonical trip and heatmap from the API.

---

## Architecture

```
Frontend/
├── index.html
├── public/favicon.svg
├── src/
│   ├── main.tsx                 # BrowserRouter + StrictMode bootstrap
│   ├── App.tsx                  # HealthProvider + route table
│   ├── index.css                # Design tokens, Tailwind v4 import, component classes, Leaflet/marker styles
│   ├── config/env.ts            # API base URL, docs URL, request timeouts
│   ├── types/api.ts             # TypeScript interfaces for every API payload
│   ├── constants/
│   │   ├── risk.ts              # Risk levels, palette, legends, weather layers
│   │   ├── riskRules.ts         # Client-side copies of published backend thresholds (for the methodology table only)
│   │   └── trip.ts              # Form defaults, sample trips, ranking labels, page size
│   ├── services/                # Centralised HTTP layer
│   │   ├── ApiError.ts          # Normalised error type + abort detection
│   │   ├── http.ts              # apiRequest(): URL building, timeouts, JSON parsing, error normalisation
│   │   ├── validators.ts        # Runtime response validation and narrowing to API types
│   │   ├── tripsService.ts      # /trips/ and nested route/checkpoint/risk/recommendation endpoints
│   │   ├── heatmapService.ts    # /trips/{id}/heatmap/ and /forecast/
│   │   ├── healthService.ts     # /health/
│   │   └── index.ts             # Public service barrel
│   ├── hooks/
│   │   ├── useHealth.ts         # Backend status + manual refresh
│   │   ├── useTrips.ts          # Paginated history with abort + reload
│   │   └── useTripWorkspace.ts  # Trip/heatmap fetch, route & checkpoint selection, layer/hour state, hour aggregates
│   ├── state/HealthContext.tsx  # Shares health state between header pill and planner form
│   ├── utils/
│   │   ├── format.ts            # Distance, duration, ETA, dates, numbers
│   │   ├── risk.ts              # Risk palette lookup, layer-specific risk extraction, worst-rule logic
│   │   ├── map.ts               # Route/heatmap colours, bounds helpers, lat/lng helpers
│   │   ├── planner.ts           # Form state, validation, request building, server error mapping
│   │   └── errors.ts            # User-facing error messages, field-error extraction
│   ├── components/
│   │   ├── layout/              # AppShell (header/nav/footer), HealthPill
│   │   ├── ui/                  # RiskBadge, RiskMilesBar, Spinner, StateViews (loading/empty/error)
│   │   ├── planner/PlannerForm.tsx
│   │   ├── map/TripMap.tsx      # Imperative Leaflet map, routes, checkpoint markers, heatmap cells, forecast scrubber
│   │   └── analysis/            # TripWorkspace, TripSummaryHeader, RecommendationCard, RouteList,
│   │                            # ForecastPanel, CheckpointExplorer, TripInsights, MethodologyPanel
│   └── pages/                   # PlannerPage, HistoryPage, TripPage, NotFoundPage
├── code.zip                     # Original design reference archive (not imported at runtime)
└── .env.example
```

**Layering rule:** pages compose layouts/components and read hooks; hooks call services; components never call `fetch` directly and never build URLs. All HTTP goes through `apiRequest()` in `services/http.ts`.

### Request & state flow

1. `HealthProvider` calls `GET /health/` once; `HealthPill` and the planner form consume it (`configured` flags surface missing backend provider keys).
2. `PlannerForm` validates locally (mirroring backend rules), builds a `CreateTripRequest`, posts to `/trips/`, maps any `400` field errors back to form fields (focus moves to the first invalid control), and hands the created trip to `TripPage`.
3. `useTripWorkspace(tripId)` fetches `GET /trips/{id}/` and, once the trip exists, the full `GET /trips/{id}/heatmap/` (0–48 h, all cells). Each heatmap hour is indexed locally by `hour_offset`, so scrubbing and layer switching need no extra requests. Heatmap and trip failures are isolated: a trip can still render if the heatmap fails, with an inline retry.
4. Selection state (selected route, selected checkpoint, weather layer, forecast hour) lives in `useTripWorkspace` and is shared by `TripMap`, `ForecastPanel`, `CheckpointExplorer`, `RouteList`, `TripInsights` and `TripSummaryHeader`, keeping every view synchronized.

### API endpoints consumed

| Method | Endpoint | Used by |
|---|---|---|
| `GET` | `/health/` | Header status pill, planner provider strip |
| `GET` | `/trips/?page=&page_size=` | History page, recent trips on the planner |
| `POST` | `/trips/` | Trip planner submission |
| `GET` | `/trips/{trip_id}/` | Trip workspace |
| `GET` | `/trips/{trip_id}/heatmap/` | Full 0–48 h corridor heatmap |
| `GET` | `/trips/{trip_id}/heatmap/?hour_offset=N` | Available via `fetchHeatmap(tripId, hourOffset)` |
| `GET` | `/trips/{trip_id}/forecast/?hour_offset=N` | Available via `fetchForecastSnapshot(tripId, hourOffset)` |
| `GET` | `/trips/{trip_id}/routes/`, `/routes/{route_id}/`, `/checkpoints/`, `/risk/`, `/recommendation/` | Typed service functions in `tripsService.ts` mirror the documented contract and are exported from `services/index.ts`; the workspace uses the aggregate trip payload plus heatmap to avoid redundant requests. |

All documented endpoints are available through typed functions; the aggregate workspace deliberately reads the trip + heatmap pair so the UI has a single consistent snapshot per selection.

### Data discipline

- **No hard-coded API data.** Every trip, route, checkpoint, forecast cell, recommendation and health flag originates from the Django API. The only static domain data are published labels, colours and threshold tables used to *explain* backend rules and the sample trip shortcuts in the planner (which only prefill the form — the backend still geocodes and analyses).
- **Runtime validation.** `services/validators.ts` checks every response shape before it reaches components; malformed payloads become a readable "unexpected response" error rather than a blank screen.
- **Loading / error / empty states.** Every asynchronous surface has explicit states: initial skeletons, retryable error panels, offline messaging ("Unable to reach the backend API…"), empty history, empty heatmap ("No forecast"), trips without route alternatives, and "no safe route" recommendations.
- **Timeouts & cancellation.** Requests use `AbortController` on unmount/param change; short calls time out at 20 s, health at 8 s, and long-running trip creation / heatmap generation at 90 s.
- **Error normalisation.** Non-2xx responses are parsed for DRF `detail` / field errors and surfaced consistently via `ApiError` and `describeError()`.
- **No secrets.** The client only knows the public API base URL.

---

## Design system & visual language

- **Brand:** Spotter — deep teal ink (`#073f49` / `#052e34`), brand teal (`#0e7c71`), warm paper background (`#f3f7f5`), white cards with soft teal-tinted shadows and generously rounded corners.
- **Risk palette (semantic, consistent across map, badges, bars, charts and checkpoints):**
  `Low #15966b` · `Moderate #e6ac25` · `High #ed7933` · `Severe #d94950` · `No Travel #802c47` · `No forecast / unavailable #94a3b8`.
- **Typography:** Inter / system sans stack with tight tracking on headings, small uppercase eyebrow labels, and tabular numerals for metrics.
- **Route palette:** recommended route teal with a soft white casing; alternatives use distinct blue, violet and warm-brown tones with A/B/C badges by `alternative_index`. The selected route is drawn heavier; unselected routes and their checkpoints are muted but remain visible and clickable.
- **Layout:** sticky two-row header on small screens; responsive CSS grid (single column on mobile, two columns at `lg`/`xl` breakpoints on the trip workspace).

---

## Key UX behaviours

- **Planner** — address or WGS84 coordinate modes for origin/destination (with optional labels), local departure picker constrained to the backend forecast window, load weight with quick reset, checkpoint interval chips (10/25/50 mi), sample-trip chips, client-side validation with inline messages, server field-error mapping and a "provider keys missing" hint when `/health/` reports unconfigured providers.
- **Recommendation card** — shows the chosen route, rank, deciding criterion, reason, severe+high miles, average risk score, travel time, ETA, ranking priority chips and a **Show on map** action that selects the recommended route and scrolls to the map. Non-recommended states (no eligible route, all routes contain No Travel) get a dedicated explanation panel.
- **Route comparison cards** — clickable/keyboard-accessible cards with `aria-pressed`, rank, risk flags, severe/high mileage, average risk, travel time, ETA, deltas versus the recommended route, and an "On map" indicator. Selecting a card updates everything else.
- **Corridor map (Leaflet)** — fitted bounds, route polylines, checkpoint markers (prominent for the selected route, muted for others, selected marker highlighted with a pulse and ring), corridor heatmap cells (only available cells; unavailable cells shown as muted "no forecast" cells with a distinct pattern), layer switch (Overall / Wind / Rain / Snow), heatmap visibility toggle, zoom / fit-all-routes / focus-selected-route controls, and a selected-cell detail card showing forecast time, layer risk, wind (base + load-adjusted), rain, snow and applicable load rule.
- **Forecast timeline** — 48-hour scrubber with play/pause (advances every 650 ms and loops back to now after +48 h), local-time labels, "Now/+12h/+24h/+36h/+48h" ticks, and a stacked bar chart (average risk score per hour with risk-mix colours). Hovering a bar previews its hour, clicking it selects that hour, and bars without any forecast data are hatched and labelled. Snapshot tiles summarize the selected hour (cells with forecast, average risk, worst risk, dominant weather driver, hours to horizon).
- **Checkpoint explorer** — list of checkpoints for the selected route with distance, ETA, risk badge and a compact weather summary; selecting a list row or a map marker synchronizes the other view. Auto-scroll is confined to the list container so clicking a map marker never yanks the page away from the map. The detail panel shows forecast time, weather status, every condition risk, the load-adjusted wind rule, risk basis, coords and a "why this risk" breakdown. Prominent checkpoints are the ones the route's risk summary weights; all checkpoints remain inspectable.
- **Trip insights** — risk profile tiles (severe+high miles, average risk score, travel time, ETA), checkpoint count / load-rule-adjusted count / missing-weather count, risk-level distribution bars, distance-weighted miles by risk, and a side-by-side route comparison table (click a column to select that route; horizontally scrollable on narrow screens).
- **Methodology & provenance** — collapsible explanation of risk thresholds, load rules, recommendation priority and data sources (routing, geocoding, weather) plus the backend's `methodology_version` and per-trip metadata.
- **Trip summary header** — origin → destination, badges, analysis timestamp, departure, load, checkpoint interval, route count, Refresh, and Plan another trip.
- **History** — 8 cards per page, Prev/Next pagination with page indicator, refresh, creation timestamp (local time), recommendation summary, "Open analysis".

### Accessibility notes

- Semantic landmarks (`header`, `nav`, `main`, `footer`), one `h1` per page, visible focus rings, labelled icon buttons (`aria-label`), `aria-pressed` on toggles/selectors, `role="alert"` on validation and submit errors, `aria-invalid`/`aria-describedby` wiring on form fields, keyboard-operable route cards and map-marker alternatives via the checkpoint list.
- Colour is never the only signal: risk levels always carry a text label, unavailable forecast cells are hatched and labelled "No forecast", and the heatmap legend describes both colour and thresholds.

---

## Responsive behaviour

- **Mobile (≤ 640 px):** stacked header with compact nav/health indicator; single-column planner; stacked trip workspace; map controls sized for touch; forecast timeline collapses to fit; checkpoint list/detail stack; comparison table scrolls horizontally inside its card.
- **Tablet (641–1023 px):** two-column metric grids, single-column map/insights stack, checkpoint list and detail split at `lg`.
- **Desktop (≥ 1280 px):** recommendation + route list beside the sticky-height map, checkpoint explorer beside insights.

Verified at 390×844, 768×1024 and 1440×900 with no document-level horizontal overflow on the planner, history and trip pages.

---

## QA performed

- `npx tsc --noEmit` — clean.
- `npm run build` — succeeds. The bundle is ~568 kB JS (~168 kB gzip) and ~74 kB CSS (~18 kB gzip); Vite only prints its standard >500 kB chunk advisory (Leaflet + chart SVG logic in one vendor chunk). Splitting could be added later if needed.
- Browser QA (Chromium, dev server + real Django API contract backed by deterministic fake providers):
  - Planner renders, health pill online/offline, validation messages, focus on first invalid field, coordinate vs address modes, advanced options, sample chips, create trip navigation.
  - Trip workspace renders all sections; all three route selections synchronize route cards, map emphasis, checkpoint counts and explorer contents; map-marker click + list-row click stay in sync without moving the page; "Show on map" selects the recommended route and scrolls to the map.
  - Heatmap layers (Overall / Wind / Rain / Snow) update cell colours, legend and labels; heatmap cell click opens the detail card; forecast slider, chart bar click and play/pause update the map and snapshot; +48 h with no forecast coverage shows hatched/grey cells and the "No forecast" state.
  - History list and pagination (8 per page, Prev/Next, page reset), refresh states.
  - Unknown trip ID (retryable not-found state), unknown route (404 page).
  - Backend-offline states for planner submission, history, trip workspace and health pill, followed by successful retry once the backend returned.
  - Fresh-tab interaction pass produced no console errors or warnings on planner, history, trip and 404 pages.
- Responsive screenshot review at 390/768/1440 px for planner, history and trip pages; no horizontal page overflow at any width.

### Note on QA data and real credentials

The backend `.env` in this workspace has no real OpenRouteService / Photon / Open-Meteo API keys, so live trip creation against external providers could not be exercised. To verify the complete UI against the **real Django API, database, serializers, risk engine and persistence layer**, QA ran a temporary settings module (`/tmp/opencode/qa_backend/qa_settings.py`, not part of the deliverable) that swaps only the external HTTP providers for deterministic fakes. Every screen above was exercised through that real API with 11 persisted trips, including routes with Severe and No-Travel segments, load-rule adjustments up to 60,000 lb and a 43-hour forecast horizon (hours 43–48 unavailable to exercise "No forecast" handling). With real provider keys configured in `backend/.env`, the same frontend talks to the live providers without code changes.

---

## Known limitations & backend data gaps

- **Provider credentials:** trip creation requires real provider keys on the backend. Without them `/health/` reports `configured.*: false`; the UI displays a provider strip in the planner and the submission error from the API. The frontend cannot and does not fabricate results.
- **Forecast coverage:** the backend stores `unavailable` for hourly slots outside the provider horizon rather than clamping or extrapolating. The UI shows those cells as grey/hatched "No forecast" and excludes them from averages and risk counts, so an hour late in the window can legitimately read "0 cells with forecast" / "No corridor cell has a forecast".
- **Basemap tiles:** OpenStreetMap raster tiles load directly in the browser from `tile.openstreetmap.org`. Without internet access the thematic layers (routes, checkpoints, heatmap) still render on a blank map canvas. OSM's tile usage policy applies for production deployments; swap the tile URL in `TripMap.tsx` for a commercial/self-hosted tile provider if needed.
- **No authentication or multi-user scoping:** the backend exposes a single shared trip store; the frontend mirrors that. All trips are visible in History.
- **Trip deletion / cancel:** the backend has no delete endpoint, so History has no delete action. Long-running trip creation cannot be cancelled mid-request, only timed out after 90 s.
- **Route/checkpoint edits:** trips are immutable snapshots from analysis time; "Refresh" re-reads the stored trip, it does not re-run weather analysis.
- **Map routing geometry** is whatever GeoJSON the backend stores per route; checkpoints are backend-placed at the requested interval, and ETAs are linearly interpolated by the backend (labeled as estimated).
- **Bundle size:** a single JS chunk exceeds Vite's 500 kB advisory. Acceptable for a dispatch desktop tool; lazy-loading the Leaflet map would be the first optimisation if needed.
- **Design source:** `Frontend/code.zip` is the supplied design-reference archive; the shipped app is a clean React/Vite/TypeScript implementation and does not import from the archive.
