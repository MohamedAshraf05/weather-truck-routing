import { API_BASE_URL, API_TIMEOUT_MS } from "@/config/env";
import { ApiError } from "@/services/ApiError";

type QueryValue = string | number | boolean | null | undefined;

export interface RequestOptions {
  method?: "GET" | "POST";
  body?: unknown;
  query?: Record<string, QueryValue>;
  timeoutMs?: number;
  signal?: AbortSignal;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function buildUrl(path: string, query?: Record<string, QueryValue>): string {
  const normalisedPath = path.startsWith("/") ? path : `/${path}`;
  // A relative base (for example "/api/v1" behind the Docker nginx proxy) is
  // resolved against the page origin; absolute bases are used as-is.
  const origin =
    typeof window !== "undefined" && window.location?.origin
      ? window.location.origin
      : "http://localhost";
  const url = new URL(`${API_BASE_URL}${normalisedPath}`, origin);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value === undefined || value === null || value === "") continue;
      url.searchParams.set(key, String(value));
    }
  }
  return url.toString();
}

function defaultHttpMessage(status: number): string {
  switch (status) {
    case 400:
      return "The request was invalid.";
    case 404:
      return "The requested resource was not found.";
    case 429:
      return "Too many requests. Please wait a moment and try again.";
    case 502:
      return "The backend API is temporarily unavailable. Please try again shortly.";
    case 503:
      return "A required service is temporarily unavailable.";
    case 504:
      return "The backend API did not respond in time. Please try again.";
    default:
      return `The API request failed with status ${status}.`;
  }
}

function errorFromResponse(status: number, payload: unknown): ApiError {
  let code = `http_${status}`;
  let message = defaultHttpMessage(status);
  let details: unknown = null;

  if (isRecord(payload) && isRecord(payload.error)) {
    const envelope = payload.error;
    if (typeof envelope.code === "string" && envelope.code) code = envelope.code;
    if (typeof envelope.message === "string" && envelope.message) {
      message = envelope.message;
    }
    if (envelope.details !== undefined) details = envelope.details;
  }

  return new ApiError({ status, code, message, details, kind: "http" });
}

/** Perform a JSON request against the Django API and normalise all failures. */
export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const {
    method = "GET",
    body,
    query,
    timeoutMs = API_TIMEOUT_MS,
    signal,
  } = options;

  const controller = new AbortController();
  let timedOut = false;
  const timeoutId = globalThis.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  const handleExternalAbort = () => controller.abort(signal?.reason);
  if (signal) {
    if (signal.aborted) handleExternalAbort();
    else signal.addEventListener("abort", handleExternalAbort, { once: true });
  }

  try {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (body !== undefined) headers["Content-Type"] = "application/json";

    const response = await fetch(buildUrl(path, query), {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });

    const rawText = await response.text();
    let payload: unknown = null;
    if (rawText) {
      try {
        payload = JSON.parse(rawText);
      } catch {
        payload = null;
      }
    }

    if (!response.ok) {
      throw errorFromResponse(response.status, payload);
    }
    if (payload === null) {
      throw new ApiError({
        status: response.status,
        code: "invalid_response",
        message: "The server returned an empty or non-JSON response.",
        kind: "invalid_response",
      });
    }
    return payload as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (timedOut) {
      throw new ApiError({
        code: "timeout",
        message:
          "The request timed out. The analysis can take longer while providers respond — please try again.",
        kind: "timeout",
      });
    }
    if (signal?.aborted) throw error;
    throw new ApiError({
      code: "network_error",
      message:
        "Unable to reach the backend API. Check that the Django server is running and that VITE_API_BASE_URL is correct.",
      details: { cause: error instanceof Error ? error.message : String(error) },
      kind: "network",
    });
  } finally {
    globalThis.clearTimeout(timeoutId);
    signal?.removeEventListener("abort", handleExternalAbort);
  }
}
