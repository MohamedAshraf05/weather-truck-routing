import { useEffect, useMemo, useRef, type ReactNode } from "react";
import {
  ArrowDownToLine,
  CloudRain,
  CloudSnow,
  Flag,
  Gauge,
  MapPin,
  MousePointerClick,
  ShieldAlert,
  Thermometer,
  Wind,
} from "lucide-react";
import { RISK_META } from "@/constants/risk";
import { LOAD_RULE_TEXT } from "@/constants/trip";
import { RiskBadge } from "@/components/ui/RiskBadge";
import type { Checkpoint, Route } from "@/types/api";
import {
  formatDateTime,
  formatMiles,
  formatRain,
  formatRiskScore,
  formatShortDateTime,
  formatSnow,
  formatWind,
  titleCase,
} from "@/utils/format";

interface CheckpointExplorerProps {
  route: Route | null;
  selectedSequence: number | null;
  onSelectCheckpoint: (sequence: number | null) => void;
}

export function CheckpointExplorer({
  route,
  selectedSequence,
  onSelectCheckpoint,
}: CheckpointExplorerProps) {
  const listRef = useRef<HTMLDivElement | null>(null);
  const checkpoints = useMemo(
    () => (route ? [...route.checkpoints].sort((a, b) => a.sequence - b.sequence) : []),
    [route],
  );
  const selected = useMemo(
    () => checkpoints.find((checkpoint) => checkpoint.sequence === selectedSequence) ?? null,
    [checkpoints, selectedSequence],
  );

  useEffect(() => {
    if (selectedSequence === null) return;
    const container = listRef.current;
    if (!container) return;
    const node = container.querySelector<HTMLElement>(
      `[data-checkpoint-seq="${selectedSequence}"]`,
    );
    if (!node) return;
    // Scroll only the checkpoint list so selecting a marker on the map never
    // yanks the page away from the map.
    const containerRect = container.getBoundingClientRect();
    const nodeRect = node.getBoundingClientRect();
    const padding = 8;
    if (nodeRect.top < containerRect.top + padding) {
      container.scrollTo({
        top: container.scrollTop - (containerRect.top - nodeRect.top) - padding,
        behavior: "smooth",
      });
    } else if (nodeRect.bottom > containerRect.bottom - padding) {
      container.scrollTo({
        top: container.scrollTop + (nodeRect.bottom - containerRect.bottom) + padding,
        behavior: "smooth",
      });
    }
  }, [selectedSequence]);

  const riskiest = useMemo(
    () =>
      [...checkpoints]
        .sort((a, b) => {
          if (b.risk.risk_score !== a.risk.risk_score) return b.risk.risk_score - a.risk.risk_score;
          return a.sequence - b.sequence;
        })
        .slice(0, 3),
    [checkpoints],
  );

  if (!route) return null;

  return (
    <section className="card overflow-hidden" aria-label="Checkpoint explorer">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e4eeeb] px-5 py-4">
        <div>
          <p className="eyebrow">Checkpoint explorer</p>
          <h2 className="section-title mt-0.5">
            {route.label} · {checkpoints.length} checkpoints
          </h2>
        </div>
        {selected ? (
          <button
            type="button"
            onClick={() => onSelectCheckpoint(null)}
            className="text-xs font-bold text-brand-700 hover:text-brand-600"
          >
            Clear selection
          </button>
        ) : (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#eef6f4] px-2.5 py-1 text-[11px] font-semibold text-[#48635f]">
            <MousePointerClick size={12} />
            Pick a checkpoint or map dot
          </span>
        )}
      </div>

      <div className="grid gap-0 lg:grid-cols-[minmax(0,0.95fr)_minmax(0,1.05fr)]">
        {/* List */}
        <div
          ref={listRef}
          className="scroll-thin max-h-[430px] overflow-y-auto border-b border-[#e4eeeb] p-3 lg:border-r lg:border-b-0"
        >
          <div className="space-y-1.5">
            {checkpoints.map((checkpoint) => (
              <CheckpointRow
                key={checkpoint.sequence}
                checkpoint={checkpoint}
                selected={checkpoint.sequence === selectedSequence}
                onSelect={() => onSelectCheckpoint(checkpoint.sequence)}
              />
            ))}
          </div>
        </div>

        {/* Detail */}
        <div className="bg-[#fbfdfc] p-4 sm:p-5">
          {selected ? (
            <CheckpointDetail checkpoint={selected} />
          ) : (
            <div className="flex h-full flex-col">
              <div className="rounded-2xl border border-dashed border-[#c9dcd6] bg-white px-4 py-5 text-center">
                <span className="mx-auto grid size-10 place-items-center rounded-full bg-brand-50 text-brand-700">
                  <MapPin size={18} />
                </span>
                <p className="mt-2 text-sm font-bold text-ink-950">Inspect a checkpoint</p>
                <p className="mx-auto mt-1 max-w-sm text-xs leading-relaxed text-muted">
                  Select any checkpoint in the list or on the map to see its forecast weather, load
                  rules applied and exactly why it was classified.
                </p>
              </div>

              <div className="mt-4">
                <p className="mb-2 flex items-center gap-1.5 text-[10px] font-bold tracking-[0.1em] text-muted uppercase">
                  <ShieldAlert size={12} className="text-[#c56a35]" />
                  Highest-risk checkpoints on this route
                </p>
                <div className="space-y-1.5">
                  {riskiest.map((checkpoint) => (
                    <button
                      key={checkpoint.sequence}
                      type="button"
                      onClick={() => onSelectCheckpoint(checkpoint.sequence)}
                      className="flex w-full items-center justify-between gap-2 rounded-xl border border-[#e2ece9] bg-white px-3 py-2 text-left transition hover:border-[#b9d6ce] hover:bg-[#f6fbf9]"
                    >
                      <span className="min-w-0">
                        <span className="block text-xs font-bold text-ink-900">
                          #{checkpoint.sequence}
                          {checkpoint.is_destination ? " · Destination" : ""}
                        </span>
                        <span className="block truncate text-[11px] text-muted">
                          {formatMiles(checkpoint.distance_from_origin_miles, 1)} ·{" "}
                          {formatShortDateTime(checkpoint.estimated_arrival_time)}
                        </span>
                      </span>
                      <RiskBadge level={checkpoint.risk.risk_level} size="sm" />
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}

function CheckpointRow({
  checkpoint,
  selected,
  onSelect,
}: {
  checkpoint: Checkpoint;
  selected: boolean;
  onSelect: () => void;
}) {
  const visual = RISK_META[checkpoint.risk.risk_level];
  return (
    <button
      type="button"
      data-checkpoint-seq={checkpoint.sequence}
      aria-pressed={selected}
      onClick={onSelect}
      className={`flex w-full items-center gap-3 rounded-xl border px-3 py-2 text-left transition ${
        selected
          ? "border-brand-600 bg-white shadow-[0_8px_20px_-16px_rgba(10,107,98,0.8)] ring-2 ring-brand-600/15"
          : "border-transparent bg-white/70 hover:border-[#d6e6e1] hover:bg-white"
      }`}
    >
      <span
        className="grid size-6 shrink-0 place-items-center rounded-full text-[10px] font-extrabold text-white"
        style={{ backgroundColor: visual.color }}
      >
        {checkpoint.sequence}
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex items-center gap-1.5 text-xs font-bold text-ink-950">
          {checkpoint.is_destination ? (
            <>
              <Flag size={11} className="text-[#c56a35]" /> Destination ·{" "}
            </>
          ) : null}
          {formatMiles(checkpoint.distance_from_origin_miles, 1)}
        </span>
        <span className="block truncate text-[11px] text-muted">
          {formatShortDateTime(checkpoint.estimated_arrival_time)}
          {checkpoint.weather.available ? "" : " · no forecast"}
        </span>
      </span>
      <RiskBadge level={checkpoint.risk.risk_level} size="xs" showDot={false} />
    </button>
  );
}

function CheckpointDetail({ checkpoint }: { checkpoint: Checkpoint }) {
  const { risk, weather } = checkpoint;
  const breakdown: Array<{ label: string; value: Checkpoint["risk"]["risk_level"] | null; muted?: boolean }> = [
    { label: "Overall risk", value: risk.risk_level },
    { label: "Base risk (load-unaware)", value: risk.base_risk_level, muted: true },
    { label: "Wind (no load adjustment)", value: risk.wind_risk, muted: true },
    { label: "Wind with load rule", value: risk.wind_risk_with_load },
    { label: "Rain", value: risk.rain_risk },
    { label: "Snow", value: risk.snow_risk },
  ];

  return (
    <div className="animate-rise">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-[10px] font-bold tracking-[0.1em] text-muted uppercase">
            {checkpoint.is_destination ? "Destination checkpoint" : "Checkpoint"} #{checkpoint.sequence}
          </p>
          <h3 className="mt-0.5 text-lg font-extrabold tracking-tight text-ink-950">
            {formatMiles(checkpoint.distance_from_origin_miles, 1)} from origin
          </h3>
          <p className="mt-0.5 text-xs text-muted">
            ETA {formatDateTime(checkpoint.estimated_arrival_time)} · segment{" "}
            {formatMiles(checkpoint.segment_length_miles, 1)}
          </p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <RiskBadge level={risk.risk_level} size="md" />
          <span className="text-[10px] font-semibold text-muted">
            Score {formatRiskScore(risk.risk_score)} / 4
          </span>
        </div>
      </div>

      {!weather.available ? (
        <div className="mt-3 flex items-start gap-2 rounded-xl border border-[#ecd8dd] bg-[#fbf3f5] px-3 py-2.5 text-xs leading-relaxed text-[#7c3040]">
          <ShieldAlert size={14} className="mt-0.5 shrink-0" />
          <span>
            <strong className="font-bold">Weather {titleCase(weather.status)}.</strong> No usable
            forecast matched this checkpoint’s arrival hour, so it is classified fail-safe as No
            Travel.
          </span>
        </div>
      ) : null}

      <div className="mt-4 grid grid-cols-3 gap-2">
        <WeatherTile
          icon={<Wind size={14} />}
          label="Wind"
          value={formatWind(weather.wind_speed_mph)}
          tone="wind"
        />
        <WeatherTile
          icon={<CloudRain size={14} />}
          label="Rain"
          value={formatRain(weather.rain_inches_per_hour)}
          tone="rain"
        />
        <WeatherTile
          icon={<CloudSnow size={14} />}
          label="Snow"
          value={formatSnow(weather.snow_inches_per_hour)}
          tone="snow"
        />
      </div>

      <div className="mt-4 rounded-xl border border-[#e2ece9] bg-white p-3.5">
        <p className="flex items-center gap-1.5 text-[10px] font-bold tracking-[0.1em] text-muted uppercase">
          <Gauge size={12} /> Risk breakdown
        </p>
        <dl className="mt-2 grid grid-cols-1 gap-x-5 gap-y-1.5 sm:grid-cols-2">
          {breakdown.map((item) => (
            <div
              key={item.label}
              className="flex items-center justify-between gap-2 border-b border-dashed border-[#edf3f1] pb-1.5 last:border-0 sm:[&:nth-last-child(2)]:border-0"
            >
              <dt className={`text-[11px] ${item.muted ? "text-muted" : "font-semibold text-ink-800"}`}>
                {item.label}
              </dt>
              <dd>
                {item.value ? (
                  <RiskBadge level={item.value} size="xs" />
                ) : (
                  <span className="text-[11px] text-muted">—</span>
                )}
              </dd>
            </div>
          ))}
        </dl>
      </div>

      {risk.load_rule_applied ? (
        <div className="mt-3 flex items-start gap-2 rounded-xl border border-[#f0d9bd] bg-[#fff9f0] px-3 py-2.5 text-xs leading-relaxed text-[#7a4b13]">
          <ArrowDownToLine size={14} className="mt-0.5 shrink-0" />
          <span>
            <strong className="font-bold">Load rule applied:</strong>{" "}
            {LOAD_RULE_TEXT[risk.load_rule_applied] ?? titleCase(risk.load_rule_applied)}
          </span>
        </div>
      ) : null}

      <div className="mt-3 rounded-xl border border-[#e2ece9] bg-white p-3.5">
        <p className="flex items-center gap-1.5 text-[10px] font-bold tracking-[0.1em] text-muted uppercase">
          <Thermometer size={12} /> Why this classification
        </p>
        <ul className="mt-2 space-y-1.5">
          {risk.risk_basis.map((line, index) => (
            <li key={`${index}-${line}`} className="flex items-start gap-2 text-[11px] leading-relaxed text-[#3d5754]">
              <span
                className="mt-1.5 size-1.5 shrink-0 rounded-full"
                style={{ backgroundColor: RISK_META[risk.risk_level].color }}
              />
              <span>{line}</span>
            </li>
          ))}
        </ul>
        {risk.base_risk_basis.length > 0 &&
        risk.base_risk_basis.join("|") !== risk.risk_basis.join("|") ? (
          <p className="mt-2.5 border-t border-dashed border-[#e7efed] pt-2 text-[10px] leading-relaxed text-muted">
            Before load rules: {risk.base_risk_basis.join(" ")}
          </p>
        ) : null}
      </div>

      {weather.forecast_time ? (
        <p className="mt-3 text-[10px] text-muted">
          Matched forecast valid at {formatDateTime(weather.forecast_time)}
          {weather.weather_code !== null ? ` · WMO code ${weather.weather_code}` : ""}
        </p>
      ) : null}
    </div>
  );
}

function WeatherTile({
  icon,
  label,
  value,
  tone,
}: {
  icon: ReactNode;
  label: string;
  value: string;
  tone: "wind" | "rain" | "snow";
}) {
  const tones: Record<typeof tone, string> = {
    wind: "bg-[#eef7f5] text-[#0f6e64]",
    rain: "bg-[#eef3fb] text-[#2f5fa8]",
    snow: "bg-[#f2f6fb] text-[#4b6b94]",
  };
  return (
    <div className="rounded-xl border border-[#e2ece9] bg-white p-2.5">
      <p className="flex items-center gap-1 text-[10px] font-bold tracking-wide text-muted uppercase">
        <span className={`grid size-5 place-items-center rounded-md ${tones[tone]}`}>{icon}</span>
        {label}
      </p>
      <p className="mt-1.5 text-sm font-extrabold text-ink-950">{value}</p>
    </div>
  );
}
