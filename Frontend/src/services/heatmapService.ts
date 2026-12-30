import { HEATMAP_TIMEOUT_MS } from "@/config/env";
import { apiRequest } from "@/services/http";
import { ApiError } from "@/services/ApiError";
import { validateHeatmapResponse } from "@/services/validators";
import type { ForecastSnapshot, HeatmapResponse } from "@/types/api";

/** GET /trips/{trip_id}/heatmap/ — 0–48h classified corridor cells. */
export async function fetchHeatmap(
  tripId: string,
  hourOffset?: number,
  signal?: AbortSignal,
): Promise<HeatmapResponse> {
  const payload = await apiRequest<unknown>(
    `/trips/${encodeURIComponent(tripId)}/heatmap/`,
    {
      query: hourOffset === undefined ? undefined : { hour_offset: hourOffset },
      signal,
      timeoutMs: HEATMAP_TIMEOUT_MS,
    },
  );
  return validateHeatmapResponse(payload);
}

/** GET /trips/{trip_id}/forecast/?hour_offset=N — single-hour corridor snapshot. */
export async function fetchForecastSnapshot(
  tripId: string,
  hourOffset: number,
  signal?: AbortSignal,
): Promise<ForecastSnapshot> {
  const payload = await apiRequest<unknown>(
    `/trips/${encodeURIComponent(tripId)}/forecast/`,
    { query: { hour_offset: hourOffset }, signal, timeoutMs: HEATMAP_TIMEOUT_MS },
  );
  if (
    typeof payload !== "object" ||
    payload === null ||
    !Array.isArray((payload as { cells?: unknown }).cells)
  ) {
    throw new ApiError({
      code: "invalid_response",
      message: "Unexpected API response for the forecast snapshot.",
      kind: "invalid_response",
    });
  }
  return payload as ForecastSnapshot;
}
