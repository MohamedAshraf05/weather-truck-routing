"""Load-based wind risk rules (PDF: "Load rules").

These rules adjust only the wind classification.  Rain and snow are never
modified by the truck load.  The original (load-unaware) wind classification
is always preserved in :class:`LoadAdjustment.base_level`.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from apps.risk_engine.bands import to_decimal
from apps.risk_engine.levels import RiskLevel, risk_score
from apps.risk_engine.services.wind_risk_service import classify_wind_mph

LOAD_RULE_ANY_LOAD_WIND_NO_TRAVEL = "wind_55_plus_any_load"
LOAD_RULE_HEAVY_LOAD_WIND_NO_TRAVEL = "wind_45_to_54_load_over_30000"
LOAD_RULE_SUPER_HEAVY_LOAD_WIND_SEVERE = "wind_35_to_44_load_over_40000"

ANY_LOAD_WIND_NO_TRAVEL_MPH = Decimal("55")
HEAVY_LOAD_WIND_NO_TRAVEL_MIN_MPH = Decimal("45")
HEAVY_LOAD_WIND_NO_TRAVEL_LIMIT_MPH = Decimal("55")  # exclusive
HEAVY_LOAD_THRESHOLD_LBS = Decimal("30000")          # strictly greater than
HEAVY_LOAD_WIND_SEVERE_MIN_MPH = Decimal("35")
HEAVY_LOAD_WIND_SEVERE_LIMIT_MPH = Decimal("45")     # exclusive
SUPER_HEAVY_LOAD_THRESHOLD_LBS = Decimal("40000")    # strictly greater than


@dataclass(frozen=True)
class LoadAdjustment:
    base_level: RiskLevel
    adjusted_level: RiskLevel
    applied_rule: str | None
    reason: str | None


def apply_load_rules(
    wind_speed_mph,
    load_weight_lbs,
    *,
    base_level: RiskLevel | None = None,
) -> LoadAdjustment:
    """Apply the PDF load rules to a wind speed and load weight.

    Rules are evaluated on the raw wind speed with strict thresholds:
    * wind >= 55 mph                       -> No Travel (any load)
    * 45 <= wind < 55 and load > 30,000 lb -> No Travel
    * 35 <= wind < 45 and load > 40,000 lb -> Severe
    """
    wind = to_decimal(wind_speed_mph, "wind_speed_mph")
    load = to_decimal(load_weight_lbs, "load_weight_lbs")
    if wind < 0:
        raise ValueError("wind_speed_mph must be non-negative.")
    if load <= 0:
        raise ValueError("load_weight_lbs must be greater than zero.")

    original_level = base_level or classify_wind_mph(wind)

    applied_rule: str | None = None
    adjusted_level = original_level
    reason: str | None = None

    if wind >= ANY_LOAD_WIND_NO_TRAVEL_MPH:
        adjusted_level = RiskLevel.NO_TRAVEL
        applied_rule = LOAD_RULE_ANY_LOAD_WIND_NO_TRAVEL
        reason = "Wind of 55 mph or more means No Travel for any load."
    elif HEAVY_LOAD_WIND_NO_TRAVEL_MIN_MPH <= wind < HEAVY_LOAD_WIND_NO_TRAVEL_LIMIT_MPH:
        if load > HEAVY_LOAD_THRESHOLD_LBS:
            adjusted_level = RiskLevel.NO_TRAVEL
            applied_rule = LOAD_RULE_HEAVY_LOAD_WIND_NO_TRAVEL
            reason = "Wind of 45-54 mph with a load above 30,000 lb means No Travel."
    elif HEAVY_LOAD_WIND_SEVERE_MIN_MPH <= wind < HEAVY_LOAD_WIND_SEVERE_LIMIT_MPH:
        if load > SUPER_HEAVY_LOAD_THRESHOLD_LBS:
            adjusted_level = RiskLevel.SEVERE
            applied_rule = LOAD_RULE_SUPER_HEAVY_LOAD_WIND_SEVERE
            reason = "Wind of 35-44 mph with a load above 40,000 lb raises wind risk to Severe."

    # Defensive: a load rule must never reduce the base wind classification.
    if risk_score(adjusted_level) < risk_score(original_level):
        adjusted_level = original_level

    return LoadAdjustment(
        base_level=original_level,
        adjusted_level=adjusted_level,
        applied_rule=applied_rule,
        reason=reason,
    )


class LoadRiskService:
    """Wind-only load-adjustment service."""

    @staticmethod
    def apply(
        wind_speed_mph,
        load_weight_lbs,
        *,
        base_level: RiskLevel | None = None,
    ) -> LoadAdjustment:
        return apply_load_rules(wind_speed_mph, load_weight_lbs, base_level=base_level)
