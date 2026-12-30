import { useEffect } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { ArrowLeft, History } from "lucide-react";
import { TripWorkspace } from "@/components/analysis/TripWorkspace";
import type { TripDetail } from "@/types/api";

interface TripLocationState {
  trip?: TripDetail;
}

export function TripPage() {
  const { tripId = "" } = useParams();
  const location = useLocation();
  const state = location.state as TripLocationState | null;
  const initialTrip = state?.trip && state.trip.id === tripId ? state.trip : null;

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "auto" });
  }, [tripId]);

  return (
    <div className="page-shell space-y-4 pt-5 sm:pt-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 rounded-xl px-1 py-1 text-xs font-bold text-ink-800 transition hover:text-brand-700"
        >
          <ArrowLeft size={14} />
          Back to planner
        </Link>
        <Link
          to="/trips"
          className="inline-flex items-center gap-1.5 rounded-xl border border-[#d6e6e1] bg-white px-3 py-1.5 text-xs font-bold text-ink-800 transition hover:bg-[#f2f9f7]"
        >
          <History size={13} />
          Trip history
        </Link>
      </div>

      {tripId ? (
        <TripWorkspace key={tripId} tripId={tripId} initialTrip={initialTrip} />
      ) : null}
    </div>
  );
}
