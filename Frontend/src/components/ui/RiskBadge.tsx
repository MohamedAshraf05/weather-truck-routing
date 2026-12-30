import type { CSSProperties } from "react";
import type { DisplayRiskKey } from "@/constants/risk";
import { riskVisual } from "@/utils/risk";

interface RiskBadgeProps {
  level: DisplayRiskKey;
  size?: "xs" | "sm" | "md";
  showDot?: boolean;
  className?: string;
}

const sizeClasses: Record<NonNullable<RiskBadgeProps["size"]>, string> = {
  xs: "px-1.5 py-0.5 text-[10px] gap-1",
  sm: "px-2 py-0.5 text-[11px] gap-1.5",
  md: "px-2.5 py-1 text-xs gap-1.5",
};

export function RiskBadge({ level, size = "sm", showDot = true, className = "" }: RiskBadgeProps) {
  const visual = riskVisual(level);
  const style: CSSProperties = { backgroundColor: visual.tint, color: visual.ink };
  return (
    <span
      className={`inline-flex shrink-0 items-center rounded-full font-bold leading-none whitespace-nowrap ${sizeClasses[size]} ${className}`}
      style={style}
    >
      {showDot ? (
        <span
          className="inline-block size-1.5 rounded-full"
          style={{ backgroundColor: visual.color }}
          aria-hidden="true"
        />
      ) : null}
      {visual.name}
    </span>
  );
}
