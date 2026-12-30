import { useMemo, useState } from "react";
import {
  BarChart3,
  CloudRain,
  CloudSnow,
  Droplets,
  Gauge,
  Route as RouteIcon,
  ThermometerSun,
  Wind,
} from "lucide-react";
import type { HourAggregate } from "@/hooks/useTripWorkspace";
import type { ForecastCell, HeatmapResponse } from "@/types/api";
import { RISK_META, RISK_ORDER, type WeatherLayer } from "@/constants/risk";
import { RiskBadge } from "@/components/ui/RiskBadge";
import { Spinner } from "@/components/ui/Spinner";
import {
  formatHourOffset,
  formatRain,
  formatRiskScore,
  formatShortDateTime,
  formatSnow,
  formatWind,
  parseDate,
} from "@/utils/format";

interface ForecastPanelProps {
  heatmap: HeatmapResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  aggregates: HourAggregate[];
  hourCells: ForecastCell[];
  targetTime: string | null;
  forecastHour: number;
  onHourChange: (hour: number) => void;
  layer: WeatherLayer;
}

const AXIS_STOPS: Array<{ score: number; label: string }> = [
  { score: 4, label: "No travel" },
  { score: 3, label: "Severe" },
  { score: 2, label: "High" },
  { score: 1, label: "Moderate" },
  { score: 0, label: "Low" },
];

const CHART_LEFT_GUTTER = "4.35rem";

function weatherSummary(cells: ForecastCell[]) {
  const withWeather = cells.filter(
    (cell) => cell.weather_status === "available" && cell.weather !== null,
  );
  if (withWeather.length === 0) {
    return { available: 0, avgWind: null, maxWind: null, avgRain: null, avgSnow: null };
  }
  let windSum = 0;
  let maxWind = 0;
  let rainSum = 0;
  let snowSum = 0;
  for (const cell of withWeather) {
    const weather = cell.weather!;
    windSum += weather.wind_speed_mph;
    maxWind = Math.max(maxWind, weather.wind_speed_mph);
    rainSum += weather.rain_inches_per_hour;
    snowSum += weather.snow_inches_per_hour;
  }
  return {
    available: withWeather.length,
    avgWind: windSum / withWeather.length,
    maxWind,
    avgRain: rainSum / withWeather.length,
    avgSnow: snowSum / withWeather.length,
  };
}

export function ForecastPanel({
  heatmap,
  loading,
  error,
  onRetry,
  aggregates,
  hourCells,
  targetTime,
  forecastHour,
  onHourChange,
  layer,
}: ForecastPanelProps) {
  const [hoverHour, setHoverHour] = useState<number | null>(null);
  const selectedAggregate = aggregates.find((item) => item.hour === forecastHour) ?? null;
  const focusAggregate =
    aggregates.find((item) => item.hour === hoverHour) ?? selectedAggregate ?? null;
  const weather = useMemo(() => weatherSummary(hourCells), [hourCells]);

  const extremes = useMemo(() => {
    const scored = aggregates.filter((item) => item.averageRiskScore !== null);
    if (scored.length === 0) return null;
    let peak = scored[0];
    let lowest = scored[0];
    for (const item of scored) {
      if ((item.averageRiskScore ?? 0) > (peak.averageRiskScore ?? 0)) peak = item;
      if ((item.averageRiskScore ?? 0) < (lowest.averageRiskScore ?? 0)) lowest = item;
    }
    return { peak, lowest };
  }, [aggregates]);

  const layerLabel =
    layer === "overall"
      ? "Overall risk"
      : layer === "wind"
        ? "Wind"
        : layer === "rain"
          ? "Rain"
          : "Snow";

  const selectedNoForecast = selectedAggregate !== null && selectedAggregate.available === 0;
  const focusIsHover = focusAggregate !== null && focusAggregate.hour !== forecastHour;

  return (
    <section className="card overflow-hidden" aria-label="48-hour corridor forecast">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e4eeeb] px-5 py-4">
        <div className="flex items-center gap-2.5">
          <span className="grid size-9 place-items-center rounded-xl bg-brand-50 text-brand-700">
            <BarChart3 size={18} />
          </span>
          <div>
            <p className="eyebrow">48-hour forecast</p>
            <h2 className="section-title mt-0.5">Corridor risk timeline</h2>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-[11px] font-semibold text-muted">
          <span className="rounded-full bg-[#eef6f4] px-2.5 py-1">
            {heatmap?.cell_count ?? 0} corridor cells
          </span>
          <span className="rounded-full bg-[#eef6f4] px-2.5 py-1">
            Bar height = avg risk score (0–4) · color = risk mix
          </span>
        </div>
      </div>

      {loading ? (
        <div className="space-y-4 p-5">
          <div className="flex items-center gap-2 text-xs font-semibold text-muted">
            <Spinner size={14} /> Building the 48-hour corridor heatmap from forecast weather…
          </div>
          <div className="skeleton h-[230px] w-full !rounded-2xl" />
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {[0, 1, 2, 3].map((item) => (
              <div key={item} className="skeleton h-[66px] w-full" />
            ))}
          </div>
        </div>
      ) : error ? (
        <div className="p-5">
          <div className="flex flex-col items-start justify-between gap-3 rounded-2xl border border-[#f3cdd0] bg-[#fff7f7] p-4 sm:flex-row sm:items-center">
            <div className="text-xs leading-relaxed text-[#8a4048]">
              <p className="text-sm font-bold text-[#7c1f2a]">48-hour heatmap unavailable</p>
              <p className="mt-0.5">{error}</p>
            </div>
            <button type="button" className="btn btn-secondary !py-2 !text-xs" onClick={onRetry}>
              Retry heatmap
            </button>
          </div>
        </div>
      ) : !heatmap || aggregates.length === 0 ? (
        <div className="p-5">
          <div className="rounded-2xl border border-dashed border-[#c9dcd6] bg-[#f8fbfa] px-4 py-8 text-center text-sm text-muted">
            No corridor heatmap data is available for this trip yet.
          </div>
        </div>
      ) : (
        <div className="grid gap-0 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
          {/* Chart column */}
          <div className="min-w-0 border-b border-[#e4eeeb] p-4 sm:p-5 xl:border-r xl:border-b-0">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                <span className="text-2xl font-extrabold tracking-tight text-ink-950">
                  {formatHourOffset(focusAggregate?.hour ?? forecastHour)}
                </span>
                <span className="text-xs font-semibold text-muted">
                  {focusIsHover ? "Preview · " : ""}
                  {formatShortDateTime(
                    focusAggregate && focusIsHover
                      ? offsetIso(heatmap.base_time, focusAggregate.hour)
                      : targetTime ?? offsetIso(heatmap.base_time, forecastHour),
                  )}
                </span>
              </div>
              {focusAggregate ? (
                <div className="flex flex-wrap items-center gap-1.5">
                  {RISK_ORDER.map((level) =>
                    (focusAggregate.counts[level] ?? 0) > 0 ? (
                      <span
                        key={level}
                        className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold"
                        style={{
                          backgroundColor: RISK_META[level].tint,
                          color: RISK_META[level].ink,
                        }}
                      >
                        <span
                          className="size-1.5 rounded-full"
                          style={{ backgroundColor: RISK_META[level].color }}
                        />
                        {RISK_META[level].name} {focusAggregate.counts[level]}
                      </span>
                    ) : null,
                  )}
                  {focusAggregate.unavailable > 0 ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-[#eef2f1] px-2 py-0.5 text-[10px] font-bold text-[#5b6f6c]">
                      <span className="size-1.5 rounded-full bg-[#b7c6c3]" />
                      No forecast {focusAggregate.unavailable}
                    </span>
                  ) : null}
                </div>
              ) : null}
            </div>

            <div className="relative mt-2 h-[224px]">
              {/* Grid lines and y-axis labels (inside the chart box) */}
              {AXIS_STOPS.map((stop) => {
                const top = `${100 - (stop.score / 4) * 100}%`;
                return (
                  <div key={stop.score} className="pointer-events-none absolute inset-x-0" style={{ top }}>
                    <span className="absolute left-0 w-[2.55rem] -translate-y-1/2 text-right text-[10px] font-bold whitespace-nowrap text-[#68807c]">
                      {stop.label}
                    </span>
                    <span className="absolute left-[2.7rem] w-3 -translate-y-1/2 text-right text-[9px] font-semibold text-[#93a6a2]">
                      {stop.score}
                    </span>
                    <span
                      className="absolute right-0 border-t"
                      style={{
                        left: CHART_LEFT_GUTTER,
                        borderColor: stop.score === 0 ? "#a9c5bd" : "#e2ece9",
                        borderTopStyle: stop.score === 0 ? "solid" : "dashed",
                      }}
                    />
                  </div>
                );
              })}

              {/* Bars */}
              <div
                className="absolute inset-y-0 right-0 flex items-stretch gap-[2px]"
                style={{ left: CHART_LEFT_GUTTER }}
              >
                {aggregates.map((aggregate) => {
                  const avg = aggregate.averageRiskScore ?? 0;
                  const noForecast = aggregate.available === 0;
                  const barHeight = noForecast ? 100 : Math.max(3, (avg / 4) * 100);
                  const isSelected = aggregate.hour === forecastHour;
                  const isHovered = aggregate.hour === hoverHour;
                  const date = parseDate(offsetIso(heatmap.base_time, aggregate.hour));
                  const levelSummary = RISK_ORDER.filter((level) => (aggregate.counts[level] ?? 0) > 0)
                    .map((level) => `${RISK_META[level].name} ${aggregate.counts[level]}`)
                    .join(", ");
                  return (
                    <button
                      key={aggregate.hour}
                      type="button"
                      aria-label={`Hour offset ${aggregate.hour}: ${
                        noForecast
                          ? "no forecast available"
                          : `average risk ${formatRiskScore(avg)} among ${aggregate.available} cells with forecast`
                      }`}
                      aria-pressed={isSelected}
                      onMouseEnter={() => setHoverHour(aggregate.hour)}
                      onMouseLeave={() =>
                        setHoverHour((current) => (current === aggregate.hour ? null : current))
                      }
                      onFocus={() => setHoverHour(aggregate.hour)}
                      onBlur={() =>
                        setHoverHour((current) => (current === aggregate.hour ? null : current))
                      }
                      onClick={() => onHourChange(aggregate.hour)}
                      className={`group relative flex h-full flex-1 cursor-pointer flex-col justify-end rounded-t-md pb-0 transition-colors focus-visible:outline-offset-0 ${
                        isSelected
                          ? "bg-brand-100/70"
                          : isHovered
                            ? "bg-[#f0f6f4]"
                            : "bg-transparent"
                      }`}
                      title={`${formatHourOffset(aggregate.hour)}${
                        date ? ` · ${formatShortDateTime(date.toISOString())}` : ""
                      } · ${
                        noForecast
                          ? "No forecast data for these cells"
                          : `Avg risk ${formatRiskScore(avg)} · ${levelSummary}${
                              aggregate.unavailable > 0
                                ? ` · No forecast ${aggregate.unavailable}`
                                : ""
                            }`
                      }`}
                    >
                      {noForecast ? (
                        <span
                          aria-hidden="true"
                          className="mx-auto block h-full w-[70%] min-w-[3px] rounded-t-[3px] border border-dashed border-[#b9c9c5] opacity-80"
                          style={{
                            background:
                              "repeating-linear-gradient(135deg, #f1f5f4 0 4px, #dde7e4 4px 8px)",
                          }}
                        />
                      ) : (
                        <span
                          className="mx-auto flex w-[70%] min-w-[3px] flex-col-reverse overflow-hidden rounded-t-[3px] transition-opacity"
                          style={{ height: `${barHeight}%` }}
                        >
                          {RISK_ORDER.map((level) => {
                            const count = aggregate.counts[level] ?? 0;
                            if (count === 0) return null;
                            return (
                              <span
                                key={level}
                                style={{
                                  flexGrow: count,
                                  flexBasis: 0,
                                  backgroundColor: RISK_META[level].color,
                                  minHeight: 1,
                                }}
                              />
                            );
                          })}
                          {aggregate.unavailable > 0 ? (
                            <span
                              style={{
                                flexGrow: aggregate.unavailable,
                                flexBasis: 0,
                                minHeight: 1,
                                background:
                                  "repeating-linear-gradient(135deg, #e8eeec 0 3px, #c9d6d2 3px 6px)",
                              }}
                            />
                          ) : null}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* X-axis labels */}
            <div
              className="mt-1.5 flex justify-between text-[10px] font-bold text-muted"
              style={{ marginLeft: CHART_LEFT_GUTTER }}
            >
              {[0, 12, 24, 36, 48].map((tick) => (
                <span key={tick} className="flex-1 text-center first:text-left last:text-right">
                  {tick === 0 ? "Now" : `+${tick}h`}
                </span>
              ))}
            </div>

            <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-dashed border-[#e2ece9] pt-3">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
                {RISK_ORDER.map((level) => (
                  <span key={level} className="inline-flex items-center gap-1.5 text-[10px] font-semibold text-muted">
                    <span className="size-2 rounded-sm" style={{ backgroundColor: RISK_META[level].color }} />
                    {RISK_META[level].name}
                  </span>
                ))}
                <span className="inline-flex items-center gap-1.5 text-[10px] font-semibold text-muted">
                  <span
                    className="size-2 rounded-sm border border-dashed border-[#b9c9c5]"
                    style={{
                      background:
                        "repeating-linear-gradient(135deg, #f1f5f4 0 2px, #cfdcd8 2px 4px)",
                    }}
                  />
                  No forecast
                </span>
              </div>
              {extremes ? (
                <div className="flex flex-wrap gap-1.5 text-[10px] font-bold">
                  <span className="rounded-full bg-[#fdeff0] px-2 py-0.5 text-[#a12531]">
                    Peak avg risk {formatHourOffset(extremes.peak.hour)} ·{" "}
                    {formatRiskScore(extremes.peak.averageRiskScore ?? 0)}
                  </span>
                  <span className="rounded-full bg-[#e9f7f1] px-2 py-0.5 text-[#126044]">
                    Lowest avg risk {formatHourOffset(extremes.lowest.hour)} ·{" "}
                    {formatRiskScore(extremes.lowest.averageRiskScore ?? 0)}
                  </span>
                </div>
              ) : null}
            </div>
            <p className="mt-2 text-[10px] leading-relaxed text-muted">
              Click any hour to move the forecast slider. Averages use only cells with a forecast;
              cells without one are treated fail-safe as No Travel by the backend and shown as
              hatched “No forecast” bars.
            </p>
          </div>

          {/* Snapshot column */}
          <div className="min-w-0 p-4 sm:p-5">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="flex items-center gap-1.5 text-[11px] font-bold tracking-[0.08em] text-brand-700 uppercase">
                  <ThermometerSun size={14} />
                  Snapshot at {formatHourOffset(forecastHour)}
                </p>
                <p className="mt-1 text-sm font-bold text-ink-950">
                  {formatShortDateTime(targetTime)}
                </p>
              </div>
              {selectedNoForecast ? (
                <span className="inline-flex items-center rounded-full bg-[#eef2f1] px-2.5 py-1 text-[11px] font-bold text-[#5b6f6c]">
                  No forecast
                </span>
              ) : selectedAggregate?.worstLevel ? (
                <RiskBadge level={selectedAggregate.worstLevel} size="sm" />
              ) : null}
            </div>

            <div className="mt-3 grid grid-cols-2 gap-2">
              <div className="metric-tile">
                <p className="metric-tile-label flex items-center gap-1">
                  <Gauge size={11} /> Avg risk
                </p>
                <p className="metric-tile-value">
                  {selectedAggregate?.averageRiskScore !== null &&
                  selectedAggregate?.averageRiskScore !== undefined
                    ? formatRiskScore(selectedAggregate.averageRiskScore)
                    : "—"}
                  {selectedAggregate?.averageRiskScore !== null &&
                  selectedAggregate?.averageRiskScore !== undefined ? (
                    <span className="ml-1 text-[10px] font-semibold text-muted">/ 4</span>
                  ) : null}
                </p>
              </div>
              <div className="metric-tile">
                <p className="metric-tile-label flex items-center gap-1">
                  <RouteIcon size={11} /> Severe or worse
                </p>
                <p
                  className={`metric-tile-value ${
                    (selectedAggregate?.severeOrWorse ?? 0) > 0 ? "!text-[#a12531]" : ""
                  }`}
                >
                  {selectedAggregate?.severeOrWorse ?? 0}
                  <span className="ml-1 text-[10px] font-semibold text-muted">
                    of {heatmap.cell_count} cells
                  </span>
                </p>
              </div>
              <div className="metric-tile">
                <p className="metric-tile-label flex items-center gap-1">
                  <Wind size={11} /> Avg wind
                </p>
                <p className="metric-tile-value">{formatWind(weather.avgWind)}</p>
              </div>
              <div className="metric-tile">
                <p className="metric-tile-label flex items-center gap-1">
                  <Wind size={11} /> Peak wind
                </p>
                <p className="metric-tile-value">{formatWind(weather.maxWind)}</p>
              </div>
              <div className="metric-tile">
                <p className="metric-tile-label flex items-center gap-1">
                  <CloudRain size={11} /> Avg rain
                </p>
                <p className="metric-tile-value !text-[13px] sm:!text-sm">
                  {formatRain(weather.avgRain)}
                </p>
              </div>
              <div className="metric-tile">
                <p className="metric-tile-label flex items-center gap-1">
                  <CloudSnow size={11} /> Avg snow
                </p>
                <p className="metric-tile-value !text-[13px] sm:!text-sm">
                  {formatSnow(weather.avgSnow)}
                </p>
              </div>
            </div>

            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#f4f9f7] px-3 py-2.5 text-[11px] text-[#45625e]">
              <span className="flex items-center gap-1.5 font-semibold">
                <Droplets size={13} className="text-brand-600" />
                {layerLabel} layer active on map
              </span>
              <span className="font-bold">
                {weather.available} / {hourCells.length} cells with forecast
              </span>
            </div>

            {weather.available === 0 && hourCells.length > 0 ? (
              <p className="mt-2 rounded-xl border border-[#f0d6da] bg-[#fdf5f6] px-3 py-2 text-[11px] leading-relaxed text-[#7c3341]">
                No corridor cell has a forecast for this hour. All cells are classified fail-safe
                as No Travel until the forecast window covers them.
              </p>
            ) : weather.available < hourCells.length ? (
              <p className="mt-2 text-[11px] leading-relaxed text-muted">
                {hourCells.length - weather.available} cell
                {hourCells.length - weather.available === 1 ? " is" : "s are"} outside the forecast
                window or missing data at this hour and are treated as No Travel.
              </p>
            ) : null}
          </div>
        </div>
      )}
    </section>
  );
}

function offsetIso(baseIso: string, hourOffset: number): string {
  const base = parseDate(baseIso);
  if (!base) return baseIso;
  return new Date(base.getTime() + hourOffset * 60 * 60 * 1000).toISOString();
}
