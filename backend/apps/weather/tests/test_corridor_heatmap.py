"""Corridor sampling, heatmap storage, selected-hour forecast and classification tests."""

from __future__ import annotations

import math
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings

from apps.core.exceptions import RequestValidationError
from apps.core.geo import haversine_miles
from apps.core.time_utils import floor_to_hour, to_iso_utc, utcnow
from apps.routing.services.route_processing import cumulative_distances_miles
from apps.trips.models import CorridorCell, Route, Trip
from apps.weather.services import CorridorService, HeatmapService, WeatherService
from apps.weather.tests.fakes import FakeWeatherProvider, pleasant_weather

VERTICAL = [[-97.0, 32.0], [-97.0, 33.0]]  # 1 degree north, ~69.09 mi
VERTICAL_DISTANCE = cumulative_distances_miles(VERTICAL)[-1]


def make_trip(departure, *, load="45000"):
    return Trip.objects.create(
        origin_label="Origin",
        origin_latitude=32.0,
        origin_longitude=-97.0,
        destination_label="Destination",
        destination_latitude=33.0,
        destination_longitude=-97.0,
        departure_time=departure,
        load_weight_lbs=Decimal(load),
        checkpoint_interval_miles=25,
    )


def make_route(trip, geometry=None, distance=None):
    return Route.objects.create(
        trip=trip,
        provider_route_id="route-0",
        alternative_index=0,
        label="Route 1",
        geometry={"type": "LineString", "coordinates": geometry or VERTICAL},
        distance_miles=distance if distance is not None else VERTICAL_DISTANCE,
        duration_seconds=3600,
        eta=trip.departure_time + timedelta(seconds=3600),
    )


class CorridorSamplingTests(SimpleTestCase):
    def test_samples_centers_and_lateral_offsets_deduplicated(self):
        trip = Trip(
            departure_time=utcnow(),
            load_weight_lbs=Decimal("1000"),
        )
        route = Route(
            trip=trip,
            geometry={"type": "LineString", "coordinates": VERTICAL},
            distance_miles=VERTICAL_DISTANCE,
        )
        plans = CorridorService.sample_corridor([route])
        keys = [plan.cell_key for plan in plans]
        self.assertEqual(len(keys), len(set(keys)))
        # 4 center samples (0, 25, 50, 69.09 mi) + 3 * 4 lateral samples.
        self.assertEqual(len(plans), 12)

        by_key = {plan.cell_key: plan for plan in plans}
        # Origin center point.
        origin_key = WeatherService.coordinate_key(32.0, -97.0)
        self.assertIn(origin_key, by_key)
        # Center point 25 miles north along the route.
        midpoint_lat = 32.0 + 25.0 / VERTICAL_DISTANCE * 1.0
        midpoint_key = WeatherService.coordinate_key(midpoint_lat, -97.0)
        self.assertIn(midpoint_key, by_key)
        # Destination center point.
        self.assertIn(WeatherService.coordinate_key(33.0, -97.0), by_key)
        # Lateral point 25 miles east of the origin (bearing 90 deg + 90 deg = south);
        # check some sample lies exactly 25 miles from the origin center.
        distances_from_origin = [
            haversine_miles(32.0, -97.0, plan.latitude, plan.longitude) for plan in plans[1:]
        ]
        self.assertTrue(
            any(abs(distance - 25.0) < 0.2 for distance in distances_from_origin),
            distances_from_origin,
        )

    def test_duplicate_routes_do_not_duplicate_cells(self):
        trip = Trip(departure_time=utcnow(), load_weight_lbs=Decimal("1000"))
        route = Route(
            trip=trip,
            geometry={"type": "LineString", "coordinates": VERTICAL},
            distance_miles=VERTICAL_DISTANCE,
        )
        plans = CorridorService.sample_corridor([route, route])
        self.assertEqual(len(plans), 12)
        self.assertEqual(len({plan.cell_key for plan in plans}), 12)

    @override_settings(HEATMAP_SAMPLE_SPACING_MILES=100.0, HEATMAP_LATERAL_OFFSET_MILES=0.0)
    def test_spacing_and_lateral_offsets_are_configurable(self):
        trip = Trip(departure_time=utcnow(), load_weight_lbs=Decimal("1000"))
        route = Route(
            trip=trip,
            geometry={"type": "LineString", "coordinates": VERTICAL},
            distance_miles=VERTICAL_DISTANCE,
        )
        plans = CorridorService.sample_corridor([route])
        self.assertEqual(len(plans), 2)  # origin and destination only (route < 100 mi)

    @override_settings(HEATMAP_SAMPLE_SPACING_MILES=25.0, HEATMAP_LATERAL_OFFSET_MILES=0.0)
    def test_centers_only_when_lateral_offset_is_zero(self):
        trip = Trip(departure_time=utcnow(), load_weight_lbs=Decimal("1000"))
        route = Route(
            trip=trip,
            geometry={"type": "LineString", "coordinates": VERTICAL},
            distance_miles=VERTICAL_DISTANCE,
        )
        plans = CorridorService.sample_corridor([route])
        self.assertEqual(len(plans), 4)
        for plan in plans:
            self.assertAlmostEqual(plan.longitude, -97.0, places=3)

    @override_settings(HEATMAP_MAX_CORRIDOR_CELLS=5)
    def test_cell_count_is_capped(self):
        trip = Trip(departure_time=utcnow(), load_weight_lbs=Decimal("1000"))
        route = Route(
            trip=trip,
            geometry={"type": "LineString", "coordinates": VERTICAL},
            distance_miles=VERTICAL_DISTANCE,
        )
        plans = CorridorService.sample_corridor([route])
        self.assertEqual(len(plans), 5)

    def test_invalid_route_geometry_is_skipped(self):
        trip = Trip(departure_time=utcnow(), load_weight_lbs=Decimal("1000"))
        bad = Route(
            trip=trip,
            geometry={"type": "LineString", "coordinates": [[-97.0, 32.0]]},
            distance_miles=10,
        )
        good = Route(
            trip=trip,
            geometry={"type": "LineString", "coordinates": VERTICAL},
            distance_miles=VERTICAL_DISTANCE,
        )
        plans = CorridorService.sample_corridor([bad, good])
        self.assertEqual(len(plans), 12)

    def test_route_with_no_geometry_returns_no_cells(self):
        self.assertEqual(CorridorService.sample_corridor([]), [])


class HeatmapTestCase(TestCase):
    def setUp(self):
        self.departure = floor_to_hour(utcnow()) + timedelta(hours=1)
        self.trip = make_trip(self.departure)
        self.route = make_route(self.trip)
        self.weather_for = lambda point, hour: pleasant_weather(hour, wind=10.0)
        self.provider = FakeWeatherProvider(lambda point, hour: self.weather_for(point, hour))
        self.patcher = patch(
            "apps.weather.services.weather_service.get_weather_provider",
            return_value=self.provider,
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def offset_weather(self, point, hour):
        offset = int(round((hour - self.departure).total_seconds() / 3600))
        if offset == 1:
            return pleasant_weather(hour, wind=40.0)
        if offset == 2:
            return pleasant_weather(hour, wind=60.0)
        if offset == 4:
            return pleasant_weather(hour, wind=None)
        return pleasant_weather(hour, wind=10.0)


class CorridorPersistenceTests(HeatmapTestCase):
    def test_build_for_trip_persists_49_hour_slices_and_reuses_them(self):
        cells = CorridorService.build_for_trip(self.trip)
        self.assertEqual(len(cells), 12)
        self.assertEqual(CorridorCell.objects.filter(trip=self.trip).count(), 12)
        self.assertEqual(len(self.provider.calls), 1)
        call = self.provider.calls[0]
        self.assertEqual(call["start"], self.departure)
        self.assertEqual(call["end"], self.departure + timedelta(hours=48))
        self.assertEqual(set(call["keys"]), {cell.cell_key for cell in cells})

        for cell in cells:
            self.assertEqual(len(cell.hours), 49)
            self.assertEqual([entry["hour_offset"] for entry in cell.hours], list(range(49)))
            first = cell.hours[0]
            self.assertEqual(first["weather_status"], "available")
            self.assertEqual(first["wind_speed_mph"], 10.0)
            self.assertEqual(first["forecast_time"], to_iso_utc(self.departure))
            last = cell.hours[48]
            self.assertEqual(last["forecast_time"], to_iso_utc(self.departure + timedelta(hours=48)))
            self.assertEqual(last["weather_status"], "available")
            # Stored raw entries do not contain risk classification (load dependent).
            self.assertNotIn("risk", first)

        second = CorridorService.build_for_trip(self.trip)
        self.assertEqual(len(second), 12)
        self.assertEqual(len(self.provider.calls), 1)  # existing cells reused

        forced = CorridorService.build_for_trip(self.trip, force=True)
        self.assertEqual(len(forced), 12)
        # Forcing rebuilds cells from cached hourly observations; the provider
        # is not called again while the cached forecast rows are fresh.
        self.assertEqual(len(self.provider.calls), 1)
        self.assertEqual(CorridorCell.objects.filter(trip=self.trip).count(), 12)

    def test_trip_without_routes_builds_no_cells(self):
        empty_trip = make_trip(self.departure)
        self.assertEqual(CorridorService.build_for_trip(empty_trip), [])
        self.assertEqual(CorridorCell.objects.filter(trip=empty_trip).count(), 0)

    def test_hours_beyond_returned_provider_horizon_are_unavailable(self):
        # Provider covers only offsets 0..10 of the requested 0..48 window.
        self.weather_for = lambda point, hour: (
            pleasant_weather(hour, wind=10.0)
            if (hour - self.departure) <= timedelta(hours=10)
            else None
        )
        cells = CorridorService.build_for_trip(self.trip)
        self.assertEqual(len(cells), 12)
        for cell in cells:
            by_offset = {entry["hour_offset"]: entry for entry in cell.hours}
            self.assertEqual(by_offset[10]["weather_status"], "available")
            # Offset 11 is exactly one hour past the last returned slot, which is
            # within the one-hour matching tolerance; it must report the slot it
            # used rather than pretending the provider covered offset 11.
            self.assertEqual(by_offset[11]["weather_status"], "available")
            self.assertEqual(
                by_offset[11]["forecast_time"], to_iso_utc(self.departure + timedelta(hours=10))
            )
            for offset in range(12, 49):
                entry = by_offset[offset]
                self.assertEqual(entry["weather_status"], "unavailable")
                self.assertIsNone(entry["forecast_time"])
                self.assertIsNone(entry["wind_speed_mph"])

        payload = HeatmapService.get_forecast(self.trip, 30)
        self.assertEqual(payload["selection"]["available_cells"], 0)
        self.assertEqual(payload["selection"]["unavailable_cells"], 12)
        self.assertEqual(payload["risk_summary"]["cells_by_risk_level"]["no_travel"], 12)
        self.assertEqual(payload["cells"][0]["risk"]["risk_basis"], ["missing_weather"])


class HeatmapClassificationTests(HeatmapTestCase):
    def setUp(self):
        super().setUp()
        self.weather_for = self.offset_weather
        CorridorService.build_for_trip(self.trip)

    def test_heatmap_default_contains_all_hours_for_every_cell(self):
        payload = HeatmapService.get_heatmap(self.trip)
        self.assertEqual(payload["trip_id"], str(self.trip.public_id))
        self.assertEqual(payload["base_time"], to_iso_utc(self.departure))
        self.assertEqual(payload["forecast_horizon_hours"], 48)
        self.assertEqual(payload["hour_offsets"], list(range(49)))
        self.assertEqual(payload["cell_count"], 12)
        self.assertIsNone(payload["selection"])
        self.assertEqual(len(payload["cells"]), 12)
        self.assertEqual(len(payload["risk_legend"]), 5)
        first_cell = payload["cells"][0]
        self.assertEqual(len(first_cell["hours"]), 49)
        hours = {entry["hour_offset"]: entry for entry in first_cell["hours"]}
        self.assertEqual(hours[0]["risk"]["risk_level"], "low")
        # Wind 40 mph with a 45,000 lb load -> base High, load-adjusted Severe.
        self.assertEqual(hours[1]["risk"]["base_risk_level"], "high")
        self.assertEqual(hours[1]["risk"]["risk_level"], "severe")
        self.assertEqual(hours[1]["risk"]["load_rule_applied"], "wind_35_to_44_load_over_40000")
        self.assertEqual(hours[1]["risk"]["wind_risk"], "high")
        self.assertEqual(hours[1]["risk"]["wind_risk_with_load"], "severe")
        # Wind 60 mph -> No Travel for any load.
        self.assertEqual(hours[2]["risk"]["risk_level"], "no_travel")
        self.assertEqual(hours[2]["risk"]["load_rule_applied"], "wind_55_plus_any_load")
        # Incomplete forecast (wind missing) -> unavailable and fail-safe No Travel.
        self.assertEqual(hours[4]["weather_status"], "unavailable")
        self.assertIsNone(hours[4]["weather"])
        self.assertEqual(hours[4]["risk"]["risk_level"], "no_travel")
        self.assertEqual(hours[4]["risk"]["risk_basis"], ["missing_weather"])
        self.assertEqual(hours[4]["forecast_time"], to_iso_utc(self.departure + timedelta(hours=4)))

    def test_selected_hour_forecast_snapshot_and_summary(self):
        payload = HeatmapService.get_forecast(self.trip, 1)
        self.assertEqual(payload["selection"]["hour_offset"], 1)
        self.assertEqual(payload["selection"]["target_time"], to_iso_utc(self.departure + timedelta(hours=1)))
        self.assertEqual(payload["selection"]["available_cells"], 12)
        self.assertEqual(payload["selection"]["unavailable_cells"], 0)
        self.assertEqual(payload["risk_summary"]["cells_by_risk_level"]["severe"], 12)
        self.assertEqual(payload["risk_summary"]["cells_by_risk_level"]["low"], 0)
        self.assertEqual(len(payload["cells"]), 12)
        cell = payload["cells"][0]
        self.assertEqual(cell["hour_offset"], 1)
        self.assertEqual(cell["forecast_time"], to_iso_utc(self.departure + timedelta(hours=1)))
        self.assertEqual(cell["weather_status"], "available")
        self.assertEqual(cell["weather"]["wind_speed_mph"], 40.0)
        self.assertEqual(cell["risk"]["risk_level"], "severe")
        self.assertEqual(cell["risk"]["risk_score"], 3)
        self.assertIn("cell_id", cell)
        self.assertIn("latitude", cell)
        self.assertIn("longitude", cell)

        # get_heatmap with hour_offset returns the same snapshot shape.
        selected_heatmap = HeatmapService.get_heatmap(self.trip, 1)
        self.assertEqual(selected_heatmap["selection"]["hour_offset"], 1)
        self.assertEqual(selected_heatmap["risk_summary"]["cells_by_risk_level"]["severe"], 12)
        self.assertNotIn("hours", selected_heatmap["cells"][0])

    def test_no_travel_hour_summary(self):
        payload = HeatmapService.get_forecast(self.trip, 2)
        self.assertEqual(payload["risk_summary"]["cells_by_risk_level"]["no_travel"], 12)
        cell = payload["cells"][0]
        self.assertEqual(cell["risk"]["base_risk_level"], "no_travel")
        self.assertEqual(cell["risk"]["risk_level"], "no_travel")
        self.assertEqual(cell["risk"]["risk_score"], 4)

    def test_unavailable_hour_forced_to_no_travel(self):
        payload = HeatmapService.get_forecast(self.trip, 4)
        self.assertEqual(payload["selection"]["available_cells"], 0)
        self.assertEqual(payload["selection"]["unavailable_cells"], 12)
        self.assertEqual(payload["risk_summary"]["cells_by_risk_level"]["no_travel"], 12)
        cell = payload["cells"][0]
        self.assertEqual(cell["weather_status"], "unavailable")
        self.assertIsNone(cell["weather"])
        self.assertEqual(cell["risk"]["risk_basis"], ["missing_weather"])

    def test_classification_uses_trip_load_without_refetching_weather(self):
        calls_before = len(self.provider.calls)
        self.trip.load_weight_lbs = Decimal("30000")  # exactly 30,000: no heavy-load override
        self.trip.save(update_fields=["load_weight_lbs"])

        hour_one = HeatmapService.get_forecast(self.trip, 1)["cells"][0]["risk"]
        self.assertEqual(hour_one["base_risk_level"], "high")
        self.assertEqual(hour_one["risk_level"], "high")
        self.assertIsNone(hour_one["load_rule_applied"])

        hour_two = HeatmapService.get_forecast(self.trip, 2)["cells"][0]["risk"]
        self.assertEqual(hour_two["risk_level"], "no_travel")  # >= 55 mph any load

        self.assertEqual(len(self.provider.calls), calls_before)

    def test_missing_hour_entry_is_treated_as_unavailable(self):
        cell = self.trip.corridor_cells.order_by("cell_index").first()
        cell.hours = [entry for entry in cell.hours if entry["hour_offset"] != 5]
        cell.save(update_fields=["hours"])

        payload = HeatmapService.get_forecast(self.trip, 5)
        self.assertEqual(payload["selection"]["available_cells"], 11)
        self.assertEqual(payload["selection"]["unavailable_cells"], 1)
        selected = next(item for item in payload["cells"] if item["cell_key"] == cell.cell_key)
        self.assertEqual(selected["weather_status"], "unavailable")
        self.assertIsNone(selected["forecast_time"])
        self.assertEqual(selected["risk"]["risk_level"], "no_travel")
        self.assertEqual(selected["risk"]["risk_basis"], ["missing_weather"])

    def test_lazy_build_when_corridor_cells_are_absent(self):
        self.trip.corridor_cells.all().delete()
        self.assertEqual(CorridorCell.objects.filter(trip=self.trip).count(), 0)
        payload = HeatmapService.get_forecast(self.trip, 0)
        self.assertEqual(payload["cell_count"], 12)
        self.assertEqual(CorridorCell.objects.filter(trip=self.trip).count(), 12)
        self.assertEqual(payload["cells"][0]["risk"]["risk_level"], "low")

    def test_heatmap_for_trip_without_routes(self):
        empty_trip = make_trip(self.departure)
        payload = HeatmapService.get_heatmap(empty_trip)
        self.assertEqual(payload["cells"], [])
        self.assertEqual(payload["cell_count"], 0)
        self.assertIsNone(payload["selection"])
        snapshot = HeatmapService.get_forecast(empty_trip, 0)
        self.assertEqual(snapshot["cells"], [])
        self.assertEqual(snapshot["risk_summary"]["cells_by_risk_level"]["no_travel"], 0)


class HourOffsetParsingTests(SimpleTestCase):
    def test_valid_offsets(self):
        self.assertIsNone(HeatmapService.parse_hour_offset(None, required=False))
        self.assertIsNone(HeatmapService.parse_hour_offset("", required=False))
        self.assertEqual(HeatmapService.parse_hour_offset("0", required=False), 0)
        self.assertEqual(HeatmapService.parse_hour_offset("48", required=True), 48)
        self.assertEqual(HeatmapService.parse_hour_offset(" 10 ", required=True), 10)

    def test_invalid_offsets(self):
        for raw in ("-1", "49", "abc", "1.5"):
            with self.subTest(raw=raw):
                with self.assertRaises(RequestValidationError) as context:
                    HeatmapService.parse_hour_offset(raw, required=False)
                self.assertIn("hour_offset", context.exception.details)
        with self.assertRaises(RequestValidationError):
            HeatmapService.parse_hour_offset(None, required=True)
