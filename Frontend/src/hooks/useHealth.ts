import { useCallback, useEffect, useState } from "react";
import { fetchHealth } from "@/services/healthService";
import type { HealthResponse } from "@/types/api";
import { describeError } from "@/utils/errors";

export interface HealthState {
  health: HealthResponse | null;
  loading: boolean;
  error: string | null;
  refresh: () => void;
}

/** Loads backend health once on mount and exposes a manual refresh. */
export function useHealth(): HealthState {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);

  const refresh = useCallback(() => setNonce((value) => value + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchHealth(controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setHealth(response);
      })
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setHealth(null);
        setError(describeError(cause));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [nonce]);

  return { health, loading, error, refresh };
}
