import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import {
  CloudRain,
  Crosshair,
  Focus,
  Layers3,
  Maximize2,
  Minus,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Snowflake,
  Wind,
  X,
} from "lucide-react";
import { RISK_META, WEATHER_LAYERS, WEATHER_LAYER_MAP, type WeatherLayer } from "@/constants/risk";
import { Spinner } from "@/components/ui/Spinner";
import { RiskBadge } from "@/components/ui/RiskBadge";
import type { ForecastCell, HeatmapResponse, Route, TripDetail } from "@/types/api";
import {
  cellRadiusForZoom,
  checkpointLatLng,
  routeBadgeLetter,
  routeBoundsExpression,
  routeLatLngs,
  routePalette,
  tripBoundsExpression,
} from "@/utils/map";
import { checkpointLayerRisk, heatmapLayerRisk, riskVisual } from "@/utils/risk";
import {
  formatHourOffset,
  formatMiles,
  formatRain,
  formatShortDateTime,
  formatSnow,
  formatTime,
  formatWind,
  parseDate,
} from "@/utils/format";

const TILE_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const TILE_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> contributors';

const LAYER_ICONS: Record<WeatherLayer, typeof Layers3> = {
  overall: Layers3,
  wind: Wind,
  rain: CloudRain,
  snow: Snowflake,
};

interface TripMapProps {
  trip: TripDetail;
  routes: Route[];
  selectedRoute: Route | null;
  selectedRouteId: string | null;
  onSelectRoute: (routeId: string) => void;
  selectedCheckpointSequence: number | null;
  onSelectCheckpoint: (sequence: number | null) => void;
  layer: WeatherLayer;
  onLayerChange: (layer: WeatherLayer) => void;
  forecastHour: number;
  onForecastHourChange: (hour: number) => void;
  heatmap: HeatmapResponse | null;
  heatmapLoading: boolean;
  heatmapError: string | null;
  onRetryHeatmap: () => void;
  hourCells: ForecastCell[];
  targetTime: string | null;
}

export function TripMap({
  trip,
  routes,
  selectedRoute,
  selectedRouteId,
  onSelectRoute,
  selectedCheckpointSequence,
  onSelectCheckpoint,
  layer,
  onLayerChange,
  forecastHour,
  onForecastHourChange,
  heatmap,
  heatmapLoading,
  heatmapError,
  onRetryHeatmap,
  hourCells,
  targetTime,
}: TripMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const routeLayerRef = useRef<L.LayerGroup | null>(null);
  const checkpointLayerRef = useRef<L.LayerGroup | null>(null);
  const heatLayerRef = useRef<L.LayerGroup | null>(null);
  const callbacksRef = useRef({ onSelectRoute, onSelectCheckpoint });
  callbacksRef.current = { onSelectRoute, onSelectCheckpoint };

  const [mapReady, setMapReady] = useState(false);
  const [zoom, setZoom] = useState(6);
  const [heatmapVisible, setHeatmapVisible] = useState(true);
  const [playing, setPlaying] = useState(false);
  const [selectedCell, setSelectedCell] = useState<ForecastCell | null>(null);

  const palette = useMemo(() => routePalette(routes), [routes]);
  const badgeLetters = useMemo(() => {
    const sorted = [...routes].sort((a, b) => a.alternative_index - b.alternative_index);
    const map = new Map(sorted.map((route, index) => [route.id, routeBadgeLetter(index)]));
    return map;
  }, [routes]);

  const maxHour = heatmap?.forecast_horizon_hours ?? 48;
  const layerConfig = WEATHER_LAYER_MAP[layer];
  const hasHeatmap = Boolean(heatmap && heatmap.cells.length > 0);

  // ------------------------------------------------------------------
  // Map instance lifecycle
  // ------------------------------------------------------------------
  useEffect(() => {
    const container = containerRef.current;
    if (!container || mapRef.current) return;

    const map = L.map(container, {
      center: [39.3, -100.5],
      zoom: 5,
      zoomControl: false,
      attributionControl: true,
      minZoom: 4,
      maxZoom: 13,
      worldCopyJump: false,
      zoomAnimation: true,
    });

    const heatPane = map.createPane("heatmapPane");
    heatPane.style.zIndex = "350";

    L.tileLayer(TILE_URL, {
      attribution: TILE_ATTRIBUTION,
      maxZoom: 19,
      crossOrigin: true,
    }).addTo(map);

    routeLayerRef.current = L.layerGroup().addTo(map);
    heatLayerRef.current = L.layerGroup().addTo(map);
    checkpointLayerRef.current = L.layerGroup().addTo(map);

    map.on("zoomend", () => setZoom(map.getZoom()));
    map.on("click", () => callbacksRef.current.onSelectCheckpoint(null));

    mapRef.current = map;
    setMapReady(true);
    setZoom(map.getZoom());

    const observer = new ResizeObserver(() => {
      map.invalidateSize({ animate: false });
    });
    observer.observe(container);

    return () => {
      observer.disconnect();
      map.remove();
      mapRef.current = null;
      routeLayerRef.current = null;
      checkpointLayerRef.current = null;
      heatLayerRef.current = null;
      setMapReady(false);
    };
  }, []);

  // ------------------------------------------------------------------
  // Fit bounds: all routes on trip load, selected route on user switch
  // ------------------------------------------------------------------
  const fittedTripRef = useRef<string | null>(null);
  const lastSelectedRef = useRef<string | null>(null);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    if (fittedTripRef.current !== trip.id) {
      fittedTripRef.current = trip.id;
      lastSelectedRef.current = selectedRouteId;
      const bounds = tripBoundsExpression(routes);
      if (bounds) {
        map.fitBounds(bounds, { padding: [46, 46], maxZoom: 8, animate: false });
        setTimeout(() => map.invalidateSize({ animate: false }), 60);
      }
      return;
    }

    if (selectedRouteId && selectedRouteId !== lastSelectedRef.current) {
      lastSelectedRef.current = selectedRouteId;
      const route = routes.find((item) => item.id === selectedRouteId);
      if (route) {
        map.fitBounds(routeBoundsExpression(route), {
          padding: [64, 64],
          maxZoom: 9,
        });
      }
    }
  }, [trip.id, routes, selectedRouteId, mapReady]);

  // ------------------------------------------------------------------
  // Route polylines and badge markers
  // ------------------------------------------------------------------
  useEffect(() => {
    const group = routeLayerRef.current;
    if (!group || !mapReady) return;
    group.clearLayers();

    const sorted = [...routes].sort((a, b) => a.alternative_index - b.alternative_index);
    // Draw unselected first, selected last so it sits above.
    const drawOrder = [...sorted].sort((a, b) => {
      const aSel = a.id === selectedRouteId ? 1 : 0;
      const bSel = b.id === selectedRouteId ? 1 : 0;
      return aSel - bSel;
    });

    for (const route of drawOrder) {
      const latlngs = routeLatLngs(route);
      if (latlngs.length === 0) continue;
      const color = palette[route.id] ?? "#3b6fe0";
      const selected = route.id === selectedRouteId;

      const tooltip = `<div style="min-width:150px">
        <div style="font-weight:800;font-size:12px;margin-bottom:2px">${escapeHtml(route.label)}${route.is_recommended ? " · Recommended" : ""}</div>
        <div style="color:#4d6663">${formatMiles(route.distance_miles)} · ${(route.duration_minutes / 60).toFixed(1)} h</div>
        <div style="color:#4d6663">ETA ${escapeHtml(formatShortDateTime(route.eta))}</div>
      </div>`;

      if (selected) {
        L.polyline(latlngs, {
          color: "#ffffff",
          weight: 11,
          opacity: 0.92,
          lineCap: "round",
          lineJoin: "round",
          interactive: false,
        }).addTo(group);
      }

      const line = L.polyline(latlngs, {
        color,
        weight: selected ? 6.5 : 4,
        opacity: selected ? 1 : 0.42,
        lineCap: "round",
        lineJoin: "round",
        smoothFactor: 1.2,
      }).addTo(group);

      line.bindTooltip(tooltip, {
        sticky: true,
        direction: "top",
        offset: [0, -6],
        opacity: 1,
      });
      line.on("click", () => {
        callbacksRef.current.onSelectRoute(route.id);
      });

      // Badge near 58% along the route.
      const badgeIndex = Math.min(
        latlngs.length - 1,
        Math.max(0, Math.floor(latlngs.length * 0.58)),
      );
      const badge = L.marker(latlngs[badgeIndex], {
        icon: L.divIcon({
          className: "route-badge-marker",
          html: `<div class="route-badge ${selected ? "route-badge--selected" : ""}" style="background:${color}">${badgeLetters.get(route.id) ?? "?"}</div>`,
          iconSize: [24, 24],
          iconAnchor: [12, 12],
        }),
        zIndexOffset: selected ? 700 : 400,
        keyboard: false,
      }).addTo(group);
      badge.bindTooltip(
        `<span style="font-weight:750">${escapeHtml(route.label)}</span>${route.is_recommended ? " · Recommended" : ""}`,
        { direction: "top", offset: [0, -12], opacity: 1 },
      );
      badge.on("click", (event) => {
        L.DomEvent.stopPropagation(event);
        callbacksRef.current.onSelectRoute(route.id);
      });
    }
  }, [routes, selectedRouteId, palette, badgeLetters, mapReady]);

  // ------------------------------------------------------------------
  // Checkpoint markers (selected route prominent, others faint)
  // ------------------------------------------------------------------
  useEffect(() => {
    const group = checkpointLayerRef.current;
    if (!group || !mapReady) return;
    group.clearLayers();

    for (const route of routes) {
      const isSelectedRoute = route.id === selectedRouteId;
      for (const checkpoint of route.checkpoints) {
        const { level } = checkpointLayerRisk(checkpoint.risk, layer);
        const color = riskVisual(level).color;
        const selected = isSelectedRoute && checkpoint.sequence === selectedCheckpointSequence;
        const classes = [
          "checkpoint-dot",
          selected ? "checkpoint-dot--selected" : "",
          checkpoint.is_destination ? "checkpoint-dot--destination" : "",
          !isSelectedRoute ? "checkpoint-dot--muted" : "",
        ]
          .filter(Boolean)
          .join(" ");

        const marker = L.marker(checkpointLatLng(checkpoint), {
          icon: L.divIcon({
            className: "checkpoint-marker",
            html: `<div class="${classes}" style="background:${color}">${
              selected ? '<span class="checkpoint-pulse"></span>' : ""
            }</div>`,
            iconSize: isSelectedRoute ? [16, 16] : [9, 9],
            iconAnchor: isSelectedRoute ? [8, 8] : [4.5, 4.5],
          }),
          zIndexOffset: selected ? 1000 : isSelectedRoute ? 600 : 200,
          keyboard: false,
        }).addTo(group);

        const weatherLine = checkpoint.weather.available
          ? `Wind ${formatWind(checkpoint.weather.wind_speed_mph)} · Rain ${formatRain(checkpoint.weather.rain_inches_per_hour)} · Snow ${formatSnow(checkpoint.weather.snow_inches_per_hour)}`
          : "Weather unavailable for this checkpoint";

        marker.bindTooltip(
          `<div style="min-width:170px">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:2px">
              <span style="font-weight:800">Checkpoint #${checkpoint.sequence}${checkpoint.is_destination ? " · Destination" : ""}</span>
              <span style="font-weight:700;color:${riskVisual(level).ink}">${riskVisual(level).name}</span>
            </div>
            <div style="color:#4d6663">${formatMiles(checkpoint.distance_from_origin_miles, 1)} from origin · ETA ${escapeHtml(formatShortDateTime(checkpoint.estimated_arrival_time))}</div>
            <div style="color:#4d6663;margin-top:2px">${escapeHtml(weatherLine)}</div>
          </div>`,
          { direction: "top", offset: [0, -8], opacity: 1 },
        );

        marker.on("click", (event) => {
          L.DomEvent.stopPropagation(event);
          if (!isSelectedRoute) {
            callbacksRef.current.onSelectRoute(route.id);
            return;
          }
          callbacksRef.current.onSelectCheckpoint(checkpoint.sequence);
        });
      }
    }
  }, [routes, selectedRouteId, selectedCheckpointSequence, layer, mapReady]);

  // ------------------------------------------------------------------
  // Heatmap cells at the selected forecast hour
  // ------------------------------------------------------------------
  useEffect(() => {
    const group = heatLayerRef.current;
    if (!group || !mapReady) return;
    group.clearLayers();
    if (!heatmapVisible || hourCells.length === 0) return;

    const radius = cellRadiusForZoom(zoom, hourCells.length);
    const maxCellsForInteractivity = 450;

    hourCells.forEach((cell, index) => {
      const available = cell.weather_status === "available" && cell.weather !== null;
      const level = heatmapLayerRisk(cell.risk, layer, available);
      const visual = riskVisual(level);
      const isSelected = selectedCell?.cell_id === cell.cell_id;
      const marker = L.circleMarker([cell.latitude, cell.longitude], {
        pane: "heatmapPane",
        radius: isSelected ? radius * 1.25 : radius,
        stroke: isSelected,
        color: isSelected ? "#052e34" : "transparent",
        weight: isSelected ? 2.5 : 0,
        fillColor: visual.color,
        fillOpacity: available ? (layer === "overall" ? 0.36 : 0.42) : 0.2,
        interactive: index < maxCellsForInteractivity,
      }).addTo(group);

      if (index < maxCellsForInteractivity) {
        const tip = `<div style="min-width:150px">
          <div style="display:flex;justify-content:space-between;gap:8px;margin-bottom:2px">
            <span style="font-weight:800">${formatHourOffset(cell.hour_offset)} corridor cell</span>
            <span style="font-weight:700;color:${visual.ink}">${visual.name}</span>
          </div>
          <div style="color:#4d6663">${escapeHtml(formatShortDateTime(cell.forecast_time ?? targetTime))}</div>
          ${
            available && cell.weather
              ? `<div style="color:#4d6663;margin-top:2px">Wind ${formatWind(cell.weather.wind_speed_mph)} · Rain ${formatRain(cell.weather.rain_inches_per_hour)} · Snow ${formatSnow(cell.weather.snow_inches_per_hour)}</div>`
              : `<div style="color:#4d6663;margin-top:2px">${escapeHtml(cell.weather_status.replace(/_/g, " "))}</div>`
          }
        </div>`;
        marker.bindTooltip(tip, { direction: "top", offset: [0, -4], opacity: 1 });
        marker.on("click", (event) => {
          L.DomEvent.stopPropagation(event);
          setSelectedCell(cell);
        });
      }
    });
  }, [hourCells, layer, heatmapVisible, zoom, mapReady, selectedCell, targetTime]);

  // Clear selected cell whenever time / layer / data changes.
  useEffect(() => {
    setSelectedCell(null);
  }, [forecastHour, layer, heatmapVisible]);

  // ------------------------------------------------------------------
  // Playback
  // ------------------------------------------------------------------
  useEffect(() => {
    if (!playing || !hasHeatmap) return;
    const intervalId = window.setInterval(() => {
      onForecastHourChange((forecastHour + 1) % (maxHour + 1));
    }, 650);
    return () => window.clearInterval(intervalId);
  }, [playing, hasHeatmap, forecastHour, maxHour, onForecastHourChange]);

  useEffect(() => {
    if (!hasHeatmap) setPlaying(false);
  }, [hasHeatmap]);

  const fitAll = useCallback(() => {
    const map = mapRef.current;
    const bounds = tripBoundsExpression(routes);
    if (map && bounds) map.fitBounds(bounds, { padding: [46, 46], maxZoom: 8 });
  }, [routes]);

  const focusSelected = useCallback(() => {
    const map = mapRef.current;
    if (map && selectedRoute) {
      map.fitBounds(routeBoundsExpression(selectedRoute), { padding: [64, 64], maxZoom: 9 });
    }
  }, [selectedRoute]);

  const layerLegend =
    layerConfig.legend.filter(
      (entry) => entry.key !== "unavailable" || hourCells.some((cell) => cell.weather_status !== "available"),
    );

  const selectedCellLevel = selectedCell
    ? heatmapLayerRisk(
        selectedCell.risk,
        layer,
        selectedCell.weather_status === "available" && selectedCell.weather !== null,
      )
    : null;

  const hourTrackStyle = useMemo(
    () => ({
      background: `linear-gradient(to right, #0e7c71 0%, #0e7c71 ${(forecastHour / Math.max(maxHour, 1)) * 100}%, #d7e5e1 ${(forecastHour / Math.max(maxHour, 1)) * 100}%, #d7e5e1 100%)`,
    }),
    [forecastHour, maxHour],
  );

  const parsedTarget = parseDate(targetTime);

  return (
    <div className="card overflow-hidden">
      <div className="map-panel !rounded-none !border-0 !shadow-none">
        <div
          ref={containerRef}
          className="h-[500px] w-full sm:h-[580px] xl:h-[650px]"
          role="application"
          aria-label="Interactive route and weather corridor map"
        />

        {!mapReady ? (
          <div className="absolute inset-0 z-[700] grid place-items-center bg-[#e3efeb]">
            <Spinner size={26} className="text-brand-700" />
          </div>
        ) : null}

        {/* Layer selector + heatmap toggle */}
        <div className="map-overlay top-3 left-3 max-w-[calc(100%-6.5rem)] p-2.5">
          <div className="flex items-center gap-1 overflow-x-auto scroll-thin" role="group" aria-label="Weather risk layer">
            {WEATHER_LAYERS.map((item) => {
              const Icon = LAYER_ICONS[item.id];
              const active = item.id === layer;
              return (
                <button
                  key={item.id}
                  type="button"
                  aria-pressed={active}
                  title={item.hint}
                  onClick={() => onLayerChange(item.id)}
                  className={`inline-flex shrink-0 items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-[11px] font-bold transition sm:text-xs ${
                    active
                      ? "bg-ink-900 text-white shadow-[0_6px_14px_-8px_rgba(5,46,52,0.8)]"
                      : "text-[#49625f] hover:bg-[#eef6f4]"
                  }`}
                >
                  <Icon size={14} />
                  {item.id === "overall" ? "Overall" : item.label}
                </button>
              );
            })}
          </div>
          <div className="mt-2 flex items-center justify-between gap-3 border-t border-[#e6efec] px-1 pt-2">
            <div className="flex items-center gap-2 text-[11px] font-bold text-ink-800">
              <button
                type="button"
                role="switch"
                aria-checked={heatmapVisible}
                aria-label="Toggle corridor heatmap"
                onClick={() => setHeatmapVisible((value) => !value)}
                disabled={!hasHeatmap}
                className={`relative h-[18px] w-[32px] shrink-0 rounded-full transition disabled:opacity-40 ${
                  heatmapVisible && hasHeatmap ? "bg-brand-600" : "bg-[#c8d8d4]"
                }`}
              >
                <span
                  className={`absolute top-[2px] size-[14px] rounded-full bg-white shadow transition-all ${
                    heatmapVisible && hasHeatmap ? "left-[16px]" : "left-[2px]"
                  }`}
                />
              </button>
              Corridor heatmap
            </div>
            <span className="flex items-center gap-1 text-[10px] font-semibold text-muted">
              {heatmapLoading ? (
                <>
                  <Spinner size={11} />
                  Building 48 h…
                </>
              ) : heatmapError ? (
                <span className="text-[#a12531]">Heatmap unavailable</span>
              ) : hasHeatmap ? (
                <>
                  {hourCells.length} cells
                  {hourCells.some((cell) => cell.weather_status !== "available") ? (
                    <span className="text-[#a12531]">
                      · {hourCells.filter((cell) => cell.weather_status !== "available").length} no forecast
                    </span>
                  ) : null}
                </>
              ) : (
                "No heatmap data"
              )}
            </span>
          </div>
        </div>

        {/* Map tools */}
        <div className="absolute top-3 right-3 z-[800] flex flex-col gap-1.5">
          <div className="map-overlay !static flex flex-col overflow-hidden p-0">
            <button
              type="button"
              className="grid size-9 place-items-center text-ink-800 transition hover:bg-[#eef6f4]"
              aria-label="Zoom in"
              onClick={() => mapRef.current?.zoomIn()}
            >
              <Plus size={16} />
            </button>
            <span className="mx-2 h-px bg-[#e3ece9]" />
            <button
              type="button"
              className="grid size-9 place-items-center text-ink-800 transition hover:bg-[#eef6f4]"
              aria-label="Zoom out"
              onClick={() => mapRef.current?.zoomOut()}
            >
              <Minus size={16} />
            </button>
          </div>
          <button
            type="button"
            className="map-overlay !static grid size-9 place-items-center p-0 text-ink-800 transition hover:bg-[#eef6f4]"
            aria-label="Fit all routes"
            title="Fit all routes"
            onClick={fitAll}
          >
            <Maximize2 size={15} />
          </button>
          <button
            type="button"
            className="map-overlay !static grid size-9 place-items-center p-0 text-ink-800 transition hover:bg-[#eef6f4]"
            aria-label="Focus selected route"
            title="Focus selected route"
            onClick={focusSelected}
            disabled={!selectedRoute}
          >
            <Focus size={15} />
          </button>
        </div>

        {/* Heatmap error retry banner */}
        {heatmapError ? (
          <div className="map-overlay top-3 left-1/2 z-[810] flex max-w-[92%] -translate-x-1/2 items-start gap-2 !rounded-xl border-[#f3cdd0] !bg-[#fff7f7] px-3 py-2 text-[11px] text-[#8a2530] sm:max-w-md">
            <span className="leading-snug">
              <strong className="font-bold">Corridor heatmap couldn’t load.</strong> {heatmapError}
            </span>
            <button
              type="button"
              onClick={onRetryHeatmap}
              className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-white px-2 py-1 font-bold text-[#8a2530] shadow-sm"
            >
              <RefreshCw size={11} /> Retry
            </button>
          </div>
        ) : null}

        {/* Selected heatmap cell details */}
        {selectedCell && selectedCellLevel ? (
          <div className="map-overlay bottom-[6.7rem] left-3 z-[820] w-[min(21rem,calc(100%-1.5rem))] p-3.5 sm:bottom-[5.6rem]">
            <div className="flex items-start justify-between gap-2">
              <div>
                <p className="text-[10px] font-bold tracking-[0.1em] text-muted uppercase">
                  Corridor cell · {formatHourOffset(selectedCell.hour_offset)}
                </p>
                <p className="mt-0.5 text-sm font-bold text-ink-950">
                  {formatShortDateTime(selectedCell.forecast_time ?? targetTime)}
                </p>
              </div>
              <button
                type="button"
                className="grid size-6 place-items-center rounded-lg text-muted transition hover:bg-[#eef5f3] hover:text-ink-900"
                aria-label="Close cell details"
                onClick={() => setSelectedCell(null)}
              >
                <X size={14} />
              </button>
            </div>
            <div className="mt-2 flex items-center justify-between gap-2">
              <RiskBadge level={selectedCellLevel} size="md" />
              <span className="text-[11px] font-semibold text-muted">
                {layerConfig.label} · {selectedCell.risk.risk_score}
              </span>
            </div>
            {selectedCell.weather ? (
              <dl className="mt-3 grid grid-cols-3 gap-2">
                <div className="metric-tile !bg-white !p-2">
                  <dt className="metric-tile-label !text-[9px]">Wind</dt>
                  <dd className="mt-0.5 text-xs font-bold text-ink-900">
                    {formatWind(selectedCell.weather.wind_speed_mph)}
                  </dd>
                </div>
                <div className="metric-tile !bg-white !p-2">
                  <dt className="metric-tile-label !text-[9px]">Rain</dt>
                  <dd className="mt-0.5 text-xs font-bold text-ink-900">
                    {formatRain(selectedCell.weather.rain_inches_per_hour)}
                  </dd>
                </div>
                <div className="metric-tile !bg-white !p-2">
                  <dt className="metric-tile-label !text-[9px]">Snow</dt>
                  <dd className="mt-0.5 text-xs font-bold text-ink-900">
                    {formatSnow(selectedCell.weather.snow_inches_per_hour)}
                  </dd>
                </div>
              </dl>
            ) : (
              <p className="mt-2 rounded-lg bg-[#f4f7f6] px-2.5 py-2 text-[11px] leading-relaxed text-muted">
                Forecast data is unavailable for this cell at this hour, so it is classified
                fail-safe as No Travel.
              </p>
            )}
            {selectedCell.risk.risk_basis.length > 0 ? (
              <p className="mt-2.5 text-[11px] leading-relaxed text-muted">
                {selectedCell.risk.risk_basis.slice(0, 2).join(" ")}
              </p>
            ) : null}
          </div>
        ) : null}

        {/* Forecast hour slider */}
        <div className="map-overlay right-3 bottom-8 left-3 z-[810] px-3.5 py-2.5">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2 sm:flex-nowrap">
            <button
              type="button"
              onClick={() => setPlaying((value) => !value)}
              disabled={!hasHeatmap}
              aria-label={playing ? "Pause forecast playback" : "Play 48-hour forecast"}
              className="grid size-9 shrink-0 place-items-center rounded-full bg-ink-900 text-white shadow-sm transition hover:bg-ink-800 disabled:opacity-35"
            >
              {playing ? <Pause size={14} fill="currentColor" /> : <Play size={14} fill="currentColor" />}
            </button>
            <div className="min-w-[102px] shrink-0 leading-tight">
              <p className="text-[10px] font-bold tracking-[0.1em] text-muted uppercase">
                Forecast · {formatHourOffset(forecastHour)}
              </p>
              <p className="text-xs font-bold text-ink-950">
                {parsedTarget ? formatShortDateTime(parsedTarget.toISOString()) : formatTime(targetTime)}
              </p>
            </div>
            <div className="min-w-[160px] flex-1">
              <input
                type="range"
                min={0}
                max={maxHour}
                step={1}
                value={forecastHour}
                disabled={!hasHeatmap}
                aria-label="Forecast hour offset"
                aria-valuetext={`Plus ${forecastHour} hours`}
                onChange={(event) => onForecastHourChange(Number(event.target.value))}
                className="range-brand block w-full disabled:opacity-40"
                style={hourTrackStyle}
              />
              <div className="mt-1 flex justify-between px-0.5 text-[9px] font-bold text-muted">
                {[0, 12, 24, 36, 48].map((tick) => (
                  <span key={tick}>{tick === 0 ? "Now" : `+${tick}h`}</span>
                ))}
              </div>
            </div>
            {hasHeatmap ? (
              <div className="hidden shrink-0 items-center gap-1.5 rounded-lg bg-[#f2f8f6] px-2.5 py-1.5 text-[10px] font-semibold text-ink-800 md:flex">
                <Crosshair size={12} className="text-brand-600" />
                {layerConfig.label} layer
              </div>
            ) : null}
          </div>
        </div>
      </div>

      {/* Legend footer */}
      <div className="flex flex-wrap items-center justify-between gap-x-5 gap-y-2 border-t border-[#e3ece9] bg-white px-4 py-3">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
          <span className="text-[10px] font-bold tracking-[0.1em] text-muted uppercase">
            {layerConfig.label} legend
          </span>
          {layerLegend.map((entry) => (
            <span key={entry.key} className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-[#3d5754]">
              <span
                className="size-2.5 rounded-full ring-1 ring-white"
                style={{
                  backgroundColor:
                    entry.key === "unavailable" ? "#94a3b8" : RISK_META[entry.key].color,
                }}
              />
              {entry.label}
            </span>
          ))}
        </div>
        <div className="flex items-center gap-3 text-[10px] font-semibold text-muted">
          {heatmap ? (
            <span>
              {heatmap.cell_count.toLocaleString()} corridor cells · 0–{heatmap.forecast_horizon_hours} h
            </span>
          ) : null}
          <span className="inline-flex items-center gap-1">
            <span className="size-0 border-y-[4px] border-l-[6px] border-y-transparent border-l-[#0e857b]" />
            Recommended
          </span>
        </div>
      </div>
    </div>
  );
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

