"""Route candidate model and comparison keys for the recommendation engine.

The PDF fixes the priority order:

1. Fewest Severe-risk miles
2. Fewest High-risk miles
3. Lowest average risk score
4. Shortest travel time

Comparison is lexicographic over exactly these four keys, in this order.
Values are compared at the precision at which they are reported
(miles: 2 dp, average score: 4 dp, duration: 2 dp) so floating point noise
cannot silently decide between routes.  A deterministic tie-break on the
provider's alternative index is applied only when all four keys are equal.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

MILES_DECIMALS = 2
SCORE_DECIMALS = 4
DURATION_DECIMALS = 2

RECOMMENDATION_CRITERIA: tuple[str, ...] = (
    "severe_miles",
    "high_miles",
    "average_risk_score",
    "duration_minutes",
)

# Risk miles strictly above this tolerance mean the route contains No-Travel conditions.
NO_TRAVEL_TOLERANCE_MILES = 1e-9


@dataclass(frozen=True)
class RouteCandidate:
    route_id: str
    alternative_index: int
    severe_miles: float
    high_miles: float
    average_risk_score: float
    duration_minutes: float
    no_travel_miles: float
    label: str = ""

    def __post_init__(self) -> None:
        numeric_fields = {
            "severe_miles": self.severe_miles,
            "high_miles": self.high_miles,
            "average_risk_score": self.average_risk_score,
            "duration_minutes": self.duration_minutes,
            "no_travel_miles": self.no_travel_miles,
        }
        for name, value in numeric_fields.items():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number.")
            if value < 0:
                raise ValueError(f"{name} must be non-negative.")
        if not self.label:
            object.__setattr__(self, "label", f"Route {self.alternative_index + 1}")

    @property
    def has_no_travel_conditions(self) -> bool:
        return self.no_travel_miles > NO_TRAVEL_TOLERANCE_MILES

    @property
    def is_eligible(self) -> bool:
        """Only routes without No-Travel conditions may be recommended (policy P1)."""
        return not self.has_no_travel_conditions

    def criterion_values(self) -> dict[str, float | int]:
        """Criterion values rounded to their reported precision."""
        return {
            "severe_miles": round(float(self.severe_miles), MILES_DECIMALS),
            "high_miles": round(float(self.high_miles), MILES_DECIMALS),
            "average_risk_score": round(float(self.average_risk_score), SCORE_DECIMALS),
            "duration_minutes": round(float(self.duration_minutes), DURATION_DECIMALS),
        }

    def priority_key(self) -> tuple:
        """Full deterministic sort key (four PDF criteria, then alternative_index)."""
        values = self.criterion_values()
        return (
            values["severe_miles"],
            values["high_miles"],
            values["average_risk_score"],
            values["duration_minutes"],
            self.alternative_index,
        )

    def metric_values(self) -> dict[str, float]:
        values = self.criterion_values()
        values["no_travel_miles"] = round(float(self.no_travel_miles), MILES_DECIMALS)
        return values


def first_deciding_criterion(
    winner: RouteCandidate, runner_up: RouteCandidate
) -> str:
    """Return the first PDF criterion on which ``winner`` beats ``runner_up``."""
    winner_values = winner.criterion_values()
    runner_values = runner_up.criterion_values()
    for criterion in RECOMMENDATION_CRITERIA:
        if winner_values[criterion] != runner_values[criterion]:
            return criterion
    return "tie_break"
