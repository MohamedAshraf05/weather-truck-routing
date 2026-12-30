import { AlertTriangle, MapPinned } from "lucide-react";
import { useEffect, useRef } from "react";
import { useTripWorkspace } from "@/hooks/useTripWorkspace";
import type { TripDetail } from "@/types/api";
import { AnalysisLoadingState, EmptyState, ErrorState } from "@/components/ui/StateViews";
import { RecommendationCard } from "@/components/analysis/RecommendationCard";
import { RouteList } from "@/components/analysis/RouteList";
import { TripMap } from "@/components/map/TripMap";
import { ForecastPanel } from "@/components/analysis/ForecastPanel";
import { CheckpointExplorer } from "@/components/analysis/CheckpointExplorer";
import { TripInsights } from "@/components/analysis/TripInsights";
import { MethodologyPanel } from "@/components/analysis/MethodologyPanel";
import { TripSummaryHeader } from "@/components/analysis/TripSummaryHeader";

interface TripWorkspaceProps {
  tripId: string;
  initialTrip?: TripDetail | null;
}

export function TripWorkspace({ tripId, initialTrip = null }: TripWorkspaceProps) {
  const workspace = useTripWorkspace(tripId, { initialTrip });
  const {
    trip,
    tripLoading,
    tripError,
    reloadTrip,
    routes,
    recommendedRoute,
    selectedRoute,
    selectedRouteId,
    selectRoute,
    selectedCheckpointSequence,
    selectCheckpoint,
    layer,
    setLayer,
    forecastHour,
    setForecastHour,
    heatmap,
    heatmapLoading,
    heatmapError,
    reloadHeatmap,
    hourAggregates,
    hourCells,
  } = workspace;

  // Scroll to the results when a freshly created trip is opened.
  const topRef = useRef<HTMLDivElement | null>(null);
  const mapSectionRef = useRef<HTMLDivElement | null>(null);
  const mountedRef = useRef(false);
  useEffect(() => {
    if (!mountedRef.current && initialTrip) {
      mountedRef.current = true;
      topRef.current?.scrollIntoView({ block: "start", behavior: "smooth" });
    }
  }, [initialTrip]);

  /** Select the recommended route and reveal it on the corridor map. */
  const showRouteOnMap = (routeId: string) => {
    selectRoute(routeId);
    mapSectionRef.current?.scrollIntoView({ block: "start", behavior: "smooth" });
  };

  if (tripLoading && !trip) {
    return (
      <div ref={topRef}>
        <AnalysisLoadingState label="Loading trip analysis…" />
      </div>
    );
  }

  if (tripError && !trip) {
    return (
      <div className="card p-6 sm:p-8">
        <ErrorState
          title="Trip analysis unavailable"
          message={tripError}
          onRetry={reloadTrip}
          retryLabel="Reload trip"
        />
      </div>
    );
  }

  if (!trip) return null;

  return (
    <div ref={topRef} className="scroll-mt-28 space-y-5">
      <TripSummaryHeader trip={trip} onRefresh={reloadTrip} refreshing={tripLoading} />

      {tripError ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#f3dfb9] bg-[#fffaf0] px-4 py-3 text-xs text-[#7d5712]">
          <span className="flex items-start gap-2">
            <AlertTriangle size={14} className="mt-0.5 shrink-0" />
            <span>
              <strong className="font-bold">Showing the last loaded analysis.</strong> Refreshing
              from the API failed: {tripError}
            </span>
          </span>
          <button
            type="button"
            onClick={reloadTrip}
            className="font-bold text-[#7d5712] underline decoration-[#c9a25a] underline-offset-2 hover:text-[#5f400b]"
          >
            Retry refresh
          </button>
        </div>
      ) : null}

      {routes.length === 0 ? (
        <div className="card p-5">
          <RecommendationCard trip={trip} recommendedRoute={null} />
          <div className="mt-4">
            <EmptyState
              icon={<MapPinned size={22} />}
              title="No route alternatives were returned"
              description="The routing provider did not return any usable route for this origin and destination. Try a different departure time, corridor or nearby origin/destination."
            />
          </div>
        </div>
      ) : (
        <>
          <div className="grid items-start gap-5 xl:grid-cols-[minmax(350px,400px)_minmax(0,1fr)]">
            <div className="min-w-0 space-y-4">
              <RecommendationCard
                trip={trip}
                recommendedRoute={recommendedRoute}
                onShowOnMap={showRouteOnMap}
              />
              <RouteList
                trip={trip}
                routes={routes}
                selectedRouteId={selectedRouteId}
                onSelectRoute={selectRoute}
              />
            </div>
            <div ref={mapSectionRef} className="min-w-0 scroll-mt-28">
              <TripMap
                trip={trip}
                routes={routes}
                selectedRoute={selectedRoute}
                selectedRouteId={selectedRouteId}
                onSelectRoute={selectRoute}
                selectedCheckpointSequence={selectedCheckpointSequence}
                onSelectCheckpoint={selectCheckpoint}
                layer={layer}
                onLayerChange={setLayer}
                forecastHour={forecastHour}
                onForecastHourChange={setForecastHour}
                heatmap={heatmap}
                heatmapLoading={heatmapLoading}
                heatmapError={heatmapError}
                onRetryHeatmap={reloadHeatmap}
                hourCells={hourCells.cells}
                targetTime={hourCells.targetTime}
              />
            </div>
          </div>

          <ForecastPanel
            heatmap={heatmap}
            loading={heatmapLoading}
            error={heatmapError}
            onRetry={reloadHeatmap}
            aggregates={hourAggregates}
            hourCells={hourCells.cells}
            targetTime={hourCells.targetTime}
            forecastHour={forecastHour}
            onHourChange={setForecastHour}
            layer={layer}
          />

          <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.08fr)_minmax(0,0.92fr)]">
            <div className="min-w-0">
              <CheckpointExplorer
                route={selectedRoute}
                selectedSequence={selectedCheckpointSequence}
                onSelectCheckpoint={selectCheckpoint}
              />
            </div>
            <div className="min-w-0">
              <TripInsights
                trip={trip}
                selectedRoute={selectedRoute}
                routes={routes}
                onSelectRoute={selectRoute}
              />
            </div>
          </div>

          <MethodologyPanel trip={trip} />
        </>
      )}
    </div>
  );
}
