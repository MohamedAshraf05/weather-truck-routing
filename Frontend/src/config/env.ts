const rawBaseUrl =
  import.meta.env.VITE_API_BASE_URL?.trim() || "http://127.0.0.1:8000/api/v1";

/** Base URL of the Django API, always without a trailing slash. */
export const API_BASE_URL = rawBaseUrl.replace(/\/+$/, "");

/** Best-effort link to the backend's Swagger documentation. */
export const API_DOCS_URL = API_BASE_URL.endsWith("/api/v1")
  ? `${API_BASE_URL.slice(0, -"/api/v1".length)}/api/docs/`
  : API_BASE_URL;

export const API_TIMEOUT_MS = 20_000;
export const TRIP_ANALYSIS_TIMEOUT_MS = 90_000;
export const HEATMAP_TIMEOUT_MS = 90_000;
