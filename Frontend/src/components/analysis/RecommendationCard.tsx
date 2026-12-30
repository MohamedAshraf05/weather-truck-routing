import { CheckCircle2, CircleAlert, Compass, ShieldAlert, Sparkles } from "lucide-react";
import { DECIDED_BY_LABELS } from "@/constants/trip";
import { RiskBadge } from "@/components/ui/RiskBadge";
import type { Route, TripDetail } from "@/types/api";
import {
  formatDay,
  formatMiles,
  formatPercent,
  formatRiskScore,
  formatShortDateTime,
} from "@/utils/format";

interface RecommendationCardProps {
  trip: TripDetail;
  recommendedRoute: Route | null;
  onShowOnMap?: (routeId: string) => void;
}

export function RecommendationCard({
  trip,
  recommendedRoute,
  onShowOnMap,
}: RecommendationCardProps) {
  const rec = trip.recommendation;
  const available = rec.available && rec.status === "recommended";
  const summary = recommendedRoute?.risk_summary ?? null;
  const severeAndHigh =
    summary ? (summary.risk_miles.severe ?? 0) + (summary.risk_miles.high ?? 0) : 0;

  if (!available) {
    const allNoTravel = rec.all_routes_have_no_travel;
    return (
      <section
        className="overflow-hidden rounded-[1.15rem] border border-[#e9c3c9] bg-gradient-to-br from-[#fff7f7] via-white to-[#fdf0f2] shadow-[var(--shadow-card)]"
        aria-label="Recommendation"
      >
        <div className="p-5">
          <div className="flex items-start gap-3">
            <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-[#802c47] text-white shadow-[0_8px_20px_-10px_rgba(128,44,71,0.7)]">
              <ShieldAlert size={20} />
            </span>
            <div className="min-w-0">
              <p className="eyebrow !text-[#8a2c44]">Recommendation</p>
              <h2 className="mt-0.5 text-lg font-extrabold tracking-tight text-ink-950">
                {allNoTravel ? "No safe route right now" : "No eligible route available"}
              </h2>
              <p className="mt-1.5 text-sm leading-relaxed text-[#5c3c44]">{rec.reason}</p>
            </div>
          </div>

          <div className="mt-4 flex flex-wrap gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#f7e7ed] px-2.5 py-1 text-[11px] font-bold text-[#80213e]">
              <ShieldAlert size={12} />
              {rec.status === "no_safe_route" ? "Status: no safe route" : rec.status}
            </span>
            {rec.no_travel_route_ids.length > 0 ? (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white px-2.5 py-1 text-[11px] font-bold text-[#80213e] ring-1 ring-[#ecd0d5]">
                {rec.no_travel_route_ids.length} of {trip.routes.length} route
                {trip.routes.length === 1 ? "" : "s"} with No Travel sections
              </span>
            ) : null}
            {trip.routes.length === 1 ? (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white px-2.5 py-1 text-[11px] font-bold text-[#5c3c44] ring-1 ring-[#ecd0d5]">
                <CircleAlert size={12} />
                Only one route returned by provider
              </span>
            ) : null}
          </div>

          <div className="mt-4 rounded-xl border border-[#f0d6da] bg-white/80 px-3.5 py-3 text-xs leading-relaxed text-[#6a444c]">
            {allNoTravel
              ? "Every returned route has at least one checkpoint classified No Travel. Review the corridor forecast below and consider delaying departure or choosing a different corridor."
              : "Routes that touch No Travel conditions are excluded from eligibility. The backend only recommends a route when at least one option is eligible under the documented rules."}
          </div>

          {rec.rankings.length > 0 ? (
            <div className="mt-4">
              <p className="mb-2 text-[10px] font-bold tracking-[0.1em] text-[#8a2c44] uppercase">
                Evaluation order
              </p>
              <ol className="space-y-1.5">
                {rec.rankings.map((ranking) => (
                  <li
                    key={ranking.route_id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white/70 px-3 py-2 text-xs ring-1 ring-[#f0dde0]"
                  >
                    <span className="font-bold text-ink-900">
                      #{ranking.rank} · {ranking.label}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                        ranking.eligible
                          ? "bg-[#e8f6ef] text-[#146c50]"
                          : "bg-[#f7e7ed] text-[#80213e]"
                      }`}
                    >
                      {ranking.eligible ? "Eligible" : "Ineligible · No Travel"}
                    </span>
                  </li>
                ))}
              </ol>
            </div>
          ) : null}
        </div>
      </section>
    );
  }

  if (!recommendedRoute || !summary) return null;

  return (
    <section
      className="overflow-hidden rounded-[1.15rem] border border-[#bfe3d5] bg-gradient-to-br from-[#f0faf6] via-white to-[#f5fbf9] shadow-[var(--shadow-card)]"
      aria-label="Recommendation"
    >
      <div className="p-5">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2">
            <span className="grid size-9 place-items-center rounded-xl bg-brand-700 text-white shadow-[0_8px_20px_-10px_rgba(10,107,98,0.8)]">
              <Sparkles size={17} />
            </span>
            <div>
              <p className="eyebrow">Recommended route</p>
              <h2 className="mt-0.5 text-lg font-extrabold tracking-tight text-ink-950">
                {recommendedRoute.label}
              </h2>
            </div>
          </div>
          <RiskBadge level={summary.max_risk_level} size="md" />
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          <span className="inline-flex items-center gap-1 rounded-full bg-[#dcf3e9] px-2.5 py-1 text-[11px] font-bold text-[#126044]">
            <CheckCircle2 size={12} />
            Rank #1
          </span>
          {rec.decided_by ? (
            <span className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-1 text-[11px] font-bold text-[#3b5855] ring-1 ring-[#d5e7e1]">
              <Compass size={12} className="text-brand-700" />
              Decided by {DECIDED_BY_LABELS[rec.decided_by] ?? rec.decided_by}
            </span>
          ) : null}
        </div>

        <p className="mt-3 text-sm leading-relaxed text-[#334f4c]">{rec.reason}</p>

        <div className="mt-4 grid grid-cols-2 gap-2.5">
          <div className="metric-tile !border-[#d6ebe3] !bg-white/85">
            <p className="metric-tile-label">Severe &amp; high miles</p>
            <p className="metric-tile-value">
              {formatMiles(severeAndHigh)}
              <span className="ml-1 text-[11px] font-semibold text-muted">
                {formatPercent(severeAndHigh, summary.total_represented_miles)} of trip
              </span>
            </p>
          </div>
          <div className="metric-tile !border-[#d6ebe3] !bg-white/85">
            <p className="metric-tile-label">Average risk score</p>
            <p className="metric-tile-value">
              {formatRiskScore(summary.average_risk_score)}
              <span className="ml-1 text-[11px] font-semibold text-muted">of 4.00</span>
            </p>
          </div>
          <div className="metric-tile !border-[#d6ebe3] !bg-white/85">
            <p className="metric-tile-label">Travel time</p>
            <p className="metric-tile-value">
              {Math.floor(summary.duration_minutes / 60)}h{" "}
              {Math.round(summary.duration_minutes % 60)
                .toString()
                .padStart(2, "0")}
              m
            </p>
          </div>
          <div className="metric-tile !border-[#d6ebe3] !bg-white/85">
            <p className="metric-tile-label">Arrival · {formatDay(summary.eta)}</p>
            <p className="metric-tile-value">{formatShortDateTime(summary.eta)}</p>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted">
          <span>
            {formatMiles(summary.total_distance_miles)} · {summary.total_checkpoints} checkpoints ·{" "}
            {recommendedRoute.alternative_index === 0 ? "Primary route" : "Alternative route"}
          </span>
          {onShowOnMap && (
            <button
              type="button"
              onClick={() => onShowOnMap(recommendedRoute.id)}
              className="font-bold text-brand-700 hover:text-brand-600"
            >
              Show on map →
            </button>
          )}
        </div>

        {rec.criteria.length > 0 ? (
          <div className="mt-4 border-t border-dashed border-[#cfe7df] pt-3">
            <p className="text-[10px] font-bold tracking-[0.1em] text-[#5a7873] uppercase">
              Ranking priority
            </p>
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
              {rec.criteria.map((criterion, index) => (
                <span
                  key={criterion}
                  className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold ${
                    rec.decided_by === criterion
                      ? "bg-ink-900 text-white"
                      : "bg-white text-[#4d6764] ring-1 ring-[#d9e9e4]"
                  }`}
                >
                  <span className="opacity-60">{index + 1}.</span>
                  {DECIDED_BY_LABELS[criterion] ?? criterion}
                </span>
              ))}
            </div>
          </div>
        ) : null}
      </div>
    </section>
  );
}
