"""Risk-level enum, ordering and the proposed numerical score scale (A2)."""

from __future__ import annotations

from enum import Enum


class RiskLevel(str, Enum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    SEVERE = "severe"
    NO_TRAVEL = "no_travel"


RISK_LEVELS: tuple[RiskLevel, ...] = tuple(RiskLevel)

# Proposed numerical score per classification (assumption A2, see README).
# Used only to compute the distance-weighted average risk score and to order
# classifications; it does not replace the lexicographic recommendation order.
RISK_SCORES: dict[RiskLevel, int] = {
    RiskLevel.LOW: 0,
    RiskLevel.MODERATE: 1,
    RiskLevel.HIGH: 2,
    RiskLevel.SEVERE: 3,
    RiskLevel.NO_TRAVEL: 4,
}

RISK_LEVEL_DESCRIPTIONS: dict[RiskLevel, str] = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}


def risk_score(level: RiskLevel | str) -> int:
    """Return the A2 numerical score for a risk level."""
    return RISK_SCORES[RiskLevel(level)]


def max_risk(levels) -> RiskLevel:
    """Return the most severe classification in ``levels``."""
    resolved = [RiskLevel(level) for level in levels]
    if not resolved:
        raise ValueError("At least one risk level is required.")
    return max(resolved, key=risk_score)
