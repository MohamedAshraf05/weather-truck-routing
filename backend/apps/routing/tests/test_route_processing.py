"""Geometry validation, measurement, interpolation and polyline tests."""

from __future__ import annotations

from django.test import SimpleTestCase

from apps.core.exceptions import InvalidRouteGeometryError
from apps.core.geo import polyline_decode, polyline_encode
from apps.routing.services.route_processing import (
    bounds_from_geometry,
    cumulative_distances_miles,
    interpolate_along_geometry,
    validate_route_geometry,
)


class GeometryValidationTests(SimpleTestCase):
    def test_accepts_geojson_linestring_and_raw_coordinates(self):
        coords = [[-96.8, 32.8], [-96.7, 32.9]]
        self.assertEqual(validate_route_geometry({"type": "LineString", "coordinates": coords}, "p"), coords)
        self.assertEqual(validate_route_geometry(coords, "p"), coords)

    def test_accepts_elevation_and_normalises_to_lon_lat_floats(self):
        coords = [[-96, 32, 130], [-95, 33, 140.5]]
        self.assertEqual(validate_route_geometry(coords, "p"), [[-96.0, 32.0], [-95.0, 33.0]])

    def test_rejects_invalid_geometries(self):
        invalid_inputs = [
            None,
            "not-a-geometry",
            {"type": "Point", "coordinates": [-96, 32]},
            {"type": "LineString", "coordinates": [[-96, 32]]},
            {"type": "LineString", "coordinates": []},
            [[-96, 32]],
            [[-96]],
            [[-96, 32], [181, 33]],       # longitude out of range
            [[-96, 32], [-95, 91]],       # latitude out of range
            [[-96, 32], ["x", 33]],       # non-numeric
            [[-96, 32], [None, 33]],
            [[True, 32], [-95, 33]],      # bool is not a coordinate
            [[float("nan"), 32], [-95, 33]],
            [[-96, 32], [-95, float("inf")]],
            [["123", 32], [-95, 33]],
        ]
        for geometry in invalid_inputs:
            with self.subTest(geometry=geometry):
                with self.assertRaises(InvalidRouteGeometryError) as context:
                    validate_route_geometry(geometry, "test_provider")
                self.assertEqual(context.exception.code, "invalid_route_geometry")
                self.assertEqual(context.exception.details.get("provider"), "test_provider")


class DistanceAndBoundsTests(SimpleTestCase):
    def test_cumulative_distances_add_up(self):
        coords = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]]
        cumulative = cumulative_distances_miles(coords)
        self.assertEqual(cumulative[0], 0.0)
        self.assertAlmostEqual(cumulative[1], 69.09, delta=0.2)
        self.assertAlmostEqual(cumulative[2], cumulative[1] + 69.09, delta=0.3)
        self.assertEqual(len(cumulative), 3)

    def test_bounds(self):
        coords = [[-97.0, 32.0], [-96.0, 33.0], [-96.5, 31.5]]
        self.assertEqual(
            bounds_from_geometry(coords),
            {
                "min_latitude": 31.5,
                "min_longitude": -97.0,
                "max_latitude": 33.0,
                "max_longitude": -96.0,
            },
        )


class InterpolationTests(SimpleTestCase):
    def test_interpolates_along_geometry(self):
        coords = [[0.0, 0.0], [0.0, 1.0]]  # lon 0, lat 0 -> 1
        cumulative = cumulative_distances_miles(coords)
        total = cumulative[-1]

        lat, lon = interpolate_along_geometry(coords, cumulative, total / 2)
        self.assertAlmostEqual(lat, 0.5, places=6)
        self.assertAlmostEqual(lon, 0.0, places=6)

        # Extrapolation clamps to the endpoints.
        start_lat, start_lon = interpolate_along_geometry(coords, cumulative, -10)
        end_lat, end_lon = interpolate_along_geometry(coords, cumulative, total * 2)
        self.assertEqual((start_lat, start_lon), (0.0, 0.0))
        self.assertEqual((end_lat, end_lon), (1.0, 0.0))

    def test_multisegment_interpolation_uses_segment_containing_target(self):
        coords = [[0.0, 0.0], [0.0, 1.0], [1.0, 1.0]]
        cumulative = [0.0, 10.0, 30.0]
        lat, lon = interpolate_along_geometry(coords, cumulative, 5.0)
        self.assertAlmostEqual(lat, 0.5)
        self.assertAlmostEqual(lon, 0.0)
        lat, lon = interpolate_along_geometry(coords, cumulative, 20.0)
        self.assertAlmostEqual(lat, 1.0)
        self.assertAlmostEqual(lon, 0.5)
        lat, lon = interpolate_along_geometry(coords, cumulative, 30.0)
        self.assertAlmostEqual(lat, 1.0)
        self.assertAlmostEqual(lon, 1.0)

    def test_requires_matching_inputs(self):
        with self.assertRaises(ValueError):
            interpolate_along_geometry([[0, 0]], [0.0], 1.0)
        with self.assertRaises(ValueError):
            interpolate_along_geometry([[0, 0], [1, 0]], [0.0], 1.0)


class PolylineTests(SimpleTestCase):
    def test_google_reference_polyline(self):
        points = [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]
        encoded = polyline_encode(points)
        self.assertEqual(encoded, "_p~iF~ps|U_ulLnnqC_mqNvxq`@")
        decoded = polyline_decode(encoded)
        self.assertEqual(len(decoded), 3)
        for (lat, lon), (exp_lat, exp_lon) in zip(decoded, points):
            self.assertAlmostEqual(lat, exp_lat, places=5)
            self.assertAlmostEqual(lon, exp_lon, places=5)

    def test_round_trip_negative_and_fractional_coordinates(self):
        points = [(-33.8688, 151.2093), (32.7767, -96.797), (0.0, 0.0), (51.5074, -0.1278)]
        decoded = polyline_decode(polyline_encode(points))
        for (lat, lon), (exp_lat, exp_lon) in zip(decoded, points):
            self.assertAlmostEqual(lat, exp_lat, places=5)
            self.assertAlmostEqual(lon, exp_lon, places=5)
