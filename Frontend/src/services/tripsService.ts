import { TRIP_ANALYSIS_TIMEOUT_MS } from "@/config/env";
import { apiRequest } from "@/services/http";
import { ApiError } from "@/services/ApiError";
import { validateTripDetail, validateTripsPage } from "@/services/validators";
import type {
  Checkpoint,
  CreateTripRequest,
  RecommendationPayload,
  RiskSummary,
  Route,
  TripDetail,
  TripSummary,
  TripsPage,
} from "@/types/api";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** GET /trips/ — paginated trip history. */
export async function fetchTrips(
  params: { page?: number; pageSize?: number } = {},
  signal?: AbortSignal,
): Promise<TripsPage> {
  const payload = await apiRequest<unknown>("/trips/", {
    query: { page: params.page, page_size: params.pageSize },
    signal,
  });
  return validateTripsPage(payload);
}

/** POST /trips/ — run a new weather-aware analysis. */
export async function createTrip(
  body: CreateTripRequest,
  signal?: AbortSignal,
): Promise<TripDetail> {
  const payload = await apiRequest<unknown>("/trips/", {
    method: "POST",
    body,
    signal,
    timeoutMs: TRIP_ANALYSIS_TIMEOUT_MS,
  });
  return validateTripDetail(payload);
}

/** GET /trips/{trip_id}/ — full persisted analysis. */
export async function fetchTrip(tripId: string, signal?: AbortSignal): Promise<TripDetail> {
  const payload = await apiRequest<unknown>(`/trips/${encodeURIComponent(tripId)}/`, {
    signal,
  });
  return validateTripDetail(payload);
}

/** GET /trips/{trip_id}/routes/ */
export async function fetchTripRoutes(
  tripId: string,
  signal?: AbortSignal,
): Promise<{ trip_id: string; route_count: number; routes: Route[] }> {
  const payload = await apiRequest<unknown>(
    `/trips/${encodeURIComponent(tripId)}/routes/`,
    { signal },
  );
  if (!isRecord(payload) || !Array.isArray(payload.routes)) {
    throw new ApiError({
      code: "invalid_response",
      message: "Unexpected API response for trip routes.",
      kind: "invalid_response",
    });
  }
  return payload as unknown as { trip_id: string; route_count: number; routes: Route[] };
}

/** GET /trips/{trip_id}/routes/{route_id}/ */
export async function fetchRoute(
  tripId: string,
  routeId: string,
  signal?: AbortSignal,
): Promise<Route> {
  const payload = await apiRequest<unknown>(
    `/trips/${encodeURIComponent(tripId)}/routes/${encodeURIComponent(routeId)}/`,
    { signal },
  );
  if (!isRecord(payload)) {
    throw new ApiError({
      code: "invalid_response",
      message: "Unexpected API response for route detail.",
      kind: "invalid_response",
    });
  }
  return payload as unknown as Route;
}

/** GET /trips/{trip_id}/routes/{route_id}/checkpoints/ */
export async function fetchRouteCheckpoints(
  tripId: string,
  routeId: string,
  signal?: AbortSignal,
): Promise<{ trip_id: string; route_id: string; checkpoint_count: number; checkpoints: Checkpoint[] }> {
  const payload = await apiRequest<unknown>(
    `/trips/${encodeURIComponent(tripId)}/routes/${encodeURIComponent(routeId)}/checkpoints/`,
    { signal },
  );
  if (!isRecord(payload) || !Array.isArray(payload.checkpoints)) {
    throw new ApiError({
      code: "invalid_response",
      message: "Unexpected API response for route checkpoints.",
      kind: "invalid_response",
    });
  }
  return payload as unknown as {
    trip_id: string;
    route_id: string;
    checkpoint_count: number;
    checkpoints: Checkpoint[];
  };
}

/** GET /trips/{trip_id}/routes/{route_id}/risks/ */
export async function fetchRouteRisk(
  tripId: string,
  routeId: string,
  signal?: AbortSignal,
): Promise<{ trip_id: string; route_id: string; risk_summary: RiskSummary }> {
  const payload = await apiRequest<unknown>(
    `/trips/${encodeURIComponent(tripId)}/routes/${encodeURIComponent(routeId)}/risks/`,
    { signal },
  );
  if (!isRecord(payload) || !isRecord(payload.risk_summary)) {
    throw new ApiError({
      code: "invalid_response",
      message: "Unexpected API response for route risk.",
      kind: "invalid_response",
    });
  }
  return payload as unknown as { trip_id: string; route_id: string; risk_summary: RiskSummary };
}

/** GET /trips/{trip_id}/recommendation/ */
export async function fetchTripRecommendation(
  tripId: string,
  signal?: AbortSignal,
): Promise<{ trip_id: string; recommendation: RecommendationPayload }> {
  const payload = await apiRequest<unknown>(
    `/trips/${encodeURIComponent(tripId)}/recommendation/`,
    { signal },
  );
  if (!isRecord(payload) || !isRecord(payload.recommendation)) {
    throw new ApiError({
      code: "invalid_response",
      message: "Unexpected API response for trip recommendation.",
      kind: "invalid_response",
    });
  }
  return payload as unknown as { trip_id: string; recommendation: RecommendationPayload };
}

/** Envelope returned by /trips/{trip_id}/routes/ used by history cards. */
export type TripRoutesEnvelope = { trip_id: string; route_count: number; routes: Route[] };

export type { TripSummary };
