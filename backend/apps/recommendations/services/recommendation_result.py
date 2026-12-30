"""Result data models returned by the route recommendation engine."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RankedRoute:
    route_id: str
    label: str
    alternative_index: int
    rank: int
    eligible: bool
    priority_group: str
    is_recommended: bool

    def to_dict(self) -> dict:
        return {
            "route_id": self.route_id,
            "label": self.label,
            "alternative_index": self.alternative_index,
            "rank": self.rank,
            "eligible": self.eligible,
            "priority_group": self.priority_group,
            "is_recommended": self.is_recommended,
        }


@dataclass(frozen=True)
class RouteComparison:
    route_id: str
    label: str
    rank: int
    eligible: bool
    has_no_travel_conditions: bool
    is_recommended: bool
    metrics: dict[str, float]
    delta_vs_recommended: dict[str, float] | None
    comparison_summary: str

    def to_dict(self) -> dict:
        return {
            "route_id": self.route_id,
            "label": self.label,
            "rank": self.rank,
            "eligible": self.eligible,
            "has_no_travel_conditions": self.has_no_travel_conditions,
            "is_recommended": self.is_recommended,
            "metrics": self.metrics,
            "delta_vs_recommended": self.delta_vs_recommended,
            "comparison_summary": self.comparison_summary,
        }


@dataclass(frozen=True)
class RecommendationResult:
    status: str
    recommended_route_id: str | None
    recommended_route_label: str | None
    decided_by: str | None
    reason: str
    criteria: tuple[str, ...]
    rankings: tuple[RankedRoute, ...]
    comparisons: tuple[RouteComparison, ...]
    no_travel_route_ids: tuple[str, ...]
    all_routes_have_no_travel: bool
    baseline_route_id: str
    baseline_label: str

    @property
    def recommended(self) -> bool:
        return self.recommended_route_id is not None

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "available": self.recommended,
            "recommended_route_id": self.recommended_route_id,
            "recommended_route_label": self.recommended_route_label,
            "decided_by": self.decided_by,
            "reason": self.reason,
            "criteria": list(self.criteria),
            "no_travel_route_ids": list(self.no_travel_route_ids),
            "all_routes_have_no_travel": self.all_routes_have_no_travel,
            "rankings": [item.to_dict() for item in self.rankings],
            "comparisons": [item.to_dict() for item in self.comparisons],
        }
