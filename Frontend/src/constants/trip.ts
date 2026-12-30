export const CHECKPOINT_INTERVALS = [10, 25, 50] as const;
export const DEFAULT_CHECKPOINT_INTERVAL = 25;
export const DEFAULT_LOAD_WEIGHT_LBS = 35_000;
export const MAX_LOAD_WEIGHT_LBS = 1_000_000;
export const DEFAULT_FORECAST_DAYS = 16;

export const CRITERIA_LABELS: Record<string, string> = {
  severe_miles: "Fewest Severe-risk miles",
  high_miles: "Fewest High-risk miles",
  average_risk_score: "Lowest average risk score",
  duration_minutes: "Shortest travel time",
};

export const DECIDED_BY_LABELS: Record<string, string> = {
  severe_miles: "Fewest Severe-risk miles",
  high_miles: "Fewest High-risk miles",
  average_risk_score: "Lowest average risk score",
  duration_minutes: "Shortest travel time",
  tie_break: "Deterministic tie-break (earlier alternative)",
  only_eligible_route: "Only eligible route",
};

export const PRIORITY_CRITERIA = [
  "severe_miles",
  "high_miles",
  "average_risk_score",
  "duration_minutes",
] as const;

export const LOAD_RULE_TEXT: Record<string, string> = {
  wind_55_plus_any_load: "Wind ≥ 55 mph — No Travel for any load",
  wind_45_to_54_load_over_30000:
    "Wind 45–54 mph with load over 30,000 lb — No Travel",
  wind_35_to_44_load_over_40000:
    "Wind 35–44 mph with load over 40,000 lb — Severe",
};

export const SAMPLE_TRIPS = [
  { origin: "Denver, CO", destination: "Kansas City, MO" },
  { origin: "Dallas, TX", destination: "Austin, TX" },
  { origin: "Chicago, IL", destination: "Indianapolis, IN" },
] as const;

export const DEFAULT_TRIPS_PAGE_SIZE = 8;
