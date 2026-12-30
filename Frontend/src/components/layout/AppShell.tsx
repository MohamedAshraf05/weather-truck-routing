import { Link, NavLink, Outlet } from "react-router-dom";
import { History, MapPinned, Route as RouteIcon } from "lucide-react";
import { HealthPill } from "@/components/layout/HealthPill";
import { API_DOCS_URL } from "@/config/env";

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `inline-flex items-center gap-2 rounded-xl px-3 py-2 text-sm font-semibold transition ${
    isActive
      ? "bg-white text-ink-950 shadow-[0_6px_18px_-10px_rgba(7,63,73,0.45)]"
      : "text-[#d3e6e2] hover:bg-white/10 hover:text-white"
  }`;

export function AppShell() {
  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-[900] border-b border-white/10 bg-ink-900 text-white shadow-[0_10px_30px_-18px_rgba(5,46,52,0.8)]">
        <div className="page-shell flex h-16 items-center justify-between gap-3">
          <Link to="/" className="group flex items-center gap-3">
            <span className="relative grid size-10 place-items-center overflow-hidden rounded-xl bg-white/10 ring-1 ring-white/20 transition group-hover:bg-white/15">
              <span className="absolute -top-1 left-2 size-2.5 rounded-full bg-[#f17f90]" />
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M4 18.5C8.5 18.5 11.5 7 16.5 7"
                  stroke="#8fd7c8"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                />
                <circle cx="4.5" cy="18.5" r="2.3" fill="#ffffff" />
                <circle cx="16.5" cy="7" r="2.3" fill="#8fd7c8" />
              </svg>
            </span>
            <span className="leading-tight">
              <span className="block text-[15px] font-extrabold tracking-tight">Spotter</span>
              <span className="block text-[10px] font-semibold tracking-[0.18em] text-[#a6cfc7] uppercase">
                Route intelligence
              </span>
            </span>
          </Link>

          <nav className="hidden items-center gap-1 rounded-2xl bg-white/[0.07] p-1 ring-1 ring-white/10 sm:flex">
            <NavLink to="/" end className={navLinkClass}>
              <MapPinned size={15} />
              Planner
            </NavLink>
            <NavLink to="/trips" className={navLinkClass}>
              <History size={15} />
              Trip history
            </NavLink>
          </nav>

          <div className="flex items-center gap-2">
            <a
              href={API_DOCS_URL}
              target="_blank"
              rel="noreferrer"
              className="hidden items-center gap-1.5 rounded-full px-2.5 py-1.5 text-xs font-semibold text-[#bfe0d9] transition hover:bg-white/10 hover:text-white lg:inline-flex"
            >
              <RouteIcon size={14} />
              API docs
            </a>
            <HealthPill />
          </div>
        </div>

        <nav className="page-shell flex items-center gap-1 border-t border-white/10 py-1.5 sm:hidden">
          <NavLink to="/" end className={navLinkClass}>
            <MapPinned size={15} />
            Planner
          </NavLink>
          <NavLink to="/trips" className={navLinkClass}>
            <History size={15} />
            History
          </NavLink>
        </nav>
      </header>

      <main className="flex-1 pb-14">
        <Outlet />
      </main>

      <footer className="border-t border-[#dbe7e3] bg-white/70">
        <div className="page-shell flex flex-col gap-1 py-5 text-xs text-muted sm:flex-row sm:items-center sm:justify-between">
          <p>
            <span className="font-semibold text-ink-800">Spotter Route Intelligence</span> ·
            Weather-aware truck routing for safer corridors.
          </p>
          <p>
            Risk scores, ETAs and forecasts are computed by the connected Django backend —
            nothing on this screen is simulated.
          </p>
        </div>
      </footer>
    </div>
  );
}
