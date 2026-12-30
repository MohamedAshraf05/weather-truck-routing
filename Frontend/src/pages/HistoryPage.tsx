import { Link } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  CalendarClock,
  ChevronLeft,
  ChevronRight,
  Clock3,
  History,
  MapPinned,
  Plus,
  RefreshCw,
  Route as RouteIcon,
  Truck,
  Waypoints,
} from "lucide-react";
import { useTrips } from "@/hooks/useTrips";
import { EmptyState, ErrorState } from "@/components/ui/StateViews";
import { Spinner } from "@/components/ui/Spinner";
import { DEFAULT_TRIPS_PAGE_SIZE } from "@/constants/trip";
import { formatDateTime, formatShortDateTime } from "@/utils/format";

const PAGE_SIZE = DEFAULT_TRIPS_PAGE_SIZE;

export function HistoryPage() {
  const { page, loading, error, pageNumber, setPageNumber, reload } = useTrips(PAGE_SIZE);
  const results = page?.results ?? [];
  const totalPages = page ? Math.max(1, Math.ceil(page.count / PAGE_SIZE)) : 1;

  return (
    <div className="page-shell space-y-5 pt-5 sm:pt-7">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="eyebrow">Saved analyses</p>
          <h1 className="mt-1 text-2xl font-extrabold tracking-tight text-ink-950 sm:text-3xl">
            Trip history
          </h1>
          <p className="mt-1 max-w-2xl text-sm text-muted">
            Every analysis run through the routing engine is persisted with its routes, checkpoint
            weather, risk profile and recommendation.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={reload}
            disabled={loading}
            className="btn btn-secondary !py-2.5 !text-xs"
          >
            {loading ? <Spinner size={13} /> : <RefreshCw size={13} />}
            Refresh
          </button>
          <Link to="/" className="btn btn-primary !py-2.5 !text-xs">
            <Plus size={14} />
            Plan a trip
          </Link>
        </div>
      </div>

      {error && !page ? (
        <div className="card p-6">
          <ErrorState
            title="Trip history couldn’t load"
            message={error}
            onRetry={reload}
            retryLabel="Reload history"
          />
        </div>
      ) : loading && !page ? (
        <div className="space-y-3">
          {[0, 1, 2, 3].map((item) => (
            <div key={item} className="card flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex-1 space-y-2.5">
                <div className="skeleton h-5 w-2/3 max-w-sm" />
                <div className="skeleton h-3.5 w-1/2 max-w-xs" />
                <div className="skeleton h-3.5 w-1/3 max-w-[180px]" />
              </div>
              <div className="skeleton h-9 w-28" />
            </div>
          ))}
        </div>
      ) : results.length === 0 ? (
        <div className="card p-6">
          <EmptyState
            icon={<History size={22} />}
            title="No trip analyses yet"
            description="Run your first weather-aware route analysis from the planner. It will appear here with its recommendation and route alternatives."
            action={
              <Link to="/" className="btn btn-primary !py-2.5 !text-xs">
                <Plus size={14} /> Plan your first trip
              </Link>
            }
          />
        </div>
      ) : (
        <>
          {error ? (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#f3dfb9] bg-[#fffaf0] px-4 py-2.5 text-xs text-[#7d5712]">
              <span>Couldn’t refresh the latest page: {error}</span>
              <button type="button" onClick={reload} className="font-bold underline underline-offset-2">
                Try again
              </button>
            </div>
          ) : null}

          <p className="flex items-center gap-1.5 text-xs font-semibold text-muted">
            <Clock3 size={13} />
            {page?.count ?? 0} saved trip{(page?.count ?? 0) === 1 ? "" : "s"}
            {loading ? (
              <span className="inline-flex items-center gap-1 text-brand-700">
                · <Spinner size={11} /> updating…
              </span>
            ) : null}
          </p>

          <div className={`space-y-3 transition-opacity ${loading ? "opacity-60" : "opacity-100"}`}>
            {results.map((trip) => {
              const safe = trip.recommendation_status === "recommended";
              return (
                <article
                  key={trip.id}
                  className="card group flex flex-col gap-4 p-4 transition hover:border-[#b9d8cf] hover:shadow-[0_18px_40px_-28px_rgba(7,63,73,0.55)] sm:p-5 lg:flex-row lg:items-center lg:justify-between"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-extrabold tracking-wide uppercase ${
                          safe ? "bg-[#dff3ea] text-[#126044]" : "bg-[#f7e7ed] text-[#80213e]"
                        }`}
                      >
                        {safe ? "Route recommended" : "No safe route"}
                      </span>
                      <span className="text-[11px] font-medium text-muted">
                        Created {formatShortDateTime(trip.created_at)}
                      </span>
                    </div>

                    <h2 className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-base font-extrabold tracking-tight text-ink-950 sm:text-lg">
                      <span className="inline-flex items-center gap-1.5">
                        <MapPinned size={16} className="text-brand-600" />
                        {trip.origin.label}
                      </span>
                      <ArrowRight size={15} className="text-muted" />
                      <span>{trip.destination.label}</span>
                    </h2>

                    <div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1.5 text-[11px] text-muted">
                      <span className="inline-flex items-center gap-1.5">
                        <CalendarClock size={12} />
                        Depart {formatDateTime(trip.departure_time)}
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <Truck size={12} />
                        {trip.load_weight_lbs.toLocaleString(undefined, { maximumFractionDigits: 0 })} lb
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <Waypoints size={12} />
                        Every {trip.checkpoint_interval_miles} mi
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <RouteIcon size={12} />
                        {trip.route_count} route{trip.route_count === 1 ? "" : "s"}
                      </span>
                    </div>

                    <p className="mt-2 text-xs font-semibold text-[#3f5d59]">
                      {trip.recommended_route_label
                        ? `Recommended route: ${trip.recommended_route_label}`
                        : "No eligible route was recommended"}
                    </p>
                  </div>

                  <div className="flex shrink-0 items-center gap-2">
                    <Link
                      to={`/trips/${trip.id}`}
                      className="btn btn-primary !py-2.5 !text-xs"
                    >
                      Open analysis
                      <ArrowRight size={14} />
                    </Link>
                  </div>
                </article>
              );
            })}
          </div>

          {totalPages > 1 ? (
            <div className="flex items-center justify-between gap-3 rounded-2xl border border-[#dbe7e3] bg-white px-4 py-3">
              <button
                type="button"
                onClick={() => setPageNumber(Math.max(1, pageNumber - 1))}
                disabled={pageNumber <= 1 || loading}
                className="btn btn-secondary !py-2 !text-xs"
              >
                <ChevronLeft size={14} /> Previous
              </button>
              <span className="text-xs font-semibold text-muted">
                Page {pageNumber} of {totalPages}
              </span>
              <button
                type="button"
                onClick={() => setPageNumber(Math.min(totalPages, pageNumber + 1))}
                disabled={pageNumber >= totalPages || loading}
                className="btn btn-secondary !py-2 !text-xs"
              >
                Next <ChevronRight size={14} />
              </button>
            </div>
          ) : null}
        </>
      )}

      <Link
        to="/"
        className="inline-flex items-center gap-1.5 text-xs font-bold text-brand-700 hover:text-brand-600"
      >
        <ArrowLeft size={13} /> Back to planner
      </Link>
    </div>
  );
}
