"""PDF risk threshold, load rule, combination and aggregation tests."""

from __future__ import annotations

from decimal import Decimal

from django.test import SimpleTestCase

from apps.risk_engine.rules import (
    RiskLevel,
    classify_rain_inches_per_hour,
    classify_snow_inches_per_hour,
    classify_wind_mph,
    risk_score,
)
from apps.risk_engine.services import (
    CheckpointRiskInput,
    RiskAggregator,
    RiskCalculator,
    WeatherValues,
    apply_load_rules,
)

LOW = RiskLevel.LOW
MOD = RiskLevel.MODERATE
HIGH = RiskLevel.HIGH
SEVERE = RiskLevel.SEVERE
NO_TRAVEL = RiskLevel.NO_TRAVEL


class WindThresholdTests(SimpleTestCase):
    def test_pdf_wind_boundaries(self):
        cases = [
            (0, LOW),
            (24.9, LOW),
            (24.99, LOW),
            (25, MOD),
            (25.01, MOD),
            (34, MOD),
            (34.9, MOD),
            (34.99, MOD),
            (35, HIGH),
            (35.01, HIGH),
            (44, HIGH),
            (44.9, HIGH),
            (44.99, HIGH),
            (45, SEVERE),
            (45.01, SEVERE),
            (54, SEVERE),
            (54.9, SEVERE),
            (54.99, SEVERE),
            (55, NO_TRAVEL),
            (55.01, NO_TRAVEL),
            (80, NO_TRAVEL),
        ]
        for value, expected in cases:
            with self.subTest(wind=value):
                self.assertEqual(classify_wind_mph(value), expected)

    def test_wind_accepts_decimal_and_string(self):
        self.assertEqual(classify_wind_mph(Decimal("25")), MOD)
        self.assertEqual(classify_wind_mph("34.999"), MOD)
        self.assertEqual(classify_wind_mph("35"), HIGH)

    def test_wind_rejects_non_numeric_and_negative(self):
        for invalid in (True, "abc", None, float("nan"), float("inf")):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    classify_wind_mph(invalid)


class RainThresholdTests(SimpleTestCase):
    def test_immediately_below_at_and_above_each_threshold(self):
        cases = [
            # 0.10 in/hr boundary: Low -> Moderate
            (0.0999, LOW),
            (0.10, MOD),
            (0.1001, MOD),
            # 0.25 in/hr boundary: Moderate -> High
            (0.2499, MOD),
            (0.25, HIGH),
            (0.2501, HIGH),
            # 0.50 in/hr boundary: High -> Severe
            (0.4999, HIGH),
            (0.50, SEVERE),
            (0.5001, SEVERE),
            # 1.00 in/hr: 1.00 is still Severe, >1.00 is No Travel
            (0.9999, SEVERE),
            (1.00, SEVERE),
            (1.0001, NO_TRAVEL),
        ]
        for value, expected in cases:
            with self.subTest(rain=value):
                self.assertEqual(classify_rain_inches_per_hour(value), expected)

    def test_zero_and_extreme(self):
        self.assertEqual(classify_rain_inches_per_hour(0), LOW)
        self.assertEqual(classify_rain_inches_per_hour(0.09), LOW)
        self.assertEqual(classify_rain_inches_per_hour(2.5), NO_TRAVEL)
        self.assertEqual(classify_rain_inches_per_hour(Decimal("1.00")), SEVERE)
        self.assertEqual(classify_rain_inches_per_hour(Decimal("1.0000001")), NO_TRAVEL)


class SnowThresholdTests(SimpleTestCase):
    def test_immediately_below_at_and_above_each_threshold(self):
        cases = [
            # 0.5 boundary: Low -> Moderate
            (0.4999, LOW),
            (0.5, MOD),
            (0.5001, MOD),
            # 1.0 boundary: Moderate -> High
            (0.9999, MOD),
            (1.0, HIGH),
            (1.0001, HIGH),
            # 2.0 boundary: High -> Severe
            (1.9999, HIGH),
            (2.0, SEVERE),
            (2.0001, SEVERE),
            # 3.0: 3.0 is still Severe, >3.0 is No Travel
            (2.9999, SEVERE),
            (3.0, SEVERE),
            (3.0001, NO_TRAVEL),
        ]
        for value, expected in cases:
            with self.subTest(snow=value):
                self.assertEqual(classify_snow_inches_per_hour(value), expected)

    def test_zero_and_extreme(self):
        self.assertEqual(classify_snow_inches_per_hour(0), LOW)
        self.assertEqual(classify_snow_inches_per_hour(0.49), LOW)
        self.assertEqual(classify_snow_inches_per_hour(6), NO_TRAVEL)


class LoadRuleTests(SimpleTestCase):
    def test_55_plus_is_no_travel_for_any_load(self):
        for load in (1, 1000, 30000, 40000, 80000):
            with self.subTest(load=load):
                result = apply_load_rules(55, load)
                self.assertEqual(result.base_level, NO_TRAVEL)
                self.assertEqual(result.adjusted_level, NO_TRAVEL)
                self.assertEqual(result.applied_rule, "wind_55_plus_any_load")
        self.assertEqual(apply_load_rules(60, 1).adjusted_level, NO_TRAVEL)

    def test_45_to_54_and_load_over_30000_is_no_travel(self):
        result = apply_load_rules(45, 30000.01)
        self.assertEqual(result.base_level, SEVERE)
        self.assertEqual(result.adjusted_level, NO_TRAVEL)
        self.assertEqual(result.applied_rule, "wind_45_to_54_load_over_30000")

        result = apply_load_rules(54.99, 50000)
        self.assertEqual(result.adjusted_level, NO_TRAVEL)
        self.assertEqual(result.applied_rule, "wind_45_to_54_load_over_30000")

    def test_45_to_54_at_exactly_30000_is_not_overridden(self):
        for wind in (45, 50, 54.99):
            with self.subTest(wind=wind):
                result = apply_load_rules(wind, 30000)
                self.assertEqual(result.base_level, SEVERE)
                self.assertEqual(result.adjusted_level, SEVERE)
                self.assertIsNone(result.applied_rule)
                self.assertIsNone(result.reason)

    def test_35_to_44_and_load_over_40000_is_severe(self):
        result = apply_load_rules(35, 40000.01)
        self.assertEqual(result.base_level, HIGH)
        self.assertEqual(result.adjusted_level, SEVERE)
        self.assertEqual(result.applied_rule, "wind_35_to_44_load_over_40000")

        result = apply_load_rules(44.99, 60000)
        self.assertEqual(result.adjusted_level, SEVERE)
        self.assertEqual(result.applied_rule, "wind_35_to_44_load_over_40000")

    def test_35_to_44_at_exactly_40000_is_not_overridden(self):
        for wind in (35, 40, 44.99):
            with self.subTest(wind=wind):
                result = apply_load_rules(wind, 40000)
                self.assertEqual(result.base_level, HIGH)
                self.assertEqual(result.adjusted_level, HIGH)
                self.assertIsNone(result.applied_rule)

    def test_no_invented_rules_below_35_or_at_30k_for_severe_band(self):
        # 44.99 mph with 30,001 lb: above 30k but below 45 and not above 40k -> no rule.
        result = apply_load_rules(44.99, 30001)
        self.assertEqual(result.base_level, HIGH)
        self.assertEqual(result.adjusted_level, HIGH)
        self.assertIsNone(result.applied_rule)
        # Below 35 mph, even very heavy loads do not change classification.
        result = apply_load_rules(34.99, 90000)
        self.assertEqual(result.adjusted_level, MOD)
        self.assertIsNone(result.applied_rule)
        result = apply_load_rules(20, 90000)
        self.assertEqual(result.adjusted_level, LOW)
        self.assertIsNone(result.applied_rule)

    def test_load_rules_validate_inputs(self):
        with self.assertRaises(ValueError):
            apply_load_rules(40, 0)
        with self.assertRaises(ValueError):
            apply_load_rules(-1, 1000)


class RiskCombinationTests(SimpleTestCase):
    def test_load_rules_never_affect_rain_or_snow(self):
        assessment = RiskCalculator.assess(
            WeatherValues(wind_speed_mph=5, rain_inches_per_hour=0.6, snow_inches_per_hour=0),
            50000,
        )
        self.assertEqual(assessment.wind_risk, LOW)
        self.assertEqual(assessment.wind_risk_with_load, LOW)
        self.assertEqual(assessment.rain_risk, SEVERE)
        self.assertEqual(assessment.snow_risk, LOW)
        self.assertEqual(assessment.risk_level, SEVERE)
        self.assertEqual(assessment.base_risk_level, SEVERE)
        self.assertIsNone(assessment.load_rule_applied)
        self.assertEqual(assessment.risk_basis, ("rain",))

        # 50 mph with heavy load is No Travel for wind, but rain/snow untouched.
        assessment = RiskCalculator.assess(
            WeatherValues(wind_speed_mph=50, rain_inches_per_hour=0.3, snow_inches_per_hour=1.5),
            35000,
        )
        self.assertEqual(assessment.wind_risk, SEVERE)
        self.assertEqual(assessment.wind_risk_with_load, NO_TRAVEL)
        self.assertEqual(assessment.rain_risk, HIGH)
        self.assertEqual(assessment.snow_risk, HIGH)
        self.assertEqual(assessment.risk_level, NO_TRAVEL)
        self.assertEqual(assessment.base_risk_level, SEVERE)
        self.assertEqual(assessment.risk_basis, ("wind",))

    def test_overall_risk_is_most_severe_condition_and_keeps_base(self):
        assessment = RiskCalculator.assess(
            WeatherValues(wind_speed_mph=40, rain_inches_per_hour=0.05, snow_inches_per_hour=0.2),
            45000,
        )
        self.assertEqual(assessment.wind_risk, HIGH)
        self.assertEqual(assessment.wind_risk_with_load, SEVERE)
        self.assertEqual(assessment.base_risk_level, HIGH)
        self.assertEqual(assessment.risk_level, SEVERE)
        self.assertEqual(assessment.base_risk_basis, ("wind",))
        self.assertEqual(assessment.risk_basis, ("wind",))
        self.assertEqual(assessment.load_rule_applied, "wind_35_to_44_load_over_40000")
        self.assertTrue(assessment.wind_risk_adjusted_by_load)

    def test_multiple_conditions_at_max_are_all_listed(self):
        assessment = RiskCalculator.assess(
            WeatherValues(wind_speed_mph=25, rain_inches_per_hour=0.3, snow_inches_per_hour=0.1),
            10000,
        )
        self.assertEqual(assessment.wind_risk, MOD)
        self.assertEqual(assessment.rain_risk, HIGH)
        self.assertEqual(assessment.risk_level, HIGH)
        self.assertEqual(assessment.risk_basis, ("rain",))

        assessment = RiskCalculator.assess(
            WeatherValues(wind_speed_mph=36, rain_inches_per_hour=0.3, snow_inches_per_hour=0.1),
            10000,
        )
        self.assertEqual(assessment.risk_level, HIGH)
        self.assertEqual(assessment.risk_basis, ("wind", "rain"))

    def test_boundary_values_inside_assessment(self):
        # Rain exactly 1.00 and snow exactly 3.0 stay Severe (not No Travel).
        assessment = RiskCalculator.assess(
            WeatherValues(wind_speed_mph=10, rain_inches_per_hour=1.00, snow_inches_per_hour=3.0),
            5000,
        )
        self.assertEqual(assessment.rain_risk, SEVERE)
        self.assertEqual(assessment.snow_risk, SEVERE)
        self.assertEqual(assessment.risk_level, SEVERE)

    def test_missing_weather_is_fail_safe_no_travel(self):
        assessment = RiskCalculator.missing_weather_assessment()
        self.assertEqual(assessment.risk_level, NO_TRAVEL)
        self.assertEqual(assessment.base_risk_level, NO_TRAVEL)
        self.assertEqual(assessment.risk_basis, ("missing_weather",))
        self.assertTrue(assessment.missing_weather)
        self.assertIsNone(assessment.wind_risk)
        self.assertIsNone(assessment.load_rule_applied)

    def test_negative_weather_values_rejected(self):
        with self.assertRaises(ValueError):
            RiskCalculator.assess(WeatherValues(-1, 0, 0), 1000)
        with self.assertRaises(ValueError):
            RiskCalculator.assess(WeatherValues(10, -0.1, 0), 1000)
        with self.assertRaises(ValueError):
            RiskCalculator.assess(WeatherValues(10, 0, -0.1), 1000)

    def test_risk_scores_follow_assumption_a2(self):
        self.assertEqual(risk_score(LOW), 0)
        self.assertEqual(risk_score(MOD), 1)
        self.assertEqual(risk_score(HIGH), 2)
        self.assertEqual(risk_score(SEVERE), 3)
        self.assertEqual(risk_score(NO_TRAVEL), 4)


class RiskAggregatorTests(SimpleTestCase):
    def test_distance_weighted_risk_miles_and_average(self):
        aggregate = RiskAggregator.aggregate(
            [
                CheckpointRiskInput(LOW, 5),
                CheckpointRiskInput(HIGH, 10),
                CheckpointRiskInput(LOW, 5),
                CheckpointRiskInput("moderate", 2),
            ]
        )
        self.assertEqual(aggregate.risk_miles["low"], 10)
        self.assertEqual(aggregate.risk_miles["moderate"], 2)
        self.assertEqual(aggregate.risk_miles["high"], 10)
        self.assertEqual(aggregate.risk_miles["severe"], 0)
        self.assertEqual(aggregate.risk_miles["no_travel"], 0)
        self.assertEqual(aggregate.checkpoint_counts["low"], 2)
        self.assertEqual(aggregate.checkpoint_counts["high"], 1)
        self.assertEqual(aggregate.total_checkpoints, 4)
        self.assertEqual(aggregate.total_represented_miles, 22)
        # (0*5 + 2*10 + 0*5 + 1*2) / 22
        self.assertAlmostEqual(aggregate.average_risk_score, 22 / 22)
        self.assertEqual(aggregate.max_risk_level, HIGH)
        self.assertTrue(aggregate.weather_data_complete)
        self.assertEqual(aggregate.missing_weather_checkpoints, 0)

        # Not count * interval: weights drive the result.
        uneven = RiskAggregator.aggregate(
            [CheckpointRiskInput(LOW, 12.5), CheckpointRiskInput(SEVERE, 25), CheckpointRiskInput(LOW, 12.5)]
        )
        self.assertEqual(uneven.risk_miles["severe"], 25)
        self.assertEqual(uneven.risk_miles["low"], 25)
        self.assertAlmostEqual(uneven.average_risk_score, (3 * 25) / 50)

    def test_missing_weather_and_load_adjustments_are_counted(self):
        aggregate = RiskAggregator.aggregate(
            [
                CheckpointRiskInput(NO_TRAVEL, 10, weather_available=False),
                CheckpointRiskInput(
                    SEVERE, 15, load_rule_applied="wind_35_to_44_load_over_40000"
                ),
                CheckpointRiskInput(LOW, 5),
            ]
        )
        self.assertEqual(aggregate.risk_miles["no_travel"], 10)
        self.assertEqual(aggregate.risk_miles["severe"], 15)
        self.assertEqual(aggregate.missing_weather_checkpoints, 1)
        self.assertEqual(aggregate.load_rule_adjusted_checkpoints, 1)
        self.assertFalse(aggregate.weather_data_complete)
        self.assertEqual(aggregate.max_risk_level, NO_TRAVEL)
        self.assertAlmostEqual(aggregate.average_risk_score, (4 * 10 + 3 * 15) / 30)

    def test_empty_checkpoints_rejected(self):
        with self.assertRaises(ValueError):
            RiskAggregator.aggregate([])
