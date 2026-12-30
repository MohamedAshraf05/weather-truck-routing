import type { RiskLevel } from "@/types/api";

export interface RiskVisual {
  level: RiskLevel;
  name: string;
  color: string;
  tint: string;
  ink: string;
  summary: string;
}

export const RISK_ORDER: RiskLevel[] = [
  "low",
  "moderate",
  "high",
  "severe",
  "no_travel",
];

export const RISK_META: Record<RiskLevel, RiskVisual> = {
  low: {
    level: "low",
    name: "Low",
    color: "#15966b",
    tint: "#e6f5ee",
    ink: "#126044",
    summary: "Conditions within safe operating thresholds.",
  },
  moderate: {
    level: "moderate",
    name: "Moderate",
    color: "#e6ac25",
    tint: "#fff5d8",
    ink: "#795100",
    summary: "Use caution and monitor conditions.",
  },
  high: {
    level: "high",
    name: "High",
    color: "#ed7933",
    tint: "#fff0e5",
    ink: "#923d15",
    summary: "Significant weather exposure; consider delaying.",
  },
  severe: {
    level: "severe",
    name: "Severe",
    color: "#d94950",
    tint: "#fdebed",
    ink: "#a12531",
    summary: "Severe conditions; avoid exposure where possible.",
  },
  no_travel: {
    level: "no_travel",
    name: "No Travel",
    color: "#802c47",
    tint: "#f7e7ed",
    ink: "#80213e",
    summary: "Do not travel under these conditions.",
  },
};

export const UNAVAILABLE_META: RiskVisual = {
  level: "no_travel",
  name: "No forecast",
  color: "#94a3b8",
  tint: "#eef2f6",
  ink: "#475569",
  summary: "No usable forecast data; classified fail-safe as No Travel.",
};

export type DisplayRiskKey = RiskLevel | "unavailable";

export type WeatherLayer = "overall" | "wind" | "rain" | "snow";

export interface LayerLegendEntry {
  key: DisplayRiskKey;
  label: string;
}

export interface WeatherLayerConfig {
  id: WeatherLayer;
  label: string;
  hint: string;
  legend: LayerLegendEntry[];
}

export const WEATHER_LAYERS: WeatherLayerConfig[] = [
  {
    id: "overall",
    label: "Overall risk",
    hint: "Most severe of load-adjusted wind, rain and snow.",
    legend: [
      { key: "low", label: "Low" },
      { key: "moderate", label: "Moderate" },
      { key: "high", label: "High" },
      { key: "severe", label: "Severe" },
      { key: "no_travel", label: "No Travel" },
      { key: "unavailable", label: "No forecast" },
    ],
  },
  {
    id: "wind",
    label: "Wind",
    hint: "Wind risk after load rules (mph).",
    legend: [
      { key: "low", label: "Low · < 25 mph" },
      { key: "moderate", label: "Moderate · 25–34 mph" },
      { key: "high", label: "High · 35–44 mph" },
      { key: "severe", label: "Severe · 45–54 mph" },
      { key: "no_travel", label: "No Travel · ≥ 55 mph" },
      { key: "unavailable", label: "No forecast" },
    ],
  },
  {
    id: "rain",
    label: "Rain",
    hint: "Rain intensity risk (inches/hour).",
    legend: [
      { key: "low", label: "Low · < 0.10 in/h" },
      { key: "moderate", label: "Moderate · 0.10–0.24 in/h" },
      { key: "high", label: "High · 0.25–0.49 in/h" },
      { key: "severe", label: "Severe · 0.50–1.00 in/h" },
      { key: "no_travel", label: "No Travel · > 1.00 in/h" },
      { key: "unavailable", label: "No forecast" },
    ],
  },
  {
    id: "snow",
    label: "Snow",
    hint: "Snow intensity risk (inches/hour).",
    legend: [
      { key: "low", label: "Low · < 0.5 in/h" },
      { key: "moderate", label: "Moderate · 0.5–0.9 in/h" },
      { key: "high", label: "High · 1.0–1.9 in/h" },
      { key: "severe", label: "Severe · 2.0–3.0 in/h" },
      { key: "no_travel", label: "No Travel · > 3.0 in/h" },
      { key: "unavailable", label: "No forecast" },
    ],
  },
];

export const WEATHER_LAYER_MAP: Record<WeatherLayer, WeatherLayerConfig> =
  WEATHER_LAYERS.reduce(
    (acc, layer) => ({ ...acc, [layer.id]: layer }),
    {} as Record<WeatherLayer, WeatherLayerConfig>,
  );
