import { useCallback, useEffect, useState } from "react";
import { fetchTrips } from "@/services/tripsService";
import type { TripsPage } from "@/types/api";
import { describeError } from "@/utils/errors";

export interface TripsState {
  page: TripsPage | null;
  loading: boolean;
  error: string | null;
  pageNumber: number;
  setPageNumber: (page: number) => void;
  reload: () => void;
  reloadKey: number;
}

/** Paginated trip history. */
export function useTrips(pageSize = 10): TripsState {
  const [page, setPage] = useState<TripsPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pageNumber, setPageNumber] = useState(1);
  const [reloadKey, setReloadKey] = useState(0);

  const reload = useCallback(() => setReloadKey((value) => value + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchTrips({ page: pageNumber, pageSize }, controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setPage(response);
      })
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        setError(describeError(cause));
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [pageNumber, pageSize, reloadKey]);

  return { page, loading, error, pageNumber, setPageNumber, reload, reloadKey };
}
