import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  Clock3,
  LocateFixed,
  MapPin,
  RefreshCw,
  ShieldAlert,
  Truck,
  Waypoints,
} from "lucide-react";
import { Spinner } from "@/components/ui/Spinner";
import type { TripDetail } from "@/types/api";
import { formatDateTime, formatShortDateTime } from "@/utils/format";

interface TripSummaryHeaderProps {
  trip: TripDetail;
  onRefresh: () => void;
  refreshing: boolean;
}

export function TripSummaryHeader({ trip, onRefresh, refreshing }: TripSummaryHeaderProps) {
  const unsafe = trip.recommendation.status !== "recommended" || !trip.recommendation.available;

  return (
    <header className="card overflow-hidden">
      <div className="h-1.5 w-full bg-gradient-to-r from-brand-700 via-[#58b6a5] to-[#f0a27f]" />
      <div className="flex flex-col gap-4 p-5 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="eyebrow">Trip analysis</span>
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-extrabold tracking-wide uppercase ${
                unsafe ? "bg-[#f7e7ed] text-[#80213e]" : "bg-[#def3ea] text-[#126044]"
              }`}
            >
              {unsafe ? <ShieldAlert size={11} /> : <CheckCircle2 size={11} />}
              {unsafe ? "No safe route" : "Route recommended"}
            </span>
            <span className="text-[11px] font-medium text-muted">
              Analyzed {formatShortDateTime(trip.created_at)}
            </span>
          </div>

          <div className="mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-1.5">
            <span className="inline-flex max-w-full items-center gap-1.5 text-lg font-extrabold tracking-tight text-ink-950 sm:text-xl">
              <LocateFixed size={18} className="shrink-0 text-brand-600" />
              <span className="truncate">{trip.origin.label}</span>
            </span>
            <span className="mx-1 inline-flex items-center gap-1 text-muted" aria-hidden="true">
              <span className="hidden h-px w-6 bg-[#b7d3cc] sm:block" />
              <ArrowRight size={17} />
              <span className="hidden h-px w-6 bg-[#b7d3cc] sm:block" />
            </span>
            <span className="inline-flex max-w-full items-center gap-1.5 text-lg font-extrabold tracking-tight text-ink-950 sm:text-xl">
              <MapPin size={18} className="shrink-0 text-[#d2683f]" />
              <span className="truncate">{trip.destination.label}</span>
            </span>
          </div>

          <div className="mt-3.5 flex flex-wrap gap-2">
            <MetaChip icon={<CalendarClock size={13} />} label="Departure">
              {formatDateTime(trip.departure_time)}
            </MetaChip>
            <MetaChip icon={<Truck size={13} />} label="Load">
              {trip.load_weight_lbs.toLocaleString(undefined, { maximumFractionDigits: 0 })} lb
            </MetaChip>
            <MetaChip icon={<Waypoints size={13} />} label="Checkpoints">
              Every {trip.checkpoint_interval_miles} mi
            </MetaChip>
            <MetaChip icon={<Clock3 size={13} />} label="Routes">
              {trip.route_count} route{trip.route_count === 1 ? "" : "s"}
            </MetaChip>
          </div>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onRefresh}
            disabled={refreshing}
            className="btn btn-secondary !py-2 !text-xs"
          >
            {refreshing ? <Spinner size={13} /> : <RefreshCw size={13} />}
            {refreshing ? "Refreshing…" : "Refresh"}
          </button>
          <Link to="/" className="btn btn-primary !py-2 !text-xs">
            Plan another trip
          </Link>
        </div>
      </div>
    </header>
  );
}

function MetaChip({
  icon,
  label,
  children,
}: {
  icon: ReactNode;
  label: string;
  children: ReactNode;
}) {
  return (
    <span className="inline-flex items-center gap-2 rounded-xl border border-[#e2ece9] bg-[#f8fbfa] px-2.5 py-1.5 text-xs">
      <span className="text-brand-700">{icon}</span>
      <span className="text-[10px] font-bold tracking-wide text-muted uppercase">{label}</span>
      <span className="font-bold text-ink-900">{children}</span>
    </span>
  );
}
