import type { ReactNode } from "react";
import {
  Activity,
  ArrowUpRight,
  Clock3,
  CloudSun,
  Flag,
  Layers3,
  ListChecks,
  Route as RouteIcon,
  ShieldAlert,
  Siren,
  Waypoints,
} from "lucide-react";
import { RISK_META, RISK_ORDER } from "@/constants/risk";
import { RiskBadge } from "@/components/ui/RiskBadge";
import { RiskMilesBar } from "@/components/ui/RiskMilesBar";
import type { Route, TripDetail } from "@/types/api";
import { routeBadgeLetter, routePalette } from "@/utils/map";
import {
  formatDateTime,
  formatDurationFromMinutes,
  formatMiles,
  formatPercent,
  formatRiskScore,
  formatShortDateTime,
} from "@/utils/format";

interface TripInsightsProps {
  trip: TripDetail;
  selectedRoute: Route | null;
  routes: Route[];
  onSelectRoute: (routeId: string) => void;
}

export function TripInsights({ trip, selectedRoute, routes, onSelectRoute }: TripInsightsProps) {
  const palette = routePalette(routes);
  const sortedByAlternative = [...routes].sort((a, b) => a.alternative_index - b.alternative_index);
  const recommendation = trip.recommendation;

  return (
    <section className="card overflow-hidden" aria-label="Trip insights">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e4eeeb] px-5 py-4">
        <div>
          <p className="eyebrow">Trip insights</p>
          <h2 className="section-title mt-0.5">
            {selectedRoute ? `${selectedRoute.label} risk profile` : "Route risk profile"}
          </h2>
        </div>
        {selectedRoute ? (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#eef6f4] px-2.5 py-1 text-[11px] font-bold text-[#42625e]">
            <span
              className="size-2 rounded-full"
              style={{ backgroundColor: palette[selectedRoute.id] ?? "#3b6fe0" }}
            />
            {selectedRoute.is_recommended ? "Recommended route" : "Alternative route"}
          </span>
        ) : null}
      </div>

      {selectedRoute ? (
        <div className="space-y-4 p-4 sm:p-5">
          {/* Safety callouts */}
          {selectedRoute.has_no_travel_conditions ? (
            <div className="flex items-start gap-2.5 rounded-2xl border border-[#e9c3c9] bg-[#fdf3f5] px-3.5 py-3 text-xs leading-relaxed text-[#762537]">
              <Siren size={16} className="mt-0.5 shrink-0" />
              <div>
                <p className="font-extrabold">No Travel conditions detected on this route</p>
                <p className="mt-0.5">
                  {formatMiles(selectedRoute.risk_summary.risk_miles.no_travel ?? 0)} of the corridor
                  is classified No Travel. The backend excludes routes with No Travel checkpoints
                  from being recommended.
                </p>
              </div>
            </div>
          ) : selectedRoute.risk_summary.max_risk_level === "severe" ? (
            <div className="flex items-start gap-2.5 rounded-2xl border border-[#f3cdd0] bg-[#fff6f6] px-3.5 py-3 text-xs leading-relaxed text-[#8a2530]">
              <ShieldAlert size={16} className="mt-0.5 shrink-0" />
              <div>
                <p className="font-extrabold">Severe weather exposure on this route</p>
                <p className="mt-0.5">
                  At least one checkpoint reaches Severe risk. Inspect the highlighted checkpoints
                  on the map before dispatching this route.
                </p>
              </div>
            </div>
          ) : null}

          {/* Metric tiles */}
          <div className="grid grid-cols-2 gap-2.5">
            <div className="metric-tile">
              <p className="metric-tile-label flex items-center gap-1">
                <ShieldAlert size={11} /> Severe + high miles
              </p>
              <p className="metric-tile-value">
                {formatMiles(
                  (selectedRoute.risk_summary.risk_miles.severe ?? 0) +
                    (selectedRoute.risk_summary.risk_miles.high ?? 0),
                )}
              </p>
              <p className="mt-0.5 text-[10px] text-muted">
                {formatMiles(selectedRoute.risk_summary.risk_miles.severe ?? 0)} severe ·{" "}
                {formatMiles(selectedRoute.risk_summary.risk_miles.high ?? 0)} high
              </p>
            </div>
            <div className="metric-tile">
              <p className="metric-tile-label flex items-center gap-1">
                <Activity size={11} /> Average risk score
              </p>
              <p className="metric-tile-value">
                {formatRiskScore(selectedRoute.risk_summary.average_risk_score)}
                <span className="ml-1 text-[10px] font-semibold text-muted">/ 4</span>
              </p>
              <p className="mt-0.5 flex items-center gap-1 text-[10px] text-muted">
                Worst <RiskBadge level={selectedRoute.risk_summary.max_risk_level} size="xs" />
              </p>
            </div>
            <div className="metric-tile">
              <p className="metric-tile-label flex items-center gap-1">
                <Clock3 size={11} /> Travel time
              </p>
              <p className="metric-tile-value">
                {formatDurationFromMinutes(selectedRoute.duration_minutes)}
              </p>
              <p className="mt-0.5 text-[10px] text-muted">
                {formatMiles(selectedRoute.distance_miles, 1)} total distance
              </p>
            </div>
            <div className="metric-tile">
              <p className="metric-tile-label flex items-center gap-1">
                <Flag size={11} /> Estimated arrival
              </p>
              <p className="metric-tile-value !text-[13px]">
                {formatShortDateTime(selectedRoute.eta)}
              </p>
              <p className="mt-0.5 text-[10px] text-muted">
                Depart {formatShortDateTime(trip.departure_time)}
              </p>
            </div>
          </div>

          {/* Completeness strip */}
          <div className="grid grid-cols-3 gap-2 rounded-2xl border border-[#e2ece9] bg-[#f8fbfa] p-3 text-center">
            <div>
              <p className="text-lg font-extrabold text-ink-950">
                {selectedRoute.risk_summary.total_checkpoints}
              </p>
              <p className="text-[10px] font-semibold text-muted">Checkpoints</p>
            </div>
            <div className="border-x border-[#e2ece9]">
              <p className="text-lg font-extrabold text-ink-950">
                {selectedRoute.risk_summary.load_rule_adjusted_checkpoints}
              </p>
              <p className="text-[10px] font-semibold text-muted">Load-rule adjusted</p>
            </div>
            <div>
              <p
                className={`text-lg font-extrabold ${
                  selectedRoute.risk_summary.missing_weather_checkpoints > 0
                    ? "text-[#a12531]"
                    : "text-ink-950"
                }`}
              >
                {selectedRoute.risk_summary.missing_weather_checkpoints}
              </p>
              <p className="text-[10px] font-semibold text-muted">Missing weather</p>
            </div>
          </div>

          {!selectedRoute.risk_summary.weather_data_complete ? (
            <p className="flex items-start gap-2 rounded-xl border border-[#f0d6da] bg-[#fdf6f7] px-3 py-2.5 text-[11px] leading-relaxed text-[#7c3341]">
              <CloudSun size={14} className="mt-0.5 shrink-0" />
              <span>
                {selectedRoute.risk_summary.missing_weather_checkpoints} checkpoint
                {selectedRoute.risk_summary.missing_weather_checkpoints === 1 ? " has" : "s have"} no
                matching forecast data. They are classified fail-safe as No Travel and included in
                the route’s risk totals.
              </span>
            </p>
          ) : null}

          {/* Distribution charts */}
          <div className="grid gap-3 lg:grid-cols-2">
            <div className="rounded-2xl border border-[#e2ece9] bg-white p-3.5">
              <p className="flex items-center gap-1.5 text-[10px] font-bold tracking-[0.1em] text-muted uppercase">
                <Waypoints size={12} /> Checkpoint distribution
              </p>
              <div className="mt-3 space-y-2.5">
                {RISK_ORDER.map((level) => {
                  const count = selectedRoute.risk_summary.checkpoint_counts[level] ?? 0;
                  const total = Math.max(selectedRoute.risk_summary.total_checkpoints, 1);
                  return (
                    <div key={level}>
                      <div className="mb-1 flex items-center justify-between text-[11px]">
                        <span className="flex items-center gap-1.5 font-semibold text-[#3e5a56]">
                          <span
                            className="size-2 rounded-full"
                            style={{ backgroundColor: RISK_META[level].color }}
                          />
                          {RISK_META[level].name}
                        </span>
                        <span className="font-bold text-ink-900">
                          {count} · {formatPercent(count, total)}
                        </span>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-[#eef4f2]">
                        <div
                          className="h-full rounded-full transition-all"
                          style={{
                            width: `${(count / total) * 100}%`,
                            backgroundColor: RISK_META[level].color,
                          }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="rounded-2xl border border-[#e2ece9] bg-white p-3.5">
              <p className="flex items-center gap-1.5 text-[10px] font-bold tracking-[0.1em] text-muted uppercase">
                <Layers3 size={12} /> Miles by risk level
              </p>
              <div className="mt-3">
                <RiskMilesBar summary={selectedRoute.risk_summary} height="md" />
              </div>
              <dl className="mt-3 space-y-2">
                {RISK_ORDER.map((level) => {
                  const miles = selectedRoute.risk_summary.risk_miles[level] ?? 0;
                  const total = Math.max(selectedRoute.risk_summary.total_represented_miles, 1);
                  return (
                    <div key={level} className="flex items-center justify-between text-[11px]">
                      <dt className="flex items-center gap-1.5 font-semibold text-[#3e5a56]">
                        <span
                          className="size-2 rounded-full"
                          style={{ backgroundColor: RISK_META[level].color }}
                        />
                        {RISK_META[level].name}
                      </dt>
                      <dd className="font-bold text-ink-900">
                        {formatMiles(miles, 0)}{" "}
                        <span className="font-medium text-muted">
                          ({formatPercent(miles, total)})
                        </span>
                      </dd>
                    </div>
                  );
                })}
              </dl>
              <p className="mt-3 border-t border-dashed border-[#e6efec] pt-2 text-[10px] leading-relaxed text-muted">
                {formatMiles(selectedRoute.risk_summary.total_represented_miles, 1)} represented
                across checkpoints · distance-weighted average combines every condition by its worst
                classification.
              </p>
            </div>
          </div>
        </div>
      ) : null}

      {/* Route comparison matrix */}
      {sortedByAlternative.length > 1 ? (
        <div className="border-t border-[#e4eeeb] p-4 sm:p-5">
          <div className="mb-2.5 flex items-center justify-between gap-2">
            <p className="flex items-center gap-1.5 text-[10px] font-bold tracking-[0.1em] text-muted uppercase">
              <ListChecks size={12} /> Side-by-side comparison
            </p>
            <span className="text-[10px] font-semibold text-muted">Click a column to select</span>
          </div>
          <div className="scroll-thin overflow-x-auto rounded-2xl border border-[#e2ece9]">
            <table className="w-full min-w-[560px] border-collapse text-left text-xs">
              <thead>
                <tr className="bg-[#f6faf9] text-[10px] font-bold tracking-[0.06em] text-muted uppercase">
                  <th className="px-3 py-2.5 font-bold">Metric</th>
                  {sortedByAlternative.map((route, index) => {
                    const selected = route.id === selectedRoute?.id;
                    return (
                      <th key={route.id} className="px-3 py-2">
                        <button
                          type="button"
                          onClick={() => onSelectRoute(route.id)}
                          aria-pressed={selected}
                          className={`flex w-full items-center gap-2 rounded-lg px-1.5 py-1 text-left text-[11px] font-extrabold transition ${
                            selected ? "bg-white text-ink-950 shadow-sm ring-1 ring-[#cfe3dd]" : "text-[#48625f] hover:text-ink-950"
                          }`}
                        >
                          <span
                            className="grid size-5 shrink-0 place-items-center rounded-full text-[9px] text-white"
                            style={{ backgroundColor: palette[route.id] ?? "#3b6fe0" }}
                          >
                            {routeBadgeLetter(index)}
                          </span>
                          <span className="truncate">{route.label}</span>
                          {route.is_recommended ? (
                            <span title="Recommended" className="text-brand-600">
                              ★
                            </span>
                          ) : null}
                        </button>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#edf3f1]">
                {(
                  [
                    {
                      label: "Severe miles",
                      render: (route: Route) => formatMiles(route.risk_summary.risk_miles.severe ?? 0),
                    },
                    {
                      label: "High miles",
                      render: (route: Route) => formatMiles(route.risk_summary.risk_miles.high ?? 0),
                    },
                    {
                      label: "No Travel miles",
                      render: (route: Route) =>
                        formatMiles(route.risk_summary.risk_miles.no_travel ?? 0),
                    },
                    {
                      label: "Avg risk score",
                      render: (route: Route) =>
                        formatRiskScore(route.risk_summary.average_risk_score),
                    },
                    {
                      label: "Travel time",
                      render: (route: Route) => formatDurationFromMinutes(route.duration_minutes),
                    },
                    {
                      label: "Distance",
                      render: (route: Route) => formatMiles(route.distance_miles, 1),
                    },
                    {
                      label: "ETA",
                      render: (route: Route) => formatDateTime(route.eta),
                    },
                    {
                      label: "Eligibility",
                      render: (route: Route) => {
                        const ranking = recommendation.rankings.find(
                          (item) => item.route_id === route.id,
                        );
                        return ranking?.eligible ? (
                          <span className="font-bold text-[#126044]">Eligible</span>
                        ) : (
                          <span className="font-bold text-[#80213e]">Ineligible</span>
                        );
                      },
                    },
                  ] as Array<{ label: string; render: (route: Route) => ReactNode }>
                ).map((row) => (
                  <tr key={row.label} className="bg-white">
                    <th scope="row" className="px-3 py-2 font-semibold text-[#56706c] whitespace-nowrap">
                      {row.label}
                    </th>
                    {sortedByAlternative.map((route) => (
                      <td
                        key={route.id}
                        className={`px-3 py-2 font-semibold tabular-nums ${
                          route.id === selectedRoute?.id
                            ? "bg-[#f2faf8] font-bold text-ink-950"
                            : "text-[#3e5a56]"
                        }`}
                      >
                        {row.render(route)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#e4eeeb] bg-[#fbfdfc] px-5 py-3 text-[11px] text-muted">
        <span className="inline-flex items-center gap-1.5">
          <RouteIcon size={13} className="text-brand-700" />
          {trip.routes.length} route{trip.routes.length === 1 ? "" : "s"} analyzed from{" "}
          {trip.analysis_metadata.alternatives_requested ?? "—"} requested alternative
          {(trip.analysis_metadata.alternatives_requested ?? 0) === 1 ? "" : "s"}
        </span>
        <span className="inline-flex items-center gap-1.5 font-semibold text-brand-700">
          <ArrowUpRight size={13} />
          Methodology v{trip.methodology_version}
        </span>
      </div>
    </section>
  );
}
