"""Lexicographic recommendation engine tests (PDF priority order + policies)."""

from __future__ import annotations

from django.test import SimpleTestCase

from apps.recommendations.services import RecommendationEngine, RouteCandidate


def candidate(route_id: str, *, index: int = 0, **overrides) -> RouteCandidate:
    values = {
        "severe_miles": 10.0,
        "high_miles": 10.0,
        "average_risk_score": 1.0,
        "duration_minutes": 60.0,
        "no_travel_miles": 0.0,
    }
    values.update(overrides)
    return RouteCandidate(
        route_id=route_id,
        alternative_index=index,
        label=f"Route {index + 1}",
        **values,
    )


class RecommendationCriteriaTests(SimpleTestCase):
    def test_1_fewest_severe_miles_wins_even_if_slower(self):
        slower_but_safer = candidate(
            "a", index=0, severe_miles=5, high_miles=30, average_risk_score=2.5, duration_minutes=120
        )
        faster_riskier = candidate(
            "b", index=1, severe_miles=10, high_miles=0, average_risk_score=0.5, duration_minutes=40
        )
        result = RecommendationEngine.recommend([faster_riskier, slower_but_safer])
        self.assertEqual(result.recommended_route_id, "a")
        self.assertEqual(result.status, "recommended")
        self.assertEqual(result.decided_by, "severe_miles")
        self.assertIn("fewest Severe-risk miles", result.reason)
        self.assertEqual([r.route_id for r in result.rankings], ["a", "b"])
        self.assertEqual([r.rank for r in result.rankings], [1, 2])

    def test_2_fewest_high_miles_when_severe_tied(self):
        a = candidate("a", index=0, severe_miles=5, high_miles=10, average_risk_score=2.9, duration_minutes=200)
        b = candidate("b", index=1, severe_miles=5, high_miles=20, average_risk_score=0.1, duration_minutes=20)
        result = RecommendationEngine.recommend([b, a])
        self.assertEqual(result.recommended_route_id, "a")
        self.assertEqual(result.decided_by, "high_miles")
        self.assertIn("fewest High-risk miles", result.reason)

    def test_3_lowest_average_risk_when_severe_and_high_tied(self):
        a = candidate("a", index=0, severe_miles=5, high_miles=10, average_risk_score=1.1000, duration_minutes=200)
        b = candidate("b", index=1, severe_miles=5, high_miles=10, average_risk_score=1.2000, duration_minutes=20)
        result = RecommendationEngine.recommend([b, a])
        self.assertEqual(result.recommended_route_id, "a")
        self.assertEqual(result.decided_by, "average_risk_score")
        self.assertIn("average risk score", result.reason)

    def test_4_shortest_duration_when_first_three_tied(self):
        slow = candidate("slow", index=0, severe_miles=5, high_miles=10, average_risk_score=1.0, duration_minutes=90)
        fast = candidate("fast", index=2, severe_miles=5, high_miles=10, average_risk_score=1.0, duration_minutes=60)
        result = RecommendationEngine.recommend([slow, fast])
        self.assertEqual(result.recommended_route_id, "fast")
        self.assertEqual(result.decided_by, "duration_minutes")
        self.assertIn("shortest estimated travel time", result.reason)

    def test_travel_time_never_outweighs_safety(self):
        fast_unsafe = candidate("fast", index=0, severe_miles=0.1, high_miles=0, average_risk_score=0.1, duration_minutes=10)
        slow_safe = candidate("slow", index=1, severe_miles=0, high_miles=50, average_risk_score=2.0, duration_minutes=300)
        result = RecommendationEngine.recommend([fast_unsafe, slow_safe])
        self.assertEqual(result.recommended_route_id, "slow")
        self.assertEqual(result.decided_by, "severe_miles")

    def test_all_four_equal_uses_deterministic_alternative_index_tie_break(self):
        first = candidate("first", index=0)
        second = candidate("second", index=1)
        result = RecommendationEngine.recommend([second, first])
        self.assertEqual(result.recommended_route_id, "first")
        self.assertEqual(result.decided_by, "tie_break")
        self.assertIn("deterministic tie-break", result.reason)
        # Input order does not matter.
        reversed_result = RecommendationEngine.recommend([first, second])
        self.assertEqual(reversed_result.recommended_route_id, "first")

    def test_differences_below_reported_precision_count_as_tied(self):
        a = candidate("a", index=0, severe_miles=10.001)
        b = candidate("b", index=1, severe_miles=10.004)
        result = RecommendationEngine.recommend([a, b])
        self.assertEqual(result.decided_by, "tie_break")
        self.assertEqual(result.recommended_route_id, "a")

    def test_only_eligible_route(self):
        result = RecommendationEngine.recommend([candidate("only", index=0)])
        self.assertEqual(result.recommended_route_id, "only")
        self.assertEqual(result.decided_by, "only_eligible_route")
        self.assertIn("only route without No-Travel conditions", result.reason)

    def test_comparisons_include_deltas_for_eligible_runner_up(self):
        winner = candidate("winner", index=0, severe_miles=0, high_miles=10, average_risk_score=0.5, duration_minutes=60)
        runner = candidate("runner", index=1, severe_miles=5, high_miles=10, average_risk_score=1.5, duration_minutes=50)
        result = RecommendationEngine.recommend([winner, runner])
        comparisons = {item.route_id: item for item in result.comparisons}
        self.assertIsNone(comparisons["winner"].delta_vs_recommended)
        self.assertEqual(comparisons["winner"].comparison_summary, "Recommended route.")
        delta = comparisons["runner"].delta_vs_recommended
        self.assertEqual(delta["severe_miles"], 5.0)
        self.assertEqual(delta["high_miles"], 0.0)
        self.assertEqual(delta["average_risk_score"], 1.0)
        self.assertEqual(delta["duration_minutes"], -10.0)
        self.assertIn("5.00 more Severe-risk miles", comparisons["runner"].comparison_summary)
        self.assertIn("10.0 min shorter", comparisons["runner"].comparison_summary)


class NoTravelPolicyTests(SimpleTestCase):
    def test_route_with_no_travel_is_not_recommended_when_safe_route_exists(self):
        safe = candidate("safe", index=0, severe_miles=12, high_miles=30, average_risk_score=2.2, duration_minutes=120)
        partly_unsafe = candidate(
            "unsafe", index=1, severe_miles=0, high_miles=0, average_risk_score=0.1, duration_minutes=30, no_travel_miles=5
        )
        result = RecommendationEngine.recommend([partly_unsafe, safe])
        self.assertEqual(result.recommended_route_id, "safe")
        self.assertEqual(result.status, "recommended")
        self.assertEqual(result.no_travel_route_ids, ("unsafe",))
        self.assertFalse(result.all_routes_have_no_travel)
        # Unsafe route is ranked after every eligible route.
        self.assertEqual([r.route_id for r in result.rankings], ["safe", "unsafe"])
        self.assertEqual(result.rankings[1].priority_group, "contains_no_travel")
        self.assertFalse(result.rankings[1].eligible)
        self.assertIn("No-Travel conditions", result.reason)
        comparisons = {item.route_id: item for item in result.comparisons}
        self.assertIsNone(comparisons["unsafe"].delta_vs_recommended)
        self.assertTrue(comparisons["unsafe"].has_no_travel_conditions)
        self.assertIn("not eligible for recommendation", comparisons["unsafe"].comparison_summary)

    def test_all_routes_with_no_travel_yields_no_recommendation(self):
        a = candidate("a", index=0, severe_miles=0, no_travel_miles=4, high_miles=5)
        b = candidate("b", index=1, severe_miles=0, no_travel_miles=10, high_miles=0)
        c = candidate("c", index=2, severe_miles=1, no_travel_miles=2, high_miles=0)
        result = RecommendationEngine.recommend([a, b, c])
        self.assertEqual(result.status, "no_safe_route")
        self.assertIsNone(result.recommended_route_id)
        self.assertIsNone(result.decided_by)
        self.assertTrue(result.all_routes_have_no_travel)
        self.assertFalse(result.recommended)
        # All routes are ranked by the same criteria for information:
        # b (0 severe, 0 high) < a (0 severe, 5 high) < c (1 severe).
        self.assertEqual(result.no_travel_route_ids, ("b", "a", "c"))
        self.assertEqual([r.route_id for r in result.rankings], ["b", "a", "c"])
        self.assertTrue(all(not r.is_recommended for r in result.rankings))
        self.assertEqual(sorted(result.no_travel_route_ids), ["a", "b", "c"])
        self.assertIn("No route is recommended", result.reason)
        self.assertIn("all 3 alternative routes contain No-Travel conditions", result.reason)
        self.assertTrue(all(item.delta_vs_recommended is None for item in result.comparisons))
        top = next(item for item in result.comparisons if item.route_id == "b")
        self.assertIn("Highest-ranked alternative", top.comparison_summary)
        payload = result.to_dict()
        self.assertEqual(payload["status"], "no_safe_route")
        self.assertFalse(payload["available"])
        self.assertIsNone(payload["recommended_route_id"])

    def test_single_route_with_no_travel(self):
        result = RecommendationEngine.recommend([candidate("only", index=0, no_travel_miles=1.5)])
        self.assertEqual(result.status, "no_safe_route")
        self.assertIsNone(result.recommended_route_id)
        self.assertIn("No route is recommended", result.reason)
        self.assertIn("only available route", result.reason)

    def test_eligible_routes_always_rank_before_unsafe(self):
        unsafe_best = candidate("unsafe-best", index=0, severe_miles=0, high_miles=0, average_risk_score=0, duration_minutes=1, no_travel_miles=0.01)
        eligible_worst = candidate("eligible-worst", index=1, severe_miles=50, high_miles=50, average_risk_score=3.0, duration_minutes=500)
        result = RecommendationEngine.recommend([unsafe_best, eligible_worst])
        self.assertEqual(result.recommended_route_id, "eligible-worst")
        self.assertEqual(result.rankings[0].route_id, "eligible-worst")


class RecommendationValidationTests(SimpleTestCase):
    def test_requires_candidates(self):
        with self.assertRaises(ValueError):
            RecommendationEngine.recommend([])

    def test_requires_unique_route_ids(self):
        with self.assertRaises(ValueError):
            RecommendationEngine.recommend([candidate("same"), candidate("same", index=1)])

    def test_rejects_invalid_metrics(self):
        with self.assertRaises(ValueError):
            candidate("a", severe_miles=-1)
        with self.assertRaises(ValueError):
            candidate("a", duration_minutes=float("nan"))
        with self.assertRaises(ValueError):
            candidate("a", average_risk_score=True)  # type: ignore[arg-type]
