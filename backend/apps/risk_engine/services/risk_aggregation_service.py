"""Route-level weather risk aggregation.

Methodology
-----------
Each checkpoint carries ``represents_miles``: the length of the route segment
nearest to that checkpoint (midpoint / Voronoi weighting, computed by the
checkpoint service).  The segment lengths of all checkpoints sum exactly to
the route distance, independently of the sampling interval.

Risk miles are therefore ``sum(represents_miles)`` grouped by the final risk
classification of the checkpoint.  They are *not* ``checkpoint_count *
interval`` and do not over- or under-count the partial first/last segments.

The average risk score (assumption A2, see README) is the distance-weighted
mean of the per-level scores::

    average_risk_score = sum(score(level_i) * represents_miles_i) / sum(represents_miles_i)

with low=0, moderate=1, high=2, severe=3, no_travel=4.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from apps.risk_engine.levels import RISK_LEVELS, RiskLevel, max_risk, risk_score


@dataclass(frozen=True)
class CheckpointRiskInput:
    risk_level: RiskLevel | str
    represents_miles: float
    weather_available: bool = True
    load_rule_applied: str | None = None


@dataclass(frozen=True)
class RouteRiskAggregate:
    risk_miles: dict[str, float]
    checkpoint_counts: dict[str, int]
    total_checkpoints: int
    average_risk_score: float
    max_risk_level: RiskLevel
    weather_data_complete: bool
    missing_weather_checkpoints: int
    load_rule_adjusted_checkpoints: int
    total_represented_miles: float


class RiskAggregator:
    """Distance-weighted route risk aggregation service."""

    @staticmethod
    def aggregate(checkpoints: Iterable[CheckpointRiskInput]) -> RouteRiskAggregate:
        items = list(checkpoints)
        if not items:
            raise ValueError("At least one checkpoint is required to aggregate route risk.")

        risk_miles: dict[str, float] = {level.value: 0.0 for level in RISK_LEVELS}
        counts: dict[str, int] = {level.value: 0 for level in RISK_LEVELS}

        total_miles = 0.0
        weighted_score = 0.0
        missing_weather = 0
        load_adjusted = 0
        levels: list[RiskLevel] = []

        for item in items:
            level = RiskLevel(item.risk_level)
            miles = max(0.0, float(item.represents_miles))
            levels.append(level)
            risk_miles[level.value] += miles
            counts[level.value] += 1
            total_miles += miles
            weighted_score += risk_score(level) * miles
            if not item.weather_available:
                missing_weather += 1
            if item.load_rule_applied:
                load_adjusted += 1

        average_score = (weighted_score / total_miles) if total_miles > 0 else 0.0

        return RouteRiskAggregate(
            risk_miles=risk_miles,
            checkpoint_counts=counts,
            total_checkpoints=len(items),
            average_risk_score=average_score,
            max_risk_level=max_risk(levels),
            weather_data_complete=missing_weather == 0,
            missing_weather_checkpoints=missing_weather,
            load_rule_adjusted_checkpoints=load_adjusted,
            total_represented_miles=total_miles,
        )
