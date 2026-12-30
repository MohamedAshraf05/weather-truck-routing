import { useState } from "react";
import { Activity, RefreshCw, WifiOff } from "lucide-react";
import { Spinner } from "@/components/ui/Spinner";
import { useHealthContext } from "@/state/HealthContext";

/** Header indicator for backend reachability plus a provider-configuration popover. */
export function HealthPill() {
  const { health, loading, error, refresh } = useHealthContext();
  const [open, setOpen] = useState(false);

  const online = Boolean(health) && !error;
  const label = loading && !health ? "Checking API" : online ? "API online" : "API offline";

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-label={label}
        className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
          online
            ? "border-[#bfe6d8] bg-[#effaf5] text-[#136b4f] hover:bg-[#e4f6ee]"
            : "border-[#f3cdd0] bg-[#fff5f5] text-[#9c2d3a] hover:bg-[#fdeaea]"
        }`}
      >
        {loading && !health ? (
          <Spinner size={12} />
        ) : online ? (
          <span className="relative flex size-2">
            <span className="absolute inline-flex size-full animate-ping rounded-full bg-[#2aa77b] opacity-60" />
            <span className="relative inline-flex size-2 rounded-full bg-[#1c8f68]" />
          </span>
        ) : (
          <WifiOff size={13} />
        )}
        <span className="hidden sm:inline">{label}</span>
      </button>

      {open ? (
        <>
          <button
            type="button"
            className="fixed inset-0 z-40 cursor-default"
            aria-label="Close backend status details"
            onClick={() => setOpen(false)}
          />
          <div
            role="dialog"
            aria-label="Backend status"
            className="absolute right-0 z-50 mt-2 w-80 max-w-[calc(100vw-2rem)] rounded-2xl border border-line bg-white p-4 shadow-[0_24px_60px_-24px_rgba(7,63,73,0.5)]"
          >
            <div className="flex items-center justify-between">
              <p className="flex items-center gap-2 text-sm font-bold text-ink-950">
                <Activity size={15} className="text-brand-700" />
                Backend status
              </p>
              <button
                type="button"
                onClick={refresh}
                className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700 hover:text-brand-600"
                disabled={loading}
              >
                <RefreshCw size={12} className={loading ? "animate-spin" : ""} />
                Refresh
              </button>
            </div>

            {loading && !health ? (
              <p className="mt-3 flex items-center gap-2 text-xs text-muted">
                <Spinner size={14} /> Contacting the API…
              </p>
            ) : error ? (
              <p className="mt-3 rounded-lg bg-[#fff5f5] p-2.5 text-xs leading-relaxed text-[#8a4048]">
                {error}
              </p>
            ) : health ? (
              <div className="mt-3 space-y-3 text-xs">
                <dl className="grid grid-cols-2 gap-2">
                  <div className="metric-tile !p-2.5">
                    <dt className="metric-tile-label">API</dt>
                    <dd className="mt-0.5 font-semibold capitalize text-ink-900">{health.status}</dd>
                  </div>
                  <div className="metric-tile !p-2.5">
                    <dt className="metric-tile-label">Database</dt>
                    <dd className="mt-0.5 font-semibold capitalize text-ink-900">
                      {health.database}
                    </dd>
                  </div>
                </dl>
                <div>
                  <p className="mb-1.5 text-[11px] font-bold tracking-wide text-[#5f7572] uppercase">
                    Providers
                  </p>
                  <ul className="space-y-1.5">
                    {(
                      [
                        ["Routing", health.providers.routing, health.configured.routing_api_key],
                        ["Geocoding", health.providers.geocoding, health.configured.geocoding_api_key],
                        ["Weather", health.providers.weather, health.configured.weather_api_key],
                      ] as const
                    ).map(([name, provider, configured]) => (
                      <li key={name} className="flex items-center justify-between gap-2">
                        <span className="text-muted">{name}</span>
                        <span className="flex items-center gap-1.5 font-medium text-ink-900">
                          {provider}
                          <span
                            className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold ${
                              configured
                                ? "bg-[#e8f6ef] text-[#146c50]"
                                : "bg-[#fff2df] text-[#8a5410]"
                            }`}
                          >
                            {configured ? "key set" : "key missing"}
                          </span>
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
                <p className="border-t border-[#e6eeeb] pt-2 text-[11px] leading-relaxed text-muted">
                  Forecast window: {health.forecast_days} days. Trip analysis and live weather
                  require configured provider keys on the backend.
                </p>
              </div>
            ) : null}
          </div>
        </>
      ) : null}
    </div>
  );
}
