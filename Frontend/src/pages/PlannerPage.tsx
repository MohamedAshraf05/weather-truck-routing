import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Clock3,
  CloudSun,
  Compass,
  Layers3,
  MapPinned,
  Radar,
  ShieldCheck,
  Sparkles,
  Waypoints,
} from "lucide-react";
import { PlannerForm } from "@/components/planner/PlannerForm";
import { RiskBadge } from "@/components/ui/RiskBadge";
import { RISK_META, RISK_ORDER } from "@/constants/risk";
import { useTrips } from "@/hooks/useTrips";
import { useHealthContext } from "@/state/HealthContext";
import type { TripDetail, TripSummary } from "@/types/api";
import { createInitialFormState } from "@/utils/planner";
import { formatShortDateTime } from "@/utils/format";

const FEATURES = [
  {
    icon: Compass,
    title: "Compare up to three routes",
    copy: "Every alternative is scored across severe miles, high-risk miles, average risk and travel time so trade-offs are explicit.",
  },
  {
    icon: Waypoints,
    title: "Checkpoint-level weather",
    copy: "Wind, rain and snow are evaluated at each checkpoint’s estimated arrival time, with load-adjusted wind rules applied automatically.",
  },
  {
    icon: Radar,
    title: "48-hour corridor forecast",
    copy: "A heatmap of corridor cells shows where and when conditions deteriorate — step through every hour before you dispatch.",
  },
];

export function PlannerPage() {
  const navigate = useNavigate();
  const { health } = useHealthContext();
  const recent = useTrips(3);

  const handleCreated = (trip: TripDetail) => {
    navigate(`/trips/${trip.id}`, { state: { trip } });
  };

  const recentTrips = recent.page?.results ?? [];

  return (
    <div className="page-shell space-y-6 pt-5 sm:pt-7">
      {/* Hero */}
      <section className="relative overflow-hidden rounded-[1.6rem] border border-[#0d5660] bg-ink-900 text-white shadow-[0_28px_70px_-40px_rgba(5,46,52,0.9)]">
        <div
          className="pointer-events-none absolute inset-0 opacity-90"
          style={{
            background:
              "radial-gradient(620px 300px at 88% -10%, rgba(241,127,144,0.34), transparent 62%), radial-gradient(560px 340px at 12% 115%, rgba(76,183,166,0.45), transparent 60%), linear-gradient(120deg, #073f49 0%, #0a4c56 55%, #0b5a60 100%)",
          }}
        />
        <svg
          className="pointer-events-none absolute inset-0 h-full w-full opacity-[0.14]"
          aria-hidden="true"
        >
          <defs>
            <pattern id="hero-grid" width="44" height="44" patternUnits="userSpaceOnUse">
              <path d="M44 0H0v44" fill="none" stroke="white" strokeWidth="0.6" />
            </pattern>
          </defs>
          <rect width="100%" height="100%" fill="url(#hero-grid)" />
        </svg>
        <svg
          className="pointer-events-none absolute -right-10 bottom-0 hidden h-full w-[55%] lg:block"
          viewBox="0 0 620 360"
          fill="none"
          preserveAspectRatio="xMaxYMax slice"
          aria-hidden="true"
        >
          <path
            d="M40 330 C 150 300, 180 180, 300 170 S 470 110, 590 34"
            stroke="rgba(255,255,255,0.22)"
            strokeWidth="3"
            strokeDasharray="2 10"
            strokeLinecap="round"
          />
          <path
            d="M90 350 C 210 300, 230 220, 350 194 S 500 120, 620 62"
            stroke="rgba(143,215,200,0.5)"
            strokeWidth="5"
            strokeLinecap="round"
          />
          {[
            [90, 350, "#8fd7c8"],
            [232, 256, "#f4c76b"],
            [350, 194, "#f08a5d"],
            [498, 122, "#f17f90"],
            [620, 62, "#ffffff"],
          ].map(([x, y, color]) => (
            <g key={`${x}-${y}`}>
              <circle cx={x as number} cy={y as number} r="14" fill={color as string} opacity="0.18" />
              <circle
                cx={x as number}
                cy={y as number}
                r="6.5"
                fill={color as string}
                stroke="#073f49"
                strokeWidth="2"
              />
            </g>
          ))}
        </svg>

        <div className="relative grid gap-8 px-5 py-8 sm:px-8 sm:py-10 lg:grid-cols-[1.22fr_0.78fr] lg:items-center lg:px-10 lg:py-12">
          <div>
            <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-[11px] font-bold tracking-[0.12em] uppercase backdrop-blur">
              <Sparkles size={12} className="text-[#f6b0ba]" />
              Weather-aware truck routing
            </span>
            <h1 className="mt-4 max-w-2xl text-3xl leading-[1.08] font-extrabold tracking-[-0.03em] sm:text-4xl lg:text-[2.9rem]">
              See the weather before you commit the load.
            </h1>
            <p className="mt-4 max-w-xl text-sm leading-relaxed text-[#c6e1dc] sm:text-[15px]">
              Compare route alternatives checkpoint by checkpoint, understand exactly which weather
              condition drives each risk level, and inspect the next 48 hours across the entire
              corridor — all computed live by the routing backend.
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              {[
                "Load-adjusted wind rules",
                "Distance-weighted risk",
                "48-hour corridor heatmap",
                "Explainable recommendation",
              ].map((item) => (
                <span
                  key={item}
                  className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-2.5 py-1 text-[11px] font-semibold text-[#dcf0ec] ring-1 ring-white/10"
                >
                  <CheckCircle2 size={12} className="text-[#8fd7c8]" />
                  {item}
                </span>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-white/15 bg-white/[0.08] p-4 backdrop-blur-md sm:p-5">
            <p className="flex items-center gap-2 text-[11px] font-bold tracking-[0.12em] text-[#a9d6cd] uppercase">
              <MapPinned size={14} /> Inside every analysis
            </p>
            <ul className="mt-3 space-y-3">
              {[
                {
                  icon: Compass,
                  title: "Ranked route alternatives",
                  copy: "Recommended first, with every delta against it.",
                },
                {
                  icon: Layers3,
                  title: "Synchronized risk map",
                  copy: "Routes, checkpoints and heatmap respond together.",
                },
                {
                  icon: BarChart3,
                  title: "48-hour risk timeline",
                  copy: "Scrub or play every forecast hour from now to +48 h.",
                },
              ].map((item) => (
                <li key={item.title} className="flex items-start gap-3">
                  <span className="grid size-8 shrink-0 place-items-center rounded-xl bg-white/10 text-[#9ddacf]">
                    <item.icon size={15} />
                  </span>
                  <span>
                    <span className="block text-[13px] font-bold text-white">{item.title}</span>
                    <span className="block text-[11px] leading-relaxed text-[#b7d6d1]">
                      {item.copy}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      {/* Planner form */}
      <PlannerForm initialForm={createInitialFormState()} onCreated={handleCreated} />

      {/* Features + methodology snapshot */}
      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
        <div className="grid gap-4 sm:grid-cols-3">
          {FEATURES.map((feature) => (
            <article key={feature.title} className="card card-pad">
              <span className="grid size-10 place-items-center rounded-xl bg-brand-50 text-brand-700">
                <feature.icon size={19} />
              </span>
              <h3 className="mt-3 text-sm font-extrabold tracking-tight text-ink-950">
                {feature.title}
              </h3>
              <p className="mt-1.5 text-xs leading-relaxed text-muted">{feature.copy}</p>
            </article>
          ))}
        </div>

        <section className="card card-pad">
          <div className="flex items-center justify-between gap-2">
            <div>
              <p className="eyebrow">Risk scale</p>
              <h2 className="section-title mt-0.5">How severity is classified</h2>
            </div>
            <ShieldCheck size={20} className="text-brand-700" />
          </div>
          <ul className="mt-3 space-y-2">
            {RISK_ORDER.map((level) => (
              <li
                key={level}
                className="flex items-start justify-between gap-3 rounded-xl border border-[#e7efec] bg-[#fbfdfc] px-3 py-2"
              >
                <span className="text-[11px] leading-relaxed text-[#49625f]">
                  {RISK_META[level].summary}
                </span>
                <RiskBadge level={level} size="sm" />
              </li>
            ))}
          </ul>
          <p className="mt-3 text-[11px] leading-relaxed text-muted">
            A checkpoint takes the most severe classification among load-adjusted wind, rain and
            snow. Routes touching No Travel conditions are never recommended.
          </p>
        </section>
      </div>

      {/* Recent analyses */}
      {recentTrips.length > 0 ? (
        <section className="card overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e4eeeb] px-5 py-4">
            <div>
              <p className="eyebrow">Pick up where you left off</p>
              <h2 className="section-title mt-0.5">Recent analyses</h2>
            </div>
            <Link
              to="/trips"
              className="inline-flex items-center gap-1 text-xs font-bold text-brand-700 hover:text-brand-600"
            >
              View all trips <ArrowRight size={13} />
            </Link>
          </div>
          <div className="grid gap-3 p-4 sm:grid-cols-2 sm:p-5 xl:grid-cols-3">
            {recentTrips.map((trip) => (
              <RecentTripCard key={trip.id} trip={trip} />
            ))}
          </div>
        </section>
      ) : null}

      {/* Provider / data honesty strip */}
      <section className="flex flex-col gap-2 rounded-2xl border border-[#d6e6e1] bg-white/70 px-4 py-3.5 text-xs text-muted sm:flex-row sm:items-center sm:justify-between">
        <p className="flex items-start gap-2 leading-relaxed">
          <CloudSun size={15} className="mt-0.5 shrink-0 text-brand-700" />
          <span>
            Every metric, forecast and recommendation on this screen comes from the Django API.
            When provider data is missing, the backend marks checkpoints fail-safe as No Travel
            and flags the gap rather than estimating weather.
          </span>
        </p>
        <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-[#eff7f5] px-2.5 py-1 text-[11px] font-semibold text-[#3f5d59]">
          <Clock3 size={12} />
          {health?.forecast_days ?? 16}-day departure window
        </span>
      </section>
    </div>
  );
}

function RecentTripCard({ trip }: { trip: TripSummary }) {
  const safe = trip.recommendation_status === "recommended";
  return (
    <Link
      to={`/trips/${trip.id}`}
      className="group flex flex-col justify-between gap-3 rounded-2xl border border-[#e2ece9] bg-[#fbfdfc] p-3.5 transition hover:border-[#b5d6cc] hover:bg-white hover:shadow-[0_14px_30px_-22px_rgba(7,63,73,0.6)]"
    >
      <div>
        <div className="flex items-start justify-between gap-2">
          <p className="text-sm font-extrabold text-ink-950">
            {trip.origin.label} <span className="mx-0.5 text-muted">→</span> {trip.destination.label}
          </p>
          <span
            className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-extrabold ${
              safe ? "bg-[#dff3ea] text-[#126044]" : "bg-[#f7e7ed] text-[#80213e]"
            }`}
          >
            {safe ? "Route found" : "No safe route"}
          </span>
        </div>
        <p className="mt-1 text-[11px] text-muted">
          Depart {formatShortDateTime(trip.departure_time)} · {trip.route_count} route
          {trip.route_count === 1 ? "" : "s"} · every {trip.checkpoint_interval_miles} mi
        </p>
      </div>
      <div className="flex items-center justify-between text-[11px] font-semibold text-muted">
        <span>
          {trip.recommended_route_label
            ? `Recommended: ${trip.recommended_route_label}`
            : "No eligible route"}
        </span>
        <span className="inline-flex items-center gap-1 font-bold text-brand-700 transition group-hover:translate-x-0.5">
          Open <ArrowRight size={12} />
        </span>
      </div>
    </Link>
  );
}

