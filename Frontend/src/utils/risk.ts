import { RISK_META, RISK_ORDER, UNAVAILABLE_META, type DisplayRiskKey, type RiskVisual, type WeatherLayer } from "@/constants/risk";
import type { CheckpointRisk, HeatmapRisk, RiskLevel } from "@/types/api";

export function riskVisual(key: DisplayRiskKey | null | undefined): RiskVisual {
  if (!key || key === "unavailable") return UNAVAILABLE_META;
  return RISK_META[key];
}

export function riskColor(level: RiskLevel | null | undefined): string {
  return level ? RISK_META[level].color : "#94a3b8";
}

export function isRiskLevel(value: string): value is RiskLevel {
  return (RISK_ORDER as string[]).includes(value);
}

/** Extract the risk level to visualise for a checkpoint under a given map layer. */
export function checkpointLayerRisk(
  risk: CheckpointRisk,
  layer: WeatherLayer,
): { level: DisplayRiskKey; basis: string } {
  switch (layer) {
    case "wind":
      return { level: risk.wind_risk_with_load ?? "unavailable", basis: "Wind risk incl. load rule" };
    case "rain":
      return { level: risk.rain_risk ?? "unavailable", basis: "Rain risk" };
    case "snow":
      return { level: risk.snow_risk ?? "unavailable", basis: "Snow risk" };
    default:
      return { level: risk.risk_level, basis: "Overall risk" };
  }
}

/** Extract the risk level to visualise for a heatmap cell under a given map layer. */
export function heatmapLayerRisk(
  risk: HeatmapRisk,
  layer: WeatherLayer,
  weatherAvailable: boolean,
): DisplayRiskKey {
  if (!weatherAvailable) return "unavailable";
  switch (layer) {
    case "wind":
      return risk.wind_risk_with_load ?? "unavailable";
    case "rain":
      return risk.rain_risk ?? "unavailable";
    case "snow":
      return risk.snow_risk ?? "unavailable";
    default:
      return risk.risk_level;
  }
}

export function levelLabel(level: DisplayRiskKey): string {
  return riskVisual(level).name;
}

/** Share of represented miles per risk level for stacked risk bars. */
export function riskMilesBreakdown(riskMiles: Record<RiskLevel, number>): Array<{
  level: RiskLevel;
  miles: number;
  share: number;
}> {
  const total = RISK_ORDER.reduce((sum, level) => sum + (riskMiles[level] ?? 0), 0);
  return RISK_ORDER.map((level) => ({
    level,
    miles: riskMiles[level] ?? 0,
    share: total > 0 ? (riskMiles[level] ?? 0) / total : 0,
  })).filter((item) => item.miles > 0);
}
