import { RISK_META, RISK_ORDER } from "@/constants/risk";
import type { RiskSummary } from "@/types/api";
import { riskMilesBreakdown } from "@/utils/risk";

interface RiskMilesBarProps {
  summary: Pick<RiskSummary, "risk_miles" | "total_represented_miles">;
  height?: "sm" | "md";
  showLegend?: boolean;
}

/** Stacked bar showing the share of corridor miles in each risk class. */
export function RiskMilesBar({ summary, height = "sm", showLegend = false }: RiskMilesBarProps) {
  const parts = riskMilesBreakdown(summary.risk_miles);
  const totalMiles = parts.reduce((sum, part) => sum + part.miles, 0);
  return (
    <div>
      <div
        className={`flex w-full overflow-hidden rounded-full bg-[#e8efed] ${
          height === "sm" ? "h-2" : "h-2.5"
        }`}
        role="img"
        aria-label={parts
          .map((part) => `${RISK_META[part.level].name}: ${Math.round(part.miles)} miles`)
          .join(", ")}
      >
        {parts.map((part) => (
          <span
            key={part.level}
            style={{
              width: `${(part.miles / Math.max(totalMiles, 1)) * 100}%`,
              backgroundColor: RISK_META[part.level].color,
            }}
            title={`${RISK_META[part.level].name} · ${Math.round(part.miles)} mi`}
          />
        ))}
      </div>
      {showLegend ? (
        <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
          {RISK_ORDER.filter((level) => (summary.risk_miles[level] ?? 0) > 0).map((level) => (
            <span key={level} className="inline-flex items-center gap-1.5 text-[11px] text-muted">
              <span
                className="size-2 rounded-full"
                style={{ backgroundColor: RISK_META[level].color }}
              />
              {RISK_META[level].name}
              <span className="font-semibold text-ink-800">
                {Math.round(summary.risk_miles[level] ?? 0).toLocaleString()} mi
              </span>
            </span>
          ))}
        </div>
      ) : null}
    </div>
  );
}
