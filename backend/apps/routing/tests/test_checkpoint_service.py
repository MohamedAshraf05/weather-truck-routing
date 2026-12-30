"""Checkpoint planning tests: spacing, EAch, geometry following, weightings."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase

from apps.core.exceptions import InvalidRouteGeometryError
from apps.routing.services import CheckpointService
from apps.routing.services.route_processing import (
    cumulative_distances_miles,
    interpolate_along_geometry,
)

DEPARTURE = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
STRAIGHT_NORTH = [[0.0, 0.0], [0.0, 1.0]]  # [lon, lat]: 1 degree north (~69.09 mi geometry)


class CheckpointSpacingTests(SimpleTestCase):
    def plan(self, *, total=100.0, interval=25, duration=6000.0, geometry=None):
        return CheckpointService.build_plan(
            geometry or STRAIGHT_NORTH,
            route_distance_miles=total,
            duration_seconds=duration,
            departure_time=DEPARTURE,
            interval_miles=interval,
            min_separation_miles=0.5,
            provider="test",
        )

    def test_25_mile_interval(self):
        result = self.plan(total=100, interval=25)
        checkpoints = result.checkpoints
        self.assertEqual([cp.distance_from_origin_miles for cp in checkpoints], [0, 25, 50, 75, 100])
        self.assertEqual([cp.sequence for cp in checkpoints], [0, 1, 2, 3, 4])
        self.assertEqual([cp.is_destination for cp in checkpoints], [False, False, False, False, True])
        self.assertEqual([cp.represented_miles for cp in checkpoints], [12.5, 25, 25, 25, 12.5])
        self.assertAlmostEqual(sum(cp.represented_miles for cp in checkpoints), 100.0)

        self.assertEqual([round(cp.latitude, 6) for cp in checkpoints], [0.0, 0.25, 0.5, 0.75, 1.0])
        self.assertEqual([cp.longitude for cp in checkpoints], [0.0] * 5)
        expected_etas = [DEPARTURE + timedelta(seconds=seconds) for seconds in (0, 1500, 3000, 4500, 6000)]
        self.assertEqual([cp.estimated_arrival_time for cp in checkpoints], expected_etas)
        self.assertAlmostEqual(result.route_distance_miles, 100.0)
        self.assertAlmostEqual(result.geometry_length_miles, cumulative_distances_miles(STRAIGHT_NORTH)[-1])
        self.assertEqual([cp.geometry_fraction for cp in checkpoints], [0.0, 0.25, 0.5, 0.75, 1.0])

    def test_50_mile_interval(self):
        result = self.plan(total=100, interval=50)
        self.assertEqual([cp.distance_from_origin_miles for cp in result.checkpoints], [0, 50, 100])
        self.assertEqual([cp.represented_miles for cp in result.checkpoints], [25.0, 50.0, 25.0])
        self.assertEqual([cp.is_destination for cp in result.checkpoints], [False, False, True])
        self.assertEqual(
            [cp.estimated_arrival_time for cp in result.checkpoints],
            [DEPARTURE, DEPARTURE + timedelta(seconds=3000), DEPARTURE + timedelta(seconds=6000)],
        )

    def test_10_mile_interval(self):
        result = self.plan(total=100, interval=10)
        self.assertEqual(
            [cp.distance_from_origin_miles for cp in result.checkpoints],
            [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
        )
        self.assertEqual([cp.represented_miles for cp in result.checkpoints], [5.0] + [10.0] * 9 + [5.0])
        self.assertAlmostEqual(sum(cp.represented_miles for cp in result.checkpoints), 100.0)
        # Only the final checkpoint is the destination; no duplicates.
        self.assertEqual([cp.is_destination for cp in result.checkpoints].count(True), 1)
        self.assertTrue(result.checkpoints[-1].is_destination)
        self.assertEqual(len({cp.distance_from_origin_miles for cp in result.checkpoints}), 11)

    def test_near_destination_regular_checkpoint_is_replaced_by_destination(self):
        # 25-mile regular checkpoint at 50 would be only 0.2 mi from the 50.2 destination.
        result = self.plan(total=50.2, interval=25)
        self.assertEqual([cp.distance_from_origin_miles for cp in result.checkpoints], [0, 25, 50.2])
        self.assertEqual([cp.is_destination for cp in result.checkpoints], [False, False, True])
        self.assertAlmostEqual(sum(cp.represented_miles for cp in result.checkpoints), 50.2, places=6)
        # Checkpoint at 25 lies halfway along the geometry fraction 25/50.2.
        self.assertAlmostEqual(result.checkpoints[1].latitude, 25 / 50.2, places=5)

    def test_separation_boundary(self):
        # 50 mi regular checkpoint is exactly 0.5 mi from destination at 50.5 -> skipped.
        skipped = self.plan(total=50.5, interval=25)
        self.assertEqual([cp.distance_from_origin_miles for cp in skipped.checkpoints], [0, 25, 50.5])
        # 0.6 mi from destination -> kept.
        kept = self.plan(total=50.6, interval=25)
        self.assertEqual([cp.distance_from_origin_miles for cp in kept.checkpoints], [0, 25, 50, 50.6])
        self.assertEqual([cp.is_destination for cp in kept.checkpoints], [False, False, False, True])

    def test_short_trip_shorter_than_interval(self):
        result = self.plan(total=24, interval=25, duration=1200)
        self.assertEqual([cp.distance_from_origin_miles for cp in result.checkpoints], [0, 24])
        self.assertEqual([cp.represented_miles for cp in result.checkpoints], [12, 12])
        self.assertEqual(
            [cp.estimated_arrival_time for cp in result.checkpoints],
            [DEPARTURE, DEPARTURE + timedelta(seconds=1200)],
        )
        self.assertEqual(result.checkpoints[1].latitude, 1.0)

    def test_weights_and_spacing_for_many_distances_and_intervals(self):
        for total in (1.0, 9.0, 24.0, 25.0, 25.4, 50.5, 60.169, 123.45):
            for interval in (10, 25, 50):
                with self.subTest(total=total, interval=interval):
                    result = self.plan(total=total, interval=interval)
                    checkpoints = result.checkpoints
                    distances = [cp.distance_from_origin_miles for cp in checkpoints]
                    self.assertEqual(distances[0], 0.0)
                    self.assertAlmostEqual(distances[-1], total, places=4)
                    self.assertEqual(len(distances), len(set(distances)))
                    self.assertEqual(distances, sorted(distances))
                    self.assertEqual([cp.sequence for cp in checkpoints], list(range(len(checkpoints))))
                    self.assertEqual([cp.is_destination for cp in checkpoints].count(True), 1)
                    self.assertTrue(checkpoints[-1].is_destination)
                    # Regular checkpoints are exact multiples of the interval.
                    regular = distances[1:-1]
                    for distance in regular:
                        self.assertAlmostEqual(distance % interval, 0.0, places=4)
                    # Every regular checkpoint is at least min separation from destination.
                    for distance in regular:
                        self.assertGreaterEqual(total - distance, 0.5 - 1e-9)
                    # Voronoi weights sum to the route distance.
                    self.assertAlmostEqual(
                        sum(cp.represented_miles for cp in checkpoints), total, places=4
                    )
                    # ETAs increase monotonically and span the full duration.
                    etas = [cp.estimated_arrival_time for cp in checkpoints]
                    self.assertEqual(etas, sorted(etas))
                    self.assertEqual(etas[0], DEPARTURE)
                    self.assertEqual(etas[-1], DEPARTURE + timedelta(seconds=6000))
                    for cp in checkpoints:
                        expected_fraction = cp.distance_from_origin_miles / total
                        self.assertAlmostEqual(
                            (cp.estimated_arrival_time - DEPARTURE).total_seconds(),
                            expected_fraction * 6000,
                            places=2,
                        )

    def test_route_length_scaling_for_sample_point(self):
        # Geometry is ~69.09 mi but the provider says the driving distance is 138.18 mi.
        geometry_length = cumulative_distances_miles(STRAIGHT_NORTH)[-1]
        total = geometry_length * 2
        result = self.plan(total=total, interval=25, duration=7200)
        checkpoint_25 = result.checkpoints[1]
        self.assertEqual(checkpoint_25.distance_from_origin_miles, 25.0)
        # 25 of 138.18 scaled miles = 0.25 of the geometry -> latitude 0.25 (since width 1 deg).
        fraction = 25.0 / total
        self.assertAlmostEqual(checkpoint_25.latitude, fraction, places=6)
        self.assertAlmostEqual(checkpoint_25.longitude, 0.0, places=6)
        self.assertAlmostEqual(result.distance_scale_factor, total / geometry_length, places=5)
        self.assertAlmostEqual(
            (checkpoint_25.estimated_arrival_time - DEPARTURE).total_seconds(), fraction * 7200, places=3
        )

    def test_checkpoints_follow_actual_route_geometry_not_straight_line(self):
        # L-shaped route: north along lon 0, then east along lat 3.
        geometry = [[0.0, 0.0], [0.0, 3.0], [3.0, 3.0]]
        cumulative = cumulative_distances_miles(geometry)
        total = cumulative[-1]
        first_leg = cumulative[1]
        result = self.plan(geometry=geometry, total=total, interval=50, duration=3600)
        checkpoints = result.checkpoints
        # Each leg is ~207 mi, total ~415 mi: 0, 50, ..., 400, then the destination.
        self.assertEqual(len(checkpoints), 10)

        # Point at 50 miles is on the northward first leg (lon 0), not on the diagonal.
        self.assertLess(checkpoints[1].distance_from_origin_miles, first_leg)
        self.assertAlmostEqual(checkpoints[1].longitude, 0.0, places=6)
        self.assertGreater(checkpoints[1].latitude, 0.0)

        # A checkpoint past the corner is on the eastward second leg (lat 3, lon > 0).
        beyond_corner = [cp for cp in checkpoints if cp.distance_from_origin_miles > first_leg]
        self.assertTrue(beyond_corner)
        first_beyond = beyond_corner[0]
        self.assertAlmostEqual(first_beyond.latitude, 3.0, places=6)
        self.assertGreater(first_beyond.longitude, 0.0)
        self.assertLess(first_beyond.longitude, 3.0)

        # Every checkpoint matches interpolating along the geometry at its distance.
        for cp in checkpoints:
            expected_lat, expected_lon = interpolate_along_geometry(
                geometry, cumulative, cp.distance_from_origin_miles
            )
            self.assertAlmostEqual(cp.latitude, expected_lat, places=5)
            self.assertAlmostEqual(cp.longitude, expected_lon, places=5)

        self.assertAlmostEqual(sum(cp.represented_miles for cp in checkpoints), total, places=3)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            self.plan(interval=0)
        with self.assertRaises(ValueError):
            self.plan(total=0)
        with self.assertRaises(ValueError):
            self.plan(duration=0)
        with self.assertRaises(InvalidRouteGeometryError):
            self.plan(geometry=[[0, 0]])
