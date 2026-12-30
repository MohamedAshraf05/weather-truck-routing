import { apiRequest } from "@/services/http";
import { validateHealthResponse } from "@/services/validators";
import type { HealthResponse } from "@/types/api";

/** GET /health/ — API, database and provider configuration status. */
export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const payload = await apiRequest<unknown>("/health/", { signal, timeoutMs: 8_000 });
  return validateHealthResponse(payload);
}
