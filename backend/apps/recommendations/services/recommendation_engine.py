"""Deterministic route recommendation.

Eligibility policy (assumption P1, see README):
- Routes with any No-Travel miles are flagged and are never recommended while
  at least one route without No-Travel conditions exists.
- Eligible routes are ranked by the PDF lexicographic order:
  (severe_miles, high_miles, average_risk_score, duration_minutes).
- If every alternative contains No-Travel conditions, no route is recommended
  (status ``no_safe_route``); all routes are still returned and ranked.
"""

from __future__ import annotations

from typing import Iterable

from .recommendation_result import RankedRoute, RecommendationResult, RouteComparison
from .route_scoring import (
    RECOMMENDATION_CRITERIA,
    RouteCandidate,
    first_deciding_criterion,
)


class RecommendationEngine:
    """Rank route candidates and select the recommended route."""

    @classmethod
    def recommend(cls, candidates: Iterable[RouteCandidate]) -> "RecommendationResult":
        items = list(candidates)
        if not items:
            raise ValueError("At least one route candidate is required.")

        route_ids = [candidate.route_id for candidate in items]
        if len(set(route_ids)) != len(route_ids):
            raise ValueError("Route candidates must have unique route_id values.")

        eligible = sorted((c for c in items if c.is_eligible), key=RouteCandidate.priority_key)
        containing_no_travel = sorted(
            (c for c in items if not c.is_eligible), key=RouteCandidate.priority_key
        )
        ordered = eligible + containing_no_travel

        rank_by_id = {candidate.route_id: index + 1 for index, candidate in enumerate(ordered)}
        recommended = eligible[0] if eligible else None
        recommended_id = recommended.route_id if recommended else None

        decided_by: str | None
        if recommended is None:
            decided_by = None
        elif len(eligible) == 1:
            decided_by = "only_eligible_route"
        else:
            decided_by = first_deciding_criterion(recommended, eligible[1])

        reason = cls._build_reason(
            ordered=ordered,
            eligible=eligible,
            unsafe=containing_no_travel,
            recommended=recommended,
            decided_by=decided_by,
        )

        rankings = tuple(
            RankedRoute(
                route_id=candidate.route_id,
                label=candidate.label,
                alternative_index=candidate.alternative_index,
                rank=rank_by_id[candidate.route_id],
                eligible=candidate.is_eligible,
                priority_group="eligible" if candidate.is_eligible else "contains_no_travel",
                is_recommended=candidate.route_id == recommended_id,
            )
            for candidate in ordered
        )

        baseline = recommended if recommended is not None else ordered[0]
        comparisons = tuple(
            cls._build_comparison(
                candidate=candidate,
                baseline=baseline,
                has_recommended=recommended is not None,
                rank=rank_by_id[candidate.route_id],
                is_recommended=candidate.route_id == recommended_id,
                is_top_ranked=candidate.route_id == ordered[0].route_id,
            )
            for candidate in ordered
        )

        no_travel_route_ids = tuple(c.route_id for c in containing_no_travel)
        return RecommendationResult(
            status="recommended" if recommended is not None else "no_safe_route",
            recommended_route_id=recommended_id,
            recommended_route_label=recommended.label if recommended else None,
            decided_by=decided_by,
            reason=reason,
            criteria=RECOMMENDATION_CRITERIA,
            rankings=rankings,
            comparisons=comparisons,
            no_travel_route_ids=no_travel_route_ids,
            all_routes_have_no_travel=recommended is None,
            baseline_route_id=baseline.route_id,
            baseline_label=baseline.label,
        )

    # ------------------------------------------------------------------
    # Explanation helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_reason(
        *,
        ordered: list[RouteCandidate],
        eligible: list[RouteCandidate],
        unsafe: list[RouteCandidate],
        recommended: RouteCandidate | None,
        decided_by: str | None,
    ) -> str:
        total = len(ordered)
        if recommended is None:
            if total == 1:
                return (
                    "No route is recommended: the only available route contains No-Travel "
                    "conditions. Do not travel under these conditions; consider delaying "
                    "departure or changing the trip."
                )
            labels = ", ".join(candidate.label for candidate in unsafe)
            return (
                f"No route is recommended: all {total} alternative routes contain No-Travel "
                f"conditions ({labels}). Do not travel under these conditions; consider "
                "delaying departure or changing the trip."
            )

        label = recommended.label
        runner_up = eligible[1] if len(eligible) > 1 else None
        severities = recommended.criterion_values()

        if decided_by == "severe_miles":
            if runner_up is not None:
                other = runner_up.criterion_values()
                detail = (
                    f"fewest Severe-risk miles among eligible routes "
                    f"({severities['severe_miles']:.2f} mi vs "
                    f"{other['severe_miles']:.2f} mi for {runner_up.label})"
                )
            else:
                detail = (
                    f"only route without No-Travel conditions, with "
                    f"{severities['severe_miles']:.2f} Severe-risk miles"
                )
        elif decided_by == "high_miles":
            other = runner_up.criterion_values()  # type: ignore[union-attr]
            detail = (
                f"Severe-risk mileage is tied at {severities['severe_miles']:.2f} mi; "
                f"fewest High-risk miles ({severities['high_miles']:.2f} mi vs "
                f"{other['high_miles']:.2f} mi for {runner_up.label})"  # type: ignore[union-attr]
            )
        elif decided_by == "average_risk_score":
            other = runner_up.criterion_values()  # type: ignore[union-attr]
            detail = (
                "Severe-risk and High-risk mileage are tied; lowest distance-weighted "
                f"average risk score ({severities['average_risk_score']:.4f} vs "
                f"{other['average_risk_score']:.4f} for {runner_up.label})"  # type: ignore[union-attr]
            )
        elif decided_by == "duration_minutes":
            other = runner_up.criterion_values()  # type: ignore[union-attr]
            detail = (
                "Severe-risk miles, High-risk miles and average risk score are tied; "
                f"shortest estimated travel time ({severities['duration_minutes']:.2f} min vs "
                f"{other['duration_minutes']:.2f} min for {runner_up.label})"  # type: ignore[union-attr]
            )
        elif decided_by == "tie_break":
            other_label = runner_up.label if runner_up else "the other eligible route"
            detail = (
                f"all four recommendation criteria are equal to {other_label}; "
                f"{label} wins the deterministic tie-break (earlier alternative returned "
                "by the routing provider)"
            )
        else:  # only_eligible_route
            detail = (
                "it is the only route without No-Travel conditions"
            )

        sentence = f"{label} is recommended: {detail}."
        if unsafe:
            unsafe_labels = ", ".join(candidate.label for candidate in unsafe)
            sentence += (
                f" {unsafe_labels} contain No-Travel conditions and cannot be recommended."
            )
        return sentence

    @staticmethod
    def _build_comparison(
        *,
        candidate: RouteCandidate,
        baseline: RouteCandidate,
        has_recommended: bool,
        rank: int,
        is_recommended: bool,
        is_top_ranked: bool,
    ) -> "RouteComparison":
        metrics = candidate.metric_values()
        baseline_metrics = baseline.metric_values()

        delta: dict[str, float] | None = None
        comparison_summary: str

        if is_recommended:
            comparison_summary = "Recommended route."
        elif not has_recommended:
            comparison_summary = (
                "Highest-ranked alternative, but it contains No-Travel conditions and is not "
                "recommended for travel."
                if is_top_ranked
                else "Contains No-Travel conditions; not recommended for travel."
            )
        elif candidate.has_no_travel_conditions:
            comparison_summary = (
                f"Contains {metrics['no_travel_miles']:.2f} mi of No-Travel conditions; "
                "not eligible for recommendation."
            )
        else:
            delta = {
                criterion: round(metrics[criterion] - baseline_metrics[criterion], 4)
                for criterion in RECOMMENDATION_CRITERIA
            }
            comparison_summary = (
                RecommendationEngine._describe_difference(candidate, baseline)
                + f" relative to the recommended {baseline.label}."
            )

        return RouteComparison(
            route_id=candidate.route_id,
            label=candidate.label,
            rank=rank,
            eligible=candidate.is_eligible,
            has_no_travel_conditions=candidate.has_no_travel_conditions,
            is_recommended=is_recommended,
            metrics=metrics,
            delta_vs_recommended=delta,
            comparison_summary=comparison_summary,
        )

    @staticmethod
    def _describe_difference(candidate: RouteCandidate, baseline: RouteCandidate) -> str:
        current = candidate.criterion_values()
        reference = baseline.criterion_values()
        parts: list[str] = []

        for criterion, unit, decimals in (
            ("severe_miles", "Severe-risk miles", 2),
            ("high_miles", "High-risk miles", 2),
            ("average_risk_score", "average risk", 4),
            ("duration_minutes", "travel time", 1),
        ):
            difference = current[criterion] - reference[criterion]
            if abs(difference) < 10 ** (-(decimals + 2)):
                continue
            if criterion == "duration_minutes":
                text = f"{abs(difference):.{decimals}f} min {'longer' if difference > 0 else 'shorter'}"
            elif criterion == "average_risk_score":
                text = f"{abs(difference):.{decimals}f} {'higher' if difference > 0 else 'lower'} {unit}"
            elif difference > 0:
                text = f"{abs(difference):.{decimals}f} more {unit}"
            else:
                text = f"{abs(difference):.{decimals}f} fewer {unit}"
            parts.append(text)

        if not parts:
            return "Identical Severe-risk miles, High-risk miles, average risk and travel time"
        return "; ".join(parts)
