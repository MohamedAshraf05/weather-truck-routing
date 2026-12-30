import { Link } from "react-router-dom";
import { Compass, Home } from "lucide-react";

export function NotFoundPage() {
  return (
    <div className="page-shell flex min-h-[60vh] items-center justify-center py-10">
      <div className="card w-full max-w-lg p-8 text-center">
        <span className="mx-auto grid size-14 place-items-center rounded-2xl bg-brand-50 text-brand-700">
          <Compass size={26} />
        </span>
        <p className="eyebrow mt-4">404 · Off course</p>
        <h1 className="mt-1 text-2xl font-extrabold tracking-tight text-ink-950">
          This route isn’t on the map
        </h1>
        <p className="mx-auto mt-2 max-w-sm text-sm leading-relaxed text-muted">
          The page you’re looking for doesn’t exist or may have moved. Head back to the planner to
          start a new weather-aware trip analysis.
        </p>
        <Link to="/" className="btn btn-primary mt-5">
          <Home size={15} /> Back to planner
        </Link>
      </div>
    </div>
  );
}
