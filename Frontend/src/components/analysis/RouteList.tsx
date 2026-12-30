import { Check, Clock3, Flag, Route as RouteIcon, ShieldAlert, Star } from "lucide-react";
import { RiskBadge } from "@/components/ui/RiskBadge";
import { RiskMilesBar } from "@/components/ui/RiskMilesBar";
import type { Route, RouteComparison, TripDetail } from "@/types/api";
import { routeBadgeLetter, routePalette } from "@/utils/map";
import {
  formatDelta,
  formatDurationFromMinutes,
  formatMiles,
  formatRiskScore,
  formatShortDateTime,
} from "@/utils/format";

interface RouteListProps {
  trip: TripDetail;
  routes: Route[];
  selectedRouteId: string | null;
  onSelectRoute: (routeId: string) => void;
}

export function RouteList({ trip, routes, selectedRouteId, onSelectRoute }: RouteListProps) {
  const palette = routePalette(routes);
  const comparisons = new Map<string, RouteComparison>(
    trip.recommendation.comparisons.map((comparison) => [comparison.route_id, comparison]),
  );
  const sortedByAlternative = [...routes].sort((a, b) => a.alternative_index - b.alternative_index);

  return (
    <section className="card card-pad" aria-label="Route options">
      <div className="mb-3 flex items-start justify-between gap-3">
        <div>
          <p className="eyebrow">Route comparison</p>
          <h2 className="section-title mt-0.5">Route options</h2>
        </div>
        <span className="inline-flex items-center gap-1 rounded-full bg-[#eef6f4] px-2.5 py-1 text-[11px] font-bold text-[#42625e]">
          <RouteIcon size={12} />
          {routes.length} route{routes.length === 1 ? "" : "s"}
        </span>
      </div>

      <div className="space-y-3">
        {sortedByAlternative.map((route) => {
          const selected = route.id === selectedRouteId;
          const color = palette[route.id] ?? "#3b6fe0";
          const letter =
            routeBadgeLetter(sortedByAlternative.findIndex((item) => item.id === route.id));
          const summary = route.risk_summary;
          const comparison = comparisons.get(route.id);
          const severeAndHigh = (summary.risk_miles.severe ?? 0) + (summary.risk_miles.high ?? 0);
          const noTravel = summary.risk_miles.no_travel ?? 0;
          const hasRiskFlag = summary.max_risk_level === "severe" || summary.max_risk_level === "no_travel";
          const delta = comparison?.delta_vs_recommended;
          const isRecommended = route.is_recommended;

          return (
            <button
              key={route.id}
              type="button"
              onClick={() => onSelectRoute(route.id)}
              aria-pressed={selected}
              className={`group relative w-full rounded-2xl border p-3.5 text-left transition-all ${
                selected
                  ? "border-brand-600 bg-[#f7fcfb] shadow-[0_12px_28px_-20px_rgba(10,107,98,0.75)] ring-2 ring-brand-600/15"
                  : isRecommended
                    ? "border-[#bfe3d5] bg-[#fbfefd] hover:border-[#93cdbb]"
                    : "border-[#e1ebe8] bg-white hover:border-[#b9d6ce] hover:bg-[#fbfdfc]"
              }`}
            >
              <div className="flex items-start gap-3">
                <span
                  className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full text-xs font-extrabold text-white shadow-sm ring-2 ring-white"
                  style={{ backgroundColor: color }}
                >
                  {letter}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <span className="text-sm font-extrabold text-ink-950">{route.label}</span>
                    {isRecommended ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#dff3ea] px-2 py-0.5 text-[10px] font-extrabold tracking-wide text-[#126044] uppercase">
                        <Star size={10} fill="currentColor" />
                        Recommended
                      </span>
                    ) : null}
                    {route.has_no_travel_conditions ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#f7e7ed] px-2 py-0.5 text-[10px] font-extrabold text-[#80213e]">
                        <ShieldAlert size={10} />
                        No Travel section
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-0.5 text-[11px] font-medium text-muted">
                    {formatMiles(route.distance_miles)} · {summary.total_checkpoints} checkpoints
                    {route.rank ? ` · Rank #${route.rank}` : ""}
                  </p>
                </div>
                <div className="flex shrink-0 flex-col items-end gap-1.5">
                  <RiskBadge level={summary.max_risk_level} size="sm" />
                  {selected ? (
                    <span className="inline-flex items-center gap-1 text-[10px] font-bold text-brand-700">
                      <Check size={11} /> On map
                    </span>
                  ) : null}
                </div>
              </div>

              <div className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2 sm:grid-cols-4">
                <div>
                  <p className="text-[9px] font-bold tracking-[0.08em] text-muted uppercase">
                    Severe + high
                  </p>
                  <p className="mt-0.5 text-[13px] font-extrabold text-ink-950">
                    {formatMiles(severeAndHigh)}
                  </p>
                  {delta && !isRecommended ? (
                    <p
                      className={`text-[10px] font-bold ${
                        (delta.severe_miles ?? 0) + (delta.high_miles ?? 0) > 0
                          ? "text-[#a12531]"
                          : (delta.severe_miles ?? 0) + (delta.high_miles ?? 0) < 0
                            ? "text-[#136b4f]"
                            : "text-muted"
                      }`}
                    >
                      {formatDelta((delta.severe_miles ?? 0) + (delta.high_miles ?? 0), "mi")} vs rec.
                    </p>
                  ) : (
                    <p className="text-[10px] text-muted">
                      {noTravel > 0 ? `${formatMiles(noTravel)} no-travel` : "Risk exposure"}
                    </p>
                  )}
                </div>
                <div>
                  <p className="text-[9px] font-bold tracking-[0.08em] text-muted uppercase">
                    Avg risk
                  </p>
                  <p className="mt-0.5 flex items-baseline gap-1 text-[13px] font-extrabold text-ink-950">
                    {formatRiskScore(summary.average_risk_score)}
                    <span className="text-[10px] font-semibold text-muted">/ 4</span>
                  </p>
                  {delta && !isRecommended ? (
                    <p
                      className={`text-[10px] font-bold ${
                        (delta.average_risk_score ?? 0) > 0
                          ? "text-[#a12531]"
                          : (delta.average_risk_score ?? 0) < 0
                            ? "text-[#136b4f]"
                            : "text-muted"
                      }`}
                    >
                      {formatDelta(delta.average_risk_score ?? 0, "", 2)} vs rec.
                    </p>
                  ) : (
                    <p className="text-[10px] text-muted">Distance-weighted</p>
                  )}
                </div>
                <div>
                  <p className="flex items-center gap-1 text-[9px] font-bold tracking-[0.08em] text-muted uppercase">
                    <Clock3 size={10} /> Travel time
                  </p>
                  <p className="mt-0.5 text-[13px] font-extrabold text-ink-950">
                    {formatDurationFromMinutes(summary.duration_minutes)}
                  </p>
                  {delta && !isRecommended ? (
                    <p
                      className={`text-[10px] font-bold ${
                        (delta.duration_minutes ?? 0) > 0
                          ? "text-[#a12531]"
                          : (delta.duration_minutes ?? 0) < 0
                            ? "text-[#136b4f]"
                            : "text-muted"
                      }`}
                    >
                      {formatDelta(delta.duration_minutes ?? 0, "min", 0)} vs rec.
                    </p>
                  ) : (
                    <p className="text-[10px] text-muted">Estimated driving</p>
                  )}
                </div>
                <div>
                  <p className="flex items-center gap-1 text-[9px] font-bold tracking-[0.08em] text-muted uppercase">
                    <Flag size={10} /> ETA
                  </p>
                  <p className="mt-0.5 text-[13px] font-extrabold text-ink-950">
                    {formatShortDateTime(summary.eta)}
                  </p>
                  <p className="text-[10px] text-muted">
                    {summary.weather_data_complete ? "Weather complete" : `${summary.missing_weather_checkpoints} missing`}
                  </p>
                </div>
              </div>

              <div className="mt-3">
                <RiskMilesBar summary={summary} />
              </div>

              {hasRiskFlag ? (
                <p
                  className={`mt-2.5 flex items-start gap-1.5 rounded-lg px-2.5 py-1.5 text-[11px] font-semibold leading-snug ${
                    summary.max_risk_level === "no_travel"
                      ? "bg-[#f9edf1] text-[#80213e]"
                      : "bg-[#fdeff0] text-[#a12531]"
                  }`}
                >
                  <ShieldAlert size={12} className="mt-0.5 shrink-0" />
                  {summary.max_risk_level === "no_travel"
                    ? "Contains No Travel conditions — not eligible for recommendation."
                    : "Reaches Severe risk along this route. Review checkpoints before dispatch."}
                </p>
              ) : null}
            </button>
          );
        })}
      </div>
    </section>
  );
}
