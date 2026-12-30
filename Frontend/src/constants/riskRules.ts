import type { RiskLevel } from "@/types/api";

export interface RiskBandReference {
  key: RiskLevel;
  label: string;
}

export interface RiskRuleReference {
  condition: string;
  unit: string;
  bands: RiskBandReference[];
}

/** Presentation reference mirroring the backend risk engine thresholds. */
export const RISK_RULE_REFERENCES: RiskRuleReference[] = [
  {
    condition: "Wind",
    unit: "mph",
    bands: [
      { key: "low", label: "< 25" },
      { key: "moderate", label: "25 – 34" },
      { key: "high", label: "35 – 44" },
      { key: "severe", label: "45 – 54" },
      { key: "no_travel", label: "≥ 55" },
    ],
  },
  {
    condition: "Rain",
    unit: "in/h",
    bands: [
      { key: "low", label: "< 0.10" },
      { key: "moderate", label: "0.10 – 0.24" },
      { key: "high", label: "0.25 – 0.49" },
      { key: "severe", label: "0.50 – 1.00" },
      { key: "no_travel", label: "> 1.00" },
    ],
  },
  {
    condition: "Snow",
    unit: "in/h",
    bands: [
      { key: "low", label: "< 0.5" },
      { key: "moderate", label: "0.5 – 0.9" },
      { key: "high", label: "1.0 – 1.9" },
      { key: "severe", label: "2.0 – 3.0" },
      { key: "no_travel", label: "> 3.0" },
    ],
  },
];

export const LOAD_RULE_REFERENCES = [
  "Wind ≥ 55 mph → No Travel for any load",
  "Wind 45–54 mph + load > 30,000 lb → No Travel",
  "Wind 35–44 mph + load > 40,000 lb → Severe",
];

export const RECOMMENDATION_PRIORITY_REFERENCES = [
  "Fewest Severe-risk miles",
  "Fewest High-risk miles",
  "Lowest distance-weighted average risk score",
  "Shortest estimated travel time",
];
