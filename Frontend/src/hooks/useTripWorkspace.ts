import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { fetchHeatmap, fetchTrip } from "@/services";
import type { Checkpoint, ForecastCell, HeatmapResponse, Route, TripDetail } from "@/types/api";
import { isAbortError } from "@/services/ApiError";
import { describeError } from "@/utils/errors";
import type { WeatherLayer } from "@/constants/risk";

/** Derive the heatmap cells for a single hour offset and attach the hour entry. */
export function forecastCellsForHour(
  heatmap: HeatmapResponse | null,
  hour: number,
): ForecastCells {
  if (!heatmap) return { cells: [], unavailable: 0, available: 0, targetTime: null };
  const cells: ForecastCell[] = [];
  let unavailable = 0;
  let available = 0;
  let targetTime: string | null = null;
  for (const cell of heatmap.cells) {
    const entry = cell.hours.find((item) => item.hour_offset === hour);
    if (!entry) continue;
    if (entry.forecast_time) targetTime = entry.forecast_time;
    if (entry.weather_status === "available" && entry.weather) available += 1;
    else unavailable += 1;
    cells.push({
      cell_id: cell.cell_id,
      cell_key: cell.cell_key,
      latitude: cell.latitude,
      longitude: cell.longitude,
      hour_offset: hour,
      forecast_time: entry.forecast_time,
      weather_status: entry.weather_status,
      weather: entry.weather,
      risk: entry.risk,
    });
  }
  // Fall back to the base time plus offset when every cell lacks a forecast timestamp.
  if (!targetTime && heatmap.base_time) {
    const base = new Date(heatmap.base_time);
    if (!Number.isNaN(base.getTime())) {
      targetTime = new Date(base.getTime() + hour * 60 * 60 * 1000).toISOString();
    }
  }
  return { cells, unavailable, available, targetTime };
}

export interface ForecastCells {
  cells: ForecastCell[];
  unavailable: number;
  available: number;
  targetTime: string | null;
}

export interface HourAggregate {
  hour: number;
  /** Average risk score over corridor cells that have a forecast (null if none). */
  averageRiskScore: number | null;
  worstLevel: HeatmapResponse["risk_legend"][number]["risk_level"] | null;
  /** Risk classification counts among cells with a usable forecast. */
  counts: Record<string, number>;
  severeOrWorse: number;
  available: number;
  unavailable: number;
  total: number;
}

export interface TripWorkspaceState {
  trip: TripDetail | null;
  tripLoading: boolean;
  tripError: string | null;
  reloadTrip: () => void;

  heatmap: HeatmapResponse | null;
  heatmapLoading: boolean;
  heatmapError: string | null;
  reloadHeatmap: () => void;

  routes: Route[];
  recommendedRoute: Route | null;
  selectedRoute: Route | null;
  selectedRouteId: string | null;
  selectRoute: (routeId: string | null) => void;

  selectedCheckpoint: Checkpoint | null;
  selectedCheckpointSequence: number | null;
  selectCheckpoint: (sequence: number | null) => void;

  layer: WeatherLayer;
  setLayer: (layer: WeatherLayer) => void;

  forecastHour: number;
  setForecastHour: (hour: number) => void;

  hourAggregates: HourAggregate[];
  hourCells: ForecastCells;
}

/**
 * Loads a persisted trip plus its corridor heatmap and holds the shared map /
 * analysis selection state (route, checkpoint, weather layer, forecast hour).
 */
export function useTripWorkspace(
  tripId: string,
  options: { initialTrip?: TripDetail | null; initialLayer?: WeatherLayer; initialHour?: number } = {},
): TripWorkspaceState {
  const [trip, setTrip] = useState<TripDetail | null>(options.initialTrip ?? null);
  const [tripLoading, setTripLoading] = useState(!options.initialTrip);
  const [tripError, setTripError] = useState<string | null>(null);
  const [tripReloadKey, setTripReloadKey] = useState(0);

  const [heatmap, setHeatmap] = useState<HeatmapResponse | null>(null);
  const [heatmapLoading, setHeatmapLoading] = useState(false);
  const [heatmapError, setHeatmapError] = useState<string | null>(null);
  const [heatmapReloadKey, setHeatmapReloadKey] = useState(0);

  const [selectedRouteId, setSelectedRouteId] = useState<string | null>(null);
  const [selectedCheckpointSequence, setSelectedCheckpointSequence] = useState<number | null>(null);
  const [layer, setLayer] = useState<WeatherLayer>(options.initialLayer ?? "overall");
  const [forecastHour, setForecastHour] = useState(options.initialHour ?? 0);

  const initialTripRef = useRef(options.initialTrip ?? null);

  // Fetch the trip whenever the id or reload key changes.
  useEffect(() => {
    const controller = new AbortController();
    const seeded =
      initialTripRef.current && initialTripRef.current.id === tripId
        ? initialTripRef.current
        : null;
    if (seeded) {
      setTrip(seeded);
      setTripLoading(false);
      setTripError(null);
    } else {
      setTrip(null);
      setTripLoading(true);
      setTripError(null);
    }

    // Always refresh in the background so metric updates are reflected;
    // when seeded, avoid clearing the workspace while revalidating.
    fetchTrip(tripId, controller.signal)
      .then((fresh) => {
        if (controller.signal.aborted) return;
        setTrip(fresh);
        setTripError(null);
      })
      .catch((cause: unknown) => {
        if (controller.signal.aborted || isAbortError(cause)) return;
        // Keep seeded data if revalidation fails, but surface the error.
        setTripError(describeError(cause));
      })
      .finally(() => {
        if (!controller.signal.aborted) setTripLoading(false);
      });

    return () => controller.abort();
  }, [tripId, tripReloadKey]);

  // Fetch the full 0–48h heatmap once the trip exists (or on retry). Waiting
  // for the trip avoids a second 404 request for unknown trip ids.
  const loadedTripId = trip?.id ?? null;
  useEffect(() => {
    if (!tripId || loadedTripId !== tripId) return;
    const controller = new AbortController();
    setHeatmap(null);
    setHeatmapError(null);
    setHeatmapLoading(true);
    fetchHeatmap(tripId, undefined, controller.signal)
      .then((response) => {
        if (controller.signal.aborted) return;
        setHeatmap(response);
      })
      .catch((cause: unknown) => {
        if (controller.signal.aborted || isAbortError(cause)) return;
        setHeatmap(null);
        setHeatmapError(describeError(cause));
      })
      .finally(() => {
        if (!controller.signal.aborted) setHeatmapLoading(false);
      });
    return () => controller.abort();
  }, [tripId, loadedTripId, heatmapReloadKey]);

  const routes = useMemo<Route[]>(() => {
    if (!trip) return [];
    return [...trip.routes].sort((a, b) => {
      if (a.is_recommended !== b.is_recommended) return a.is_recommended ? -1 : 1;
      const rankA = a.rank ?? Number.MAX_SAFE_INTEGER;
      const rankB = b.rank ?? Number.MAX_SAFE_INTEGER;
      if (rankA !== rankB) return rankA - rankB;
      return a.alternative_index - b.alternative_index;
    });
  }, [trip]);

  const recommendedRoute = useMemo(
    () => routes.find((route) => route.is_recommended) ?? null,
    [routes],
  );

  // Seed the selection when a trip arrives; repair it if the route disappears.
  useEffect(() => {
    if (!trip) {
      setSelectedRouteId(null);
      return;
    }
    setSelectedRouteId((current) => {
      if (current && trip.routes.some((route) => route.id === current)) return current;
      return trip.recommendation.recommended_route_id ?? trip.routes[0]?.id ?? null;
    });
  }, [trip]);

  // Reset the checkpoint selection when switching routes.
  useEffect(() => {
    setSelectedCheckpointSequence(null);
  }, [selectedRouteId]);

  const selectedRoute = useMemo(
    () => routes.find((route) => route.id === selectedRouteId) ?? null,
    [routes, selectedRouteId],
  );

  const selectedCheckpoint = useMemo(() => {
    if (!selectedRoute || selectedCheckpointSequence === null) return null;
    return (
      selectedRoute.checkpoints.find(
        (checkpoint) => checkpoint.sequence === selectedCheckpointSequence,
      ) ?? null
    );
  }, [selectedRoute, selectedCheckpointSequence]);

  const hourAggregates = useMemo<HourAggregate[]>(() => {
    if (!heatmap) return [];
    return heatmap.hour_offsets.map((hour) => {
      let scoreSum = 0;
      let scored = 0;
      let worstLevel: HourAggregate["worstLevel"] = null;
      let severeOrWorse = 0;
      let available = 0;
      const counts: Record<string, number> = {};
      for (const cell of heatmap.cells) {
        const entry = cell.hours.find((item) => item.hour_offset === hour);
        if (!entry || entry.weather_status !== "available") continue;
        const level = entry.risk.risk_level;
        counts[level] = (counts[level] ?? 0) + 1;
        available += 1;
        scoreSum += entry.risk.risk_score;
        scored += 1;
        if (level === "severe" || level === "no_travel") severeOrWorse += 1;
        if (worstLevel === null || entry.risk.risk_score > rankScore(worstLevel)) {
          worstLevel = level;
        }
      }
      return {
        hour,
        averageRiskScore: scored > 0 ? scoreSum / scored : null,
        worstLevel,
        counts,
        severeOrWorse,
        available,
        unavailable: heatmap.cells.length - available,
        total: heatmap.cells.length,
      };
    });
  }, [heatmap]);

  const hourCells = useMemo(
    () => forecastCellsForHour(heatmap, forecastHour),
    [heatmap, forecastHour],
  );

  const reloadTrip = useCallback(() => setTripReloadKey((value) => value + 1), []);
  const reloadHeatmap = useCallback(() => setHeatmapReloadKey((value) => value + 1), []);

  return {
    trip,
    tripLoading,
    tripError,
    reloadTrip,
    heatmap,
    heatmapLoading,
    heatmapError,
    reloadHeatmap,
    routes,
    recommendedRoute,
    selectedRoute,
    selectedRouteId,
    selectRoute: setSelectedRouteId,
    selectedCheckpoint,
    selectedCheckpointSequence,
    selectCheckpoint: setSelectedCheckpointSequence,
    layer,
    setLayer,
    forecastHour,
    setForecastHour,
    hourAggregates,
    hourCells,
  };
}

function rankScore(level: string): number {
  switch (level) {
    case "no_travel":
      return 4;
    case "severe":
      return 3;
    case "high":
      return 2;
    case "moderate":
      return 1;
    default:
      return 0;
  }
}
