"""End-to-end API tests for trip analysis, persistence, retrieval and heatmaps.

All external providers are replaced with deterministic in-memory fakes; no
network calls are made.  Coordinates, geometry and durations are chosen so the
expected checkpoint risk miles can be derived by hand (see comments below).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.core.exceptions import (
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from apps.core.geo import GeoPoint
from apps.core.time_utils import floor_to_hour, utcnow
from apps.routing.services.providers.base import (
    LocationCandidate,
    RouteAlternative,
    RoutingResult,
)
from apps.trips.methodology import ASSUMPTIONS, METHODOLOGY_VERSION
from apps.trips.models import (
    Checkpoint,
    CorridorCell,
    Route,
    RouteRiskSummary,
    Trip,
)
from apps.weather.models import WeatherObservation
from apps.weather.tests.fakes import FakeWeatherProvider, pleasant_weather

UTC = timezone.utc

# A straight north-south line from lat 32 to lat 33 at lon -97 (~69.09 geometry
# miles).  Providers report scaled driving distances (100 / 80 / 90 miles) so
# checkpoint latitudes depend only on the fraction distance / total_distance.
ORIGIN_COORD = (32.0, -97.0)
DESTINATION_COORD = (33.0, -97.0)
VERTICAL_GEOMETRY = [[-97.0, 32.0], [-97.0, 33.0]]

LOW = "low"
MODERATE = "moderate"
HIGH = "high"
SEVERE = "severe"
NO_TRAVEL = "no_travel"


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def default_routes() -> list[RouteAlternative]:
    """Route 1 primary (100 mi, fastest), Route 2 safe-but-slow (80 mi),
    Route 3 (90 mi).  Returned in provider preference order."""
    specs = [
        ("primary", 0, 100.0, 3600.0),
        ("east-alt", 1, 80.0, 10000.0),
        ("west-alt", 2, 90.0, 4200.0),
    ]
    return [
        RouteAlternative(
            provider_route_id=provider_id,
            alternative_index=index,
            geometry=[list(point) for point in VERTICAL_GEOMETRY],
            distance_miles=distance,
            duration_seconds=duration,
            provider_summary={
                "distance_meters": round(distance * 1609.344, 1),
                "duration_seconds": duration,
            },
        )
        for provider_id, index, distance, duration in specs
    ]


class FakeRoutingProvider:
    name = "fake_routing"

    def __init__(self, routes=None, *, limitations=None, error=None):
        self.routes = list(routes) if routes is not None else default_routes()
        self.limitations = list(limitations or [])
        self.error = error
        self.calls: list[dict] = []

    def get_routes(self, origin, destination, *, request_alternatives=3):
        self.calls.append(
            {
                "origin": origin,
                "destination": destination,
                "request_alternatives": request_alternatives,
            }
        )
        if self.error is not None:
            raise self.error
        return RoutingResult(
            provider="fake_routing",
            routes=list(self.routes),
            alternatives_requested=request_alternatives,
            alternatives_returned=len(self.routes),
            limitations=list(self.limitations),
        )


class FakeGeocodingProvider:
    name = "fake_geocoder"

    def __init__(self, results=None):
        self.results = dict(results or {})
        self.calls: list[dict] = []

    def search(self, query, *, limit=1):
        self.calls.append({"query": query, "limit": limit})
        outcome = self.results.get(query.lower(), [])
        if isinstance(outcome, Exception):
            raise outcome
        return list(outcome)[:limit]


class TripApiTestMixin:
    """Shared fixtures: fake providers, predictable weather and payload helpers."""

    def setUp(self):
        super().setUp()
        # DRF's APIClient handles ``format="json"`` (the Django test client
        # would encode the nested location dictionaries as multipart form data).
        self.client = APIClient()
        cache.clear()
        self.departure = floor_to_hour(utcnow()) + timedelta(hours=2)
        self.weather_for = self.band_weather
        self.weather_provider = FakeWeatherProvider(
            lambda point, hour: self.weather_for(point, hour)
        )
        self.router = FakeRoutingProvider()
        self.geocoder = FakeGeocodingProvider(
            results={
                "dallas, tx": [LocationCandidate("Dallas, Texas, United States", 32.7767, -96.7970)],
                "austin, tx": [LocationCandidate("Austin, Texas, United States", 30.2672, -97.7431)],
            }
        )
        self._patches = [
            patch(
                "apps.routing.services.providers.registry.get_routing_provider",
                return_value=self.router,
            ),
            patch(
                "apps.routing.services.providers.registry.get_geocoding_provider",
                return_value=self.geocoder,
            ),
            patch(
                "apps.weather.services.weather_service.get_weather_provider",
                return_value=self.weather_provider,
            ),
        ]
        for patcher in self._patches:
            patcher.start()
            self.addCleanup(patcher.stop)

    # -- weather generators -------------------------------------------------

    def band_weather(self, point, hour):
        """Time-invariant weather by latitude band (no load rules at 20,000 lb).

        lat < 32.1          -> Low wind 10 mph (origin, destination, low end)
        32.1 <= lat < 32.45 -> High wind 36 mph
        32.45 <= lat < 32.9 -> Severe wind 46 mph
        lat >= 32.9         -> Low wind 10 mph (destination)
        """
        lat = point.latitude
        if 32.1 <= lat < 32.45:
            return pleasant_weather(hour, wind=36.0)
        if 32.45 <= lat < 32.9:
            return pleasant_weather(hour, wind=46.0)
        return pleasant_weather(hour, wind=10.0)

    # -- payload / request helpers -----------------------------------------

    def payload(self, **overrides) -> dict:
        data = {
            "origin": {"latitude": ORIGIN_COORD[0], "longitude": ORIGIN_COORD[1]},
            "destination": {"latitude": DESTINATION_COORD[0], "longitude": DESTINATION_COORD[1]},
            "departure_time": self.departure.isoformat(),
            "load_weight_lbs": 20000,
        }
        data.update(overrides)
        return data

    def post_trip(self, **overrides):
        return self.client.post("/api/v1/trips/", self.payload(**overrides), format="json")

    def create_trip(self, **overrides) -> dict:
        response = self.post_trip(**overrides)
        assert response.status_code == 201, response.content.decode()
        return response.json()


@override_settings(BUILD_HEATMAP_ON_TRIP_CREATE=False)
class TripAnalysisApiTests(TripApiTestMixin, TestCase):
    """POST /api/v1/trips/ with three routes and controlled weather."""

    def test_create_trip_returns_full_analysis_and_persists_models(self):
        response = self.post_trip()
        self.assertEqual(response.status_code, 201, response.content.decode())
        data = response.json()

        # --- trip-level fields -------------------------------------------------
        self.assertEqual(data["status"], "completed")
        self.assertEqual(data["origin"]["label"], "32.00000, -97.00000")
        self.assertEqual(data["origin"]["latitude"], 32.0)
        self.assertEqual(data["origin"]["longitude"], -97.0)
        self.assertFalse(data["origin"]["geocoded"])
        self.assertEqual(data["destination"]["label"], "33.00000, -97.00000")
        self.assertEqual(data["destination"]["latitude"], 33.0)
        self.assertEqual(data["destination"]["longitude"], -97.0)
        self.assertEqual(parse_iso(data["departure_time"]), self.departure)
        self.assertEqual(data["load_weight_lbs"], 20000.0)
        self.assertEqual(data["checkpoint_interval_miles"], 25)
        self.assertEqual(data["route_count"], 3)
        self.assertEqual(data["methodology_version"], METHODOLOGY_VERSION)
        self.assertEqual(data["assumptions"], ASSUMPTIONS)
        self.assertEqual([item["id"] for item in data["assumptions"]], ["A1", "A2", "A3", "A4", "A5", "A6"])
        self.assertEqual(
            data["providers"],
            {
                "routing": "fake_routing",
                "routing_profile": None,
                "geocoding": "photon",
                "weather": "open_meteo",
            },
        )

        # Routing was asked for 3 alternatives from the resolved coordinates.
        self.assertEqual(len(self.router.calls), 1)
        call = self.router.calls[0]
        self.assertEqual(call["request_alternatives"], 3)
        self.assertEqual((call["origin"].latitude, call["origin"].longitude), ORIGIN_COORD)
        self.assertEqual((call["destination"].latitude, call["destination"].longitude), DESTINATION_COORD)

        # --- routes and checkpoints -------------------------------------------
        self.assertEqual(len(data["routes"]), 3)
        self.assertEqual([route["alternative_index"] for route in data["routes"]], [0, 1, 2])
        self.assertEqual([route["label"] for route in data["routes"]], ["Route 1", "Route 2", "Route 3"])
        self.assertEqual(
            [route["provider_route_id"] for route in data["routes"]],
            ["primary", "east-alt", "west-alt"],
        )
        self.assertEqual([route["rank"] for route in data["routes"]], [3, 1, 2])
        self.assertEqual([route["is_recommended"] for route in data["routes"]], [False, True, False])
        self.assertEqual([route["has_no_travel_conditions"] for route in data["routes"]], [False] * 3)

        route_a, route_b, route_c = data["routes"]
        self.assertEqual(
            [route["duration_minutes"] for route in data["routes"]],
            [60.0, round(10000 / 60.0, 2), 70.0],
        )
        for route, distance, duration in (
            (route_a, 100.0, 3600.0),
            (route_b, 80.0, 10000.0),
            (route_c, 90.0, 4200.0),
        ):
            self.assertEqual(route["distance_miles"], distance)
            self.assertEqual(route["duration_seconds"], duration)
            self.assertEqual(route["geometry"], {"type": "LineString", "coordinates": VERTICAL_GEOMETRY})
            self.assertTrue(route["encoded_polyline"])
            self.assertEqual(
                route["bounds"],
                {"min_latitude": 32.0, "min_longitude": -97.0, "max_latitude": 33.0, "max_longitude": -97.0},
            )
            self.assertEqual(route["provider_summary"]["duration_seconds"], duration)
            self.assertEqual(parse_iso(route["eta"]), self.departure + timedelta(seconds=duration))

        # Route 1 (100 mi): checkpoints 0/25/50/75/100 -> lat 32.00/32.25/32.50/32.75/33.00.
        # Voronoi weights [12.5, 25, 25, 25, 12.5]:
        # low = 12.5 + 12.5 = 25, high = 25 (lat 32.25), severe = 50 (lat 32.50 & 32.75).
        checkpoints_a = route_a["checkpoints"]
        self.assertEqual([cp["sequence"] for cp in checkpoints_a], [0, 1, 2, 3, 4])
        self.assertEqual([cp["distance_from_origin_miles"] for cp in checkpoints_a], [0.0, 25.0, 50.0, 75.0, 100.0])
        self.assertEqual([cp["segment_length_miles"] for cp in checkpoints_a], [12.5, 25.0, 25.0, 25.0, 12.5])
        self.assertEqual([cp["latitude"] for cp in checkpoints_a], [32.0, 32.25, 32.5, 32.75, 33.0])
        self.assertEqual([cp["longitude"] for cp in checkpoints_a], [-97.0] * 5)
        self.assertEqual([cp["is_destination"] for cp in checkpoints_a], [False, False, False, False, True])
        self.assertEqual(
            [parse_iso(cp["estimated_arrival_time"]) for cp in checkpoints_a],
            [self.departure + timedelta(seconds=seconds) for seconds in (0, 900, 1800, 2700, 3600)],
        )
        self.assertEqual(
            [cp["weather"]["wind_speed_mph"] for cp in checkpoints_a],
            [10.0, 36.0, 46.0, 46.0, 10.0],
        )
        self.assertEqual([cp["risk"]["risk_level"] for cp in checkpoints_a], [LOW, HIGH, SEVERE, SEVERE, LOW])
        self.assertEqual(
            [cp["risk"]["base_risk_level"] for cp in checkpoints_a], [LOW, HIGH, SEVERE, SEVERE, LOW]
        )
        self.assertEqual([cp["risk"]["risk_score"] for cp in checkpoints_a], [0, 2, 3, 3, 0])
        self.assertEqual(
            [cp["risk"]["wind_risk"] for cp in checkpoints_a], [LOW, HIGH, SEVERE, SEVERE, LOW]
        )
        self.assertEqual(
            [cp["risk"]["wind_risk_with_load"] for cp in checkpoints_a],
            [LOW, HIGH, SEVERE, SEVERE, LOW],
        )
        self.assertEqual([cp["risk"]["rain_risk"] for cp in checkpoints_a], [LOW] * 5)
        self.assertEqual([cp["risk"]["snow_risk"] for cp in checkpoints_a], [LOW] * 5)
        self.assertTrue(all(cp["risk"]["load_rule_applied"] in ("", None) for cp in checkpoints_a))
        self.assertEqual(checkpoints_a[2]["risk"]["risk_basis"], ["wind"])
        self.assertEqual(checkpoints_a[2]["risk"]["base_risk_basis"], ["wind"])
        self.assertTrue(all(cp["weather"]["status"] == "available" for cp in checkpoints_a))
        self.assertTrue(all(cp["weather"]["available"] for cp in checkpoints_a))
        self.assertTrue(all(cp["weather"]["forecast_time"] for cp in checkpoints_a))
        self.assertTrue(all(cp["weather"]["rain_inches_per_hour"] == 0.0 for cp in checkpoints_a))
        self.assertTrue(all(cp["weather"]["snow_inches_per_hour"] == 0.0 for cp in checkpoints_a))
        self.assertTrue(all(cp["weather"]["weather_code"] == 0 for cp in checkpoints_a))

        # Route 2 (80 mi, safe but slow): d = [0, 25, 50, 75, 80],
        # weights [12.5, 25, 25, 15, 2.5].  lats 32.0 (low), 32.3125 (high),
        # 32.625 (severe), 32.9375 (low, >= 32.9), 33.0 (low).
        checkpoints_b = route_b["checkpoints"]
        self.assertEqual(
            [cp["distance_from_origin_miles"] for cp in checkpoints_b], [0.0, 25.0, 50.0, 75.0, 80.0]
        )
        self.assertEqual([cp["segment_length_miles"] for cp in checkpoints_b], [12.5, 25.0, 25.0, 15.0, 2.5])
        self.assertEqual([cp["risk"]["risk_level"] for cp in checkpoints_b], [LOW, HIGH, SEVERE, LOW, LOW])
        # Destination is still the only checkpoint flagged as destination.
        self.assertEqual([cp["is_destination"] for cp in checkpoints_b], [False, False, False, False, True])

        # Route 3 (90 mi): d = [0, 25, 50, 75, 90], weights [12.5, 25, 25, 20, 7.5].
        # lats 32.0 (low), 32.2778 (high), 32.5556 (severe), 32.8333 (severe), 33.0 (low).
        checkpoints_c = route_c["checkpoints"]
        self.assertEqual(
            [cp["distance_from_origin_miles"] for cp in checkpoints_c], [0.0, 25.0, 50.0, 75.0, 90.0]
        )
        self.assertEqual([cp["segment_length_miles"] for cp in checkpoints_c], [12.5, 25.0, 25.0, 20.0, 7.5])
        self.assertEqual([cp["risk"]["risk_level"] for cp in checkpoints_c], [LOW, HIGH, SEVERE, SEVERE, LOW])

        # --- route risk summaries ---------------------------------------------
        summary_a, summary_b, summary_c = (
            route["risk_summary"] for route in (route_a, route_b, route_c)
        )
        expected = [
            (summary_a, 100.0, 5, {LOW: 25.0, MODERATE: 0.0, HIGH: 25.0, SEVERE: 50.0, NO_TRAVEL: 0.0}, 2.0, 100.0),
            (summary_b, 80.0, 5, {LOW: 30.0, MODERATE: 0.0, HIGH: 25.0, SEVERE: 25.0, NO_TRAVEL: 0.0}, 1.5625, 80.0),
            (summary_c, 90.0, 5, {LOW: 20.0, MODERATE: 0.0, HIGH: 25.0, SEVERE: 45.0, NO_TRAVEL: 0.0}, 2.0556, 90.0),
        ]
        for summary, distance, checkpoint_count, risk_miles, average, represented in expected:
            self.assertEqual(summary["risk_miles"], risk_miles)
            self.assertEqual(summary["total_checkpoints"], checkpoint_count)
            self.assertEqual(summary["average_risk_score"], average)
            self.assertEqual(summary["max_risk_level"], SEVERE)
            self.assertEqual(summary["max_risk_score"], 3)
            self.assertEqual(summary["total_distance_miles"], distance)
            self.assertEqual(summary["total_represented_miles"], represented)
            self.assertTrue(summary["weather_data_complete"])
            self.assertEqual(summary["missing_weather_checkpoints"], 0)
            self.assertEqual(summary["load_rule_adjusted_checkpoints"], 0)
            self.assertEqual(
                sum(summary["risk_miles"].values()), distance, msg="risk miles must sum to route distance"
            )
            counts = summary["checkpoint_counts"]
            self.assertEqual(sum(counts.values()), checkpoint_count)
        self.assertEqual(summary_a["checkpoint_counts"], {LOW: 2, MODERATE: 0, HIGH: 1, SEVERE: 2, NO_TRAVEL: 0})
        self.assertEqual(summary_b["checkpoint_counts"], {LOW: 3, MODERATE: 0, HIGH: 1, SEVERE: 1, NO_TRAVEL: 0})
        self.assertEqual(summary_b["duration_minutes"], round(10000 / 60.0, 2))
        self.assertEqual(summary_a["duration_minutes"], 60.0)
        self.assertEqual(summary_a["duration_seconds"], 3600.0)

        # --- recommendation ----------------------------------------------------
        recommendation = data["recommendation"]
        self.assertEqual(recommendation["status"], "recommended")
        self.assertTrue(recommendation["available"])
        self.assertEqual(recommendation["recommended_route_id"], route_b["id"])
        self.assertEqual(recommendation["recommended_route_label"], "Route 2")
        self.assertEqual(recommendation["decided_by"], "severe_miles")
        self.assertIn("fewest Severe-risk miles", recommendation["reason"])
        self.assertEqual(recommendation["no_travel_route_ids"], [])
        self.assertFalse(recommendation["all_routes_have_no_travel"])
        self.assertEqual(len(recommendation["criteria"]), 4)
        self.assertEqual(
            [(item["route_id"], item["rank"], item["is_recommended"]) for item in recommendation["rankings"]],
            [(route_b["id"], 1, True), (route_c["id"], 2, False), (route_a["id"], 3, False)],
        )
        comparisons = {item["route_id"]: item for item in recommendation["comparisons"]}
        self.assertEqual(len(comparisons), 3)
        self.assertIsNone(comparisons[route_b["id"]]["delta_vs_recommended"])
        self.assertEqual(comparisons[route_b["id"]]["comparison_summary"], "Recommended route.")
        self.assertEqual(comparisons[route_a["id"]]["delta_vs_recommended"]["severe_miles"], 25.0)
        self.assertEqual(comparisons[route_c["id"]]["delta_vs_recommended"]["severe_miles"], 20.0)
        # Both alternatives are faster than the recommended safe route; travel
        # time is reported in comparisons but never outweighs safety criteria.
        self.assertLess(comparisons[route_a["id"]]["delta_vs_recommended"]["duration_minutes"], 0)
        self.assertLess(comparisons[route_c["id"]]["delta_vs_recommended"]["duration_minutes"], 0)
        self.assertEqual(comparisons[route_a["id"]]["delta_vs_recommended"]["duration_minutes"], -106.67)
        self.assertEqual(comparisons[route_c["id"]]["delta_vs_recommended"]["duration_minutes"], -96.67)

        # --- analysis metadata -------------------------------------------------
        metadata = data["analysis_metadata"]
        self.assertEqual(metadata["methodology_version"], METHODOLOGY_VERSION)
        self.assertEqual(metadata["alternatives_requested"], 3)
        self.assertEqual(metadata["alternatives_returned"], 3)
        self.assertEqual(metadata["provider_limitations"], [])
        self.assertEqual(metadata["total_checkpoints"], 15)
        self.assertEqual(
            metadata["checkpoint_counts_by_route"],
            {route_a["id"]: 5, route_b["id"]: 5, route_c["id"]: 5},
        )
        self.assertEqual(
            metadata["weather"],
            {
                "provider": "open_meteo",
                "forecast_horizon_days": 16,
                "checkpoints_with_missing_weather": 0,
                "load_rule_adjusted_checkpoints": 0,
            },
        )
        # Eager heatmap build is disabled in this test class.
        self.assertEqual(metadata["heatmap"], {"status": "pending"})

        # --- persistence -------------------------------------------------------
        self.assertEqual(Trip.objects.count(), 1)
        self.assertEqual(Route.objects.count(), 3)
        self.assertEqual(Checkpoint.objects.count(), 15)
        self.assertEqual(RouteRiskSummary.objects.count(), 3)
        self.assertEqual(CorridorCell.objects.count(), 0)
        self.assertGreaterEqual(WeatherObservation.objects.count(), 9)

        trip = Trip.objects.select_related("recommended_route").get(public_id=data["id"])
        self.assertEqual(trip.status, Trip.Status.COMPLETED)
        self.assertEqual(str(trip.recommended_route.public_id), route_b["id"])
        self.assertEqual(trip.recommendation_status, "recommended")
        self.assertEqual(trip.recommendation_decided_by, "severe_miles")
        self.assertEqual(trip.load_weight_lbs, 20000)
        self.assertEqual(trip.checkpoint_interval_miles, 25)
        self.assertEqual(trip.origin_label, "32.00000, -97.00000")
        self.assertEqual(trip.origin_query, "")
        self.assertFalse(trip.origin_geocoded)
        self.assertEqual(trip.departure_time, self.departure)

        # Route-level flags persisted consistently with the response.
        stored_routes = {r.provider_route_id: r for r in trip.routes.select_related("risk_summary")}
        self.assertEqual(stored_routes["primary"].rank, 3)
        self.assertEqual(stored_routes["east-alt"].rank, 1)
        self.assertTrue(stored_routes["east-alt"].is_recommended)
        self.assertFalse(stored_routes["primary"].is_recommended)
        self.assertFalse(stored_routes["east-alt"].has_no_travel_conditions)
        self.assertEqual(stored_routes["east-alt"].geometry, {"type": "LineString", "coordinates": VERTICAL_GEOMETRY})
        self.assertEqual(stored_routes["east-alt"].risk_summary.total_represented_miles, 80.0)

        # Checkpoints are ordered, unique in sequence/distance, have timestamps,
        # and reference persisted weather observations.
        stored_checkpoints = list(
            stored_routes["primary"].checkpoints.select_related("weather").order_by("sequence")
        )
        self.assertEqual([cp.sequence for cp in stored_checkpoints], [0, 1, 2, 3, 4])
        self.assertEqual(
            len({cp.distance_from_origin_miles for cp in stored_checkpoints}), 5
        )
        self.assertEqual([cp.is_destination for cp in stored_checkpoints].count(True), 1)
        for cp in stored_checkpoints:
            self.assertIsNotNone(cp.created_at)
            self.assertIsNotNone(cp.updated_at)
            self.assertIsNotNone(cp.weather_id)
            self.assertEqual(cp.weather_status, "available")
            self.assertEqual(cp.weather_id, cp.weather.pk)

    def test_timezone_aware_departure_offset_is_normalized_to_utc(self):
        offset_tz = timezone(timedelta(hours=2))
        local_departure = self.departure.astimezone(offset_tz)
        data = self.create_trip(departure_time=local_departure.isoformat())
        self.assertEqual(parse_iso(data["departure_time"]), self.departure)
        self.assertEqual(data["departure_time"], self.departure.isoformat().replace("+00:00", "Z"))
        trip = Trip.objects.get(public_id=data["id"])
        self.assertEqual(trip.departure_time, self.departure)

    def test_checkpoint_intervals_10_and_50_change_checkpoint_plans(self):
        data_50 = self.create_trip(checkpoint_interval_miles=50)
        self.assertEqual(data_50["checkpoint_interval_miles"], 50)
        counts_50 = {r["provider_route_id"]: len(r["checkpoints"]) for r in data_50["routes"]}
        self.assertEqual(counts_50, {"primary": 3, "east-alt": 3, "west-alt": 3})
        primary_50 = data_50["routes"][0]["checkpoints"]
        self.assertEqual([cp["distance_from_origin_miles"] for cp in primary_50], [0.0, 50.0, 100.0])
        self.assertEqual([cp["segment_length_miles"] for cp in primary_50], [25.0, 50.0, 25.0])
        self.assertTrue(primary_50[-1]["is_destination"])
        self.assertEqual(data_50["analysis_metadata"]["total_checkpoints"], 9)
        self.assertEqual(
            data_50["routes"][0]["risk_summary"]["checkpoint_counts"],
            {LOW: 2, MODERATE: 0, HIGH: 0, SEVERE: 1, NO_TRAVEL: 0},
        )

        data_10 = self.create_trip(checkpoint_interval_miles=10)
        self.assertEqual(data_10["checkpoint_interval_miles"], 10)
        counts_10 = {r["provider_route_id"]: len(r["checkpoints"]) for r in data_10["routes"]}
        # 100 mi -> 0,10,...,90,100 (11); 80 mi -> 0,10,...,70,80 (9); 90 mi -> 0..90 (10).
        self.assertEqual(counts_10, {"primary": 11, "east-alt": 9, "west-alt": 10})
        self.assertEqual(data_10["analysis_metadata"]["total_checkpoints"], 30)
        primary_10 = data_10["routes"][0]["checkpoints"]
        self.assertEqual(
            [cp["distance_from_origin_miles"] for cp in primary_10],
            [float(distance) for distance in range(0, 101, 10)],
        )
        self.assertEqual([cp["is_destination"] for cp in primary_10].count(True), 1)
        self.assertTrue(primary_10[-1]["is_destination"])
        for route in data_10["routes"]:
            summary = route["risk_summary"]
            self.assertAlmostEqual(sum(summary["risk_miles"].values()), route["distance_miles"], places=2)

    def test_geocoding_and_caching_for_address_inputs(self):
        data = self.create_trip(origin="Dallas, TX", destination="Austin, TX")
        self.assertTrue(data["origin"]["geocoded"])
        self.assertEqual(data["origin"]["query"], "Dallas, TX")
        self.assertEqual(data["origin"]["label"], "Dallas, Texas, United States")
        self.assertEqual((data["origin"]["latitude"], data["origin"]["longitude"]), (32.7767, -96.797))
        self.assertTrue(data["destination"]["geocoded"])
        self.assertEqual(data["destination"]["query"], "Austin, TX")
        self.assertEqual((data["destination"]["latitude"], data["destination"]["longitude"]), (30.2672, -97.7431))
        self.assertEqual([call["query"] for call in self.geocoder.calls], ["Dallas, TX", "Austin, TX"])
        # Routing received the geocoded coordinates.
        routing_call = self.router.calls[0]
        self.assertEqual(
            (routing_call["origin"].latitude, routing_call["origin"].longitude), (32.7767, -96.797)
        )
        self.assertEqual(
            (routing_call["destination"].latitude, routing_call["destination"].longitude),
            (30.2672, -97.7431),
        )
        trip = Trip.objects.get(public_id=data["id"])
        self.assertTrue(trip.origin_geocoded)
        self.assertEqual(trip.origin_query, "Dallas, TX")
        self.assertTrue(trip.destination_geocoded)

        # Repeated identical locations are served from the geocoding cache.
        self.create_trip(origin="Dallas, TX", destination="Austin, TX")
        self.assertEqual(len(self.geocoder.calls), 2)
        self.assertEqual(len(self.router.calls), 2)  # routing itself is not cached

    def test_unknown_location_returns_validation_error_and_persists_nothing(self):
        response = self.post_trip(origin="Nowhereville", destination="Austin, TX")
        self.assertEqual(response.status_code, 400)
        body = response.json()["error"]
        self.assertEqual(body["code"], "validation_error")
        self.assertEqual(body["message"], "Request validation failed.")
        self.assertIn("origin", body["details"])
        self.assertIn("Nowhereville", body["details"]["origin"][0])
        self.assertEqual(Trip.objects.count(), 0)
        self.assertEqual(self.router.calls, [])
        self.assertEqual(self.weather_provider.calls, [])

    def test_provider_failures_map_to_status_codes_and_persist_nothing(self):
        cases = [
            (ProviderTimeoutError("fake_routing"), 504, "provider_timeout", "fake_routing"),
            (ProviderUnavailableError("fake_routing"), 503, "provider_unavailable", "fake_routing"),
            (ProviderResponseError("fake_routing", "upstream boom"), 502, "provider_error", "upstream boom"),
        ]
        for exception, expected_status, expected_code, message_fragment in cases:
            with self.subTest(exception=type(exception).__name__):
                self.router.error = exception
                response = self.post_trip()
                self.assertEqual(response.status_code, expected_status)
                error = response.json()["error"]
                self.assertEqual(error["code"], expected_code)
                self.assertIn(message_fragment, error["message"])
                self.assertEqual(error["details"]["provider"], "fake_routing")
                self.assertEqual(Trip.objects.count(), 0)
        self.router.error = None

    def test_weather_rate_limit_and_timeout_return_envelopes_and_persist_nothing(self):
        def raise_error(exc):
            def _generator(point, hour):
                raise exc

            return _generator

        rate_limit = ProviderRateLimitError("fake_weather", retry_after=12)
        self.weather_for = raise_error(rate_limit)
        response = self.post_trip()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"]["code"], "provider_rate_limit")
        self.assertEqual(response.json()["error"]["details"]["provider"], "fake_weather")
        self.assertEqual(response["Retry-After"], "12")
        self.assertEqual(Trip.objects.count(), 0)

        self.weather_for = raise_error(ProviderTimeoutError("fake_weather"))
        response = self.post_trip()
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()["error"]["code"], "provider_timeout")
        self.assertEqual(Trip.objects.count(), 0)
        # No partial artifacts survived the failed analyses.
        self.assertEqual(Route.objects.count(), 0)
        self.assertEqual(Checkpoint.objects.count(), 0)
        self.assertEqual(RouteRiskSummary.objects.count(), 0)
        self.assertEqual(WeatherObservation.objects.count(), 0)

    def test_fewer_than_three_routes_reports_provider_limitation_without_duplicating(self):
        self.router.routes = default_routes()[:1]
        self.router.limitations = [
            "The routing provider returned 1 of 3 requested alternative routes; fewer routes are shown rather than duplicating routes."
        ]
        data = self.create_trip()
        self.assertEqual(len(data["routes"]), 1)
        self.assertEqual(data["route_count"], 1)
        self.assertEqual(data["analysis_metadata"]["alternatives_requested"], 3)
        self.assertEqual(data["analysis_metadata"]["alternatives_returned"], 1)
        self.assertEqual(data["analysis_metadata"]["provider_limitations"], self.router.limitations)
        self.assertEqual(data["routes"][0]["label"], "Route 1")
        self.assertEqual(data["recommendation"]["status"], "recommended")
        self.assertEqual(data["recommendation"]["recommended_route_id"], data["routes"][0]["id"])
        self.assertEqual(data["recommendation"]["decided_by"], "only_eligible_route")
        self.assertTrue(data["routes"][0]["is_recommended"])

    def test_route_with_no_travel_conditions_is_not_recommended(self):
        def weather(point, hour):
            if 32.48 <= point.latitude < 32.52:
                # Rain above 1.00 in/hr -> No Travel (load rules never apply to rain).
                return pleasant_weather(hour, wind=10.0, rain=1.2)
            return self.band_weather(point, hour)

        self.weather_for = weather
        data = self.create_trip()
        self.assertEqual(data["status"], "completed")
        route_a, route_b, route_c = data["routes"]
        self.assertTrue(route_a["has_no_travel_conditions"])
        self.assertFalse(route_b["has_no_travel_conditions"])
        self.assertFalse(route_c["has_no_travel_conditions"])
        # Route 1 checkpoint at 50 mi (lat 32.5, weight 25) is No Travel.
        self.assertEqual(route_a["risk_summary"]["risk_miles"][NO_TRAVEL], 25.0)
        self.assertEqual(route_a["risk_summary"]["max_risk_level"], NO_TRAVEL)
        self.assertEqual(route_a["risk_summary"]["max_risk_score"], 4)
        # Scores: low 25 mi (0), high 25 mi (2), no_travel 25 mi (4), severe 25 mi (3).
        self.assertEqual(route_a["risk_summary"]["average_risk_score"], round((25 * 2 + 25 * 4 + 25 * 3) / 100, 4))
        self.assertEqual(route_a["risk_summary"]["average_risk_score"], 2.25)
        self.assertEqual(route_a["checkpoints"][2]["risk"]["risk_level"], NO_TRAVEL)
        self.assertEqual(route_a["checkpoints"][2]["risk"]["base_risk_level"], NO_TRAVEL)
        self.assertEqual(route_a["checkpoints"][2]["risk"]["rain_risk"], NO_TRAVEL)
        self.assertEqual(route_a["checkpoints"][2]["risk"]["wind_risk"], LOW)
        self.assertTrue(route_a["checkpoints"][2]["risk"]["load_rule_applied"] in ("", None))
        self.assertEqual(route_a["checkpoints"][2]["risk"]["risk_basis"], ["rain"])
        self.assertEqual(route_a["checkpoints"][2]["weather"]["rain_inches_per_hour"], 1.2)

        # Safe routes rank above the route with No-Travel conditions.
        self.assertEqual([route["rank"] for route in data["routes"]], [3, 1, 2])
        self.assertEqual([route["is_recommended"] for route in data["routes"]], [False, True, False])

        recommendation = data["recommendation"]
        self.assertEqual(recommendation["status"], "recommended")
        self.assertTrue(recommendation["available"])
        self.assertEqual(recommendation["recommended_route_id"], route_b["id"])
        self.assertEqual(recommendation["decided_by"], "severe_miles")
        self.assertEqual(recommendation["no_travel_route_ids"], [route_a["id"]])
        self.assertFalse(recommendation["all_routes_have_no_travel"])
        self.assertIn("No-Travel conditions", recommendation["reason"])
        self.assertIn("Route 2", recommendation["reason"])
        rankings = {item["route_id"]: item for item in recommendation["rankings"]}
        self.assertEqual(rankings[route_a["id"]]["priority_group"], "contains_no_travel")
        self.assertFalse(rankings[route_a["id"]]["eligible"])
        self.assertTrue(rankings[route_b["id"]]["eligible"])
        comparisons = {item["route_id"]: item for item in recommendation["comparisons"]}
        self.assertIsNone(comparisons[route_a["id"]]["delta_vs_recommended"])
        self.assertTrue(comparisons[route_a["id"]]["has_no_travel_conditions"])
        self.assertIn("not eligible for recommendation", comparisons[route_a["id"]]["comparison_summary"])

    def test_all_routes_with_no_travel_returns_no_safe_route(self):
        def weather(point, hour):
            return pleasant_weather(hour, wind=60.0)  # >= 55 mph -> No Travel any load

        self.weather_for = weather
        data = self.create_trip()
        self.assertEqual(data["status"], "no_safe_route")
        self.assertEqual(len(data["routes"]), 3)
        for route, distance in zip(data["routes"], (100.0, 80.0, 90.0)):
            self.assertTrue(route["has_no_travel_conditions"])
            self.assertFalse(route["is_recommended"])
            summary = route["risk_summary"]
            self.assertEqual(summary["risk_miles"][NO_TRAVEL], distance)
            self.assertEqual(summary["max_risk_level"], NO_TRAVEL)
            self.assertEqual(summary["max_risk_score"], 4)
            self.assertEqual(summary["average_risk_score"], 4.0)
            self.assertEqual(summary["risk_miles"][SEVERE], 0.0)
            self.assertEqual(summary["risk_miles"][HIGH], 0.0)
            for checkpoint in route["checkpoints"]:
                self.assertEqual(checkpoint["risk"]["risk_level"], NO_TRAVEL)
                self.assertEqual(checkpoint["risk"]["base_risk_level"], NO_TRAVEL)
                self.assertEqual(checkpoint["risk"]["risk_score"], 4)
                self.assertEqual(
                    checkpoint["risk"]["load_rule_applied"], "wind_55_plus_any_load"
                )

        recommendation = data["recommendation"]
        self.assertEqual(recommendation["status"], "no_safe_route")
        self.assertFalse(recommendation["available"])
        self.assertIsNone(recommendation["recommended_route_id"])
        self.assertIsNone(recommendation["recommended_route_label"])
        self.assertIsNone(recommendation["decided_by"])
        self.assertTrue(recommendation["all_routes_have_no_travel"])
        self.assertEqual(
            sorted(recommendation["no_travel_route_ids"]), sorted(route["id"] for route in data["routes"])
        )
        self.assertIn("No route is recommended", recommendation["reason"])
        self.assertIn("all 3 alternative routes contain No-Travel conditions", recommendation["reason"])
        self.assertEqual(
            [(item["route_id"], item["is_recommended"]) for item in recommendation["rankings"]],
            [(data["routes"][0]["id"], False), (data["routes"][2]["id"], False), (data["routes"][1]["id"], False)],
        )
        self.assertTrue(all(not item["eligible"] for item in recommendation["rankings"]))
        self.assertTrue(all(item["delta_vs_recommended"] is None for item in recommendation["comparisons"]))
        for comparison in recommendation["comparisons"]:
            self.assertTrue(comparison["has_no_travel_conditions"])
            self.assertEqual(comparison["delta_vs_recommended"], None)

        trip = Trip.objects.select_related("recommended_route").get(public_id=data["id"])
        self.assertEqual(trip.status, Trip.Status.NO_SAFE_ROUTE)
        self.assertIsNone(trip.recommended_route)
        self.assertEqual(trip.recommendation_status, "no_safe_route")
        self.assertEqual(trip.recommendation_decided_by, "")
        self.assertEqual(Route.objects.filter(is_recommended=True).count(), 0)

    def test_missing_weather_is_fail_safe_no_travel_and_never_fabricated(self):
        def weather(point, hour):
            return None

        self.weather_for = weather
        data = self.create_trip()
        self.assertEqual(data["status"], "no_safe_route")
        metadata = data["analysis_metadata"]
        self.assertEqual(metadata["weather"]["checkpoints_with_missing_weather"], 15)
        self.assertEqual(metadata["total_checkpoints"], 15)
        self.assertEqual(WeatherObservation.objects.count(), 0)
        for route, distance, checkpoint_count in zip(data["routes"], (100.0, 80.0, 90.0), (5, 5, 5)):
            summary = route["risk_summary"]
            self.assertFalse(summary["weather_data_complete"])
            self.assertEqual(summary["missing_weather_checkpoints"], checkpoint_count)
            self.assertEqual(summary["risk_miles"][NO_TRAVEL], distance)
            self.assertEqual(summary["max_risk_level"], NO_TRAVEL)
            for checkpoint in route["checkpoints"]:
                weather_payload = checkpoint["weather"]
                self.assertEqual(weather_payload["status"], "unavailable")
                self.assertFalse(weather_payload["available"])
                self.assertIsNone(weather_payload["forecast_time"])
                self.assertIsNone(weather_payload["wind_speed_mph"])
                self.assertIsNone(weather_payload["rain_inches_per_hour"])
                self.assertIsNone(weather_payload["snow_inches_per_hour"])
                self.assertIsNone(weather_payload["weather_code"])
                risk = checkpoint["risk"]
                self.assertEqual(risk["risk_level"], NO_TRAVEL)
                self.assertEqual(risk["base_risk_level"], NO_TRAVEL)
                self.assertEqual(risk["risk_basis"], ["missing_weather"])
                self.assertEqual(risk["base_risk_basis"], ["missing_weather"])
                self.assertIsNone(risk["wind_risk"])
                self.assertIsNone(risk["wind_risk_with_load"])
                self.assertIsNone(risk["rain_risk"])
                self.assertIsNone(risk["snow_risk"])
                self.assertIn(risk["load_rule_applied"], ("", None))
                self.assertEqual(risk["risk_score"], 4)
        self.assertEqual(data["recommendation"]["status"], "no_safe_route")
        self.assertFalse(data["recommendation"]["available"])
        stored = list(Checkpoint.objects.filter(route__trip__public_id=data["id"]))
        self.assertEqual(len(stored), 15)
        self.assertTrue(all(cp.weather_id is None for cp in stored))
        self.assertTrue(all(cp.risk_basis == ["missing_weather"] for cp in stored))

    def test_partially_incomplete_forecast_marks_only_affected_checkpoint_unavailable(self):
        def weather(point, hour):
            if 32.48 <= point.latitude < 32.52:
                return pleasant_weather(hour, wind=None)  # slot present but wind unknown
            return self.band_weather(point, hour)

        self.weather_for = weather
        data = self.create_trip()
        route_a, route_b, route_c = data["routes"]
        self.assertTrue(route_a["has_no_travel_conditions"])
        self.assertFalse(route_b["has_no_travel_conditions"])
        # Affected checkpoint: Route 1 at 50 mi (lat 32.5, weight 25).
        self.assertEqual(route_a["risk_summary"]["missing_weather_checkpoints"], 1)
        self.assertFalse(route_a["risk_summary"]["weather_data_complete"])
        self.assertEqual(route_a["risk_summary"]["risk_miles"][NO_TRAVEL], 25.0)
        self.assertEqual(route_a["risk_summary"]["max_risk_level"], NO_TRAVEL)
        affected = route_a["checkpoints"][2]
        self.assertEqual(affected["weather"]["status"], "unavailable")
        self.assertFalse(affected["weather"]["available"])
        self.assertIsNotNone(affected["weather"]["forecast_time"])
        self.assertIsNone(affected["weather"]["wind_speed_mph"])
        self.assertIsNone(affected["weather"]["rain_inches_per_hour"])
        self.assertIsNone(affected["weather"]["snow_inches_per_hour"])
        self.assertEqual(affected["risk"]["risk_level"], NO_TRAVEL)
        self.assertEqual(affected["risk"]["risk_basis"], ["missing_weather"])
        self.assertEqual(affected["risk"]["risk_score"], 4)
        # Unaffected checkpoints on the same route keep their weather and risk.
        self.assertEqual(route_a["checkpoints"][1]["weather"]["status"], "available")
        self.assertEqual(route_a["checkpoints"][1]["risk"]["risk_level"], HIGH)
        self.assertTrue(route_b["risk_summary"]["weather_data_complete"])
        self.assertEqual(route_b["risk_summary"]["missing_weather_checkpoints"], 0)
        self.assertTrue(route_c["risk_summary"]["weather_data_complete"])
        self.assertEqual(data["analysis_metadata"]["weather"]["checkpoints_with_missing_weather"], 1)

        # The raw provider None was persisted as None (never coerced to 0).
        row = WeatherObservation.objects.get(
            coordinate_key="32.500,-97.000", forecast_time=self.departure
        )
        self.assertIsNone(row.wind_speed_mph)
        self.assertEqual(row.rain_inches_per_hour, 0.0)
        self.assertFalse(row.is_complete)

        # Route 2 remains the only safe recommendation; Route 1 is ineligible.
        recommendation = data["recommendation"]
        self.assertEqual(recommendation["status"], "recommended")
        self.assertEqual(recommendation["recommended_route_id"], route_b["id"])
        self.assertEqual(recommendation["no_travel_route_ids"], [route_a["id"]])

    def test_load_rules_applied_end_to_end_at_exact_and_above_thresholds(self):
        def constant_wind(wind):
            def weather(point, hour):
                return pleasant_weather(hour, wind=wind)

            return weather

        # 40 mph: High base; >40,000 lb -> load-adjusted Severe; exactly 40,000 -> High.
        self.weather_for = constant_wind(40.0)
        heavy = self.create_trip(load_weight_lbs=45000)
        self.assertTrue(all(route["rank"] is not None for route in heavy["routes"]))
        all_checkpoints = [cp for route in heavy["routes"] for cp in route["checkpoints"]]
        self.assertEqual(len(all_checkpoints), 15)
        for cp in all_checkpoints:
            risk = cp["risk"]
            self.assertEqual(risk["wind_risk"], HIGH)
            self.assertEqual(risk["wind_risk_with_load"], SEVERE)
            self.assertEqual(risk["base_risk_level"], HIGH)
            self.assertEqual(risk["risk_level"], SEVERE)
            self.assertEqual(risk["load_rule_applied"], "wind_35_to_44_load_over_40000")
            self.assertEqual(risk["risk_score"], 3)
            self.assertEqual(risk["risk_basis"], ["wind"])
        for route, distance in zip(heavy["routes"], (100.0, 80.0, 90.0)):
            summary = route["risk_summary"]
            self.assertEqual(summary["risk_miles"][SEVERE], distance)
            self.assertEqual(summary["max_risk_level"], SEVERE)
            self.assertEqual(summary["average_risk_score"], 3.0)
            self.assertEqual(summary["load_rule_adjusted_checkpoints"], len(route["checkpoints"]))
        self.assertEqual(heavy["analysis_metadata"]["weather"]["load_rule_adjusted_checkpoints"], 15)
        # Every checkpoint is load-adjusted to Severe, so severe miles equal route
        # distance: the shortest route (Route 2, 80 mi) wins on the first criterion.
        self.assertEqual(heavy["recommendation"]["decided_by"], "severe_miles")
        self.assertEqual(heavy["recommendation"]["recommended_route_id"], heavy["routes"][1]["id"])

        exact = self.create_trip(load_weight_lbs=40000)
        for route in exact["routes"]:
            summary = route["risk_summary"]
            self.assertEqual(summary["risk_miles"][HIGH], route["distance_miles"])
            self.assertEqual(summary["risk_miles"][SEVERE], 0.0)
            self.assertEqual(summary["load_rule_adjusted_checkpoints"], 0)
            for cp in route["checkpoints"]:
                self.assertEqual(cp["risk"]["risk_level"], HIGH)
                self.assertEqual(cp["risk"]["base_risk_level"], HIGH)
                self.assertEqual(cp["risk"]["wind_risk_with_load"], HIGH)
                self.assertTrue(cp["risk"]["load_rule_applied"] in ("", None))
        self.assertEqual(exact["analysis_metadata"]["weather"]["load_rule_adjusted_checkpoints"], 0)


@override_settings(BUILD_HEATMAP_ON_TRIP_CREATE=False)
class TripValidationTests(TripApiTestMixin, TestCase):
    """Serializer-level validation: 400 with field errors and no side effects."""

    def assert_validation_error(self, payload: dict, field: str, fragment: str | None = None):
        response = self.client.post("/api/v1/trips/", payload, format="json")
        self.assertEqual(response.status_code, 400, response.content.decode())
        error = response.json()["error"]
        self.assertEqual(error["code"], "validation_error")
        self.assertEqual(error["message"], "Request validation failed.")
        self.assertIn(field, error["details"])
        if fragment is not None:
            self.assertIn(fragment, " ".join(str(item) for item in error["details"][field]))
        self.assertEqual(Trip.objects.count(), 0)
        self.assertEqual(self.router.calls, [])
        self.assertEqual(self.weather_provider.calls, [])
        return error

    def test_missing_fields(self):
        error = self.assert_validation_error({}, "origin")
        for field in ("origin", "destination", "departure_time", "load_weight_lbs"):
            self.assertIn(field, error["details"])

    def test_naive_departure_is_rejected(self):
        naive = self.departure.replace(tzinfo=None).isoformat()
        self.assert_validation_error(self.payload(departure_time=naive), "departure_time", "timezone")

    def test_malformed_departure_is_rejected(self):
        self.assert_validation_error(self.payload(departure_time="not-a-date"), "departure_time")
        self.assert_validation_error(self.payload(departure_time=12345), "departure_time")

    def test_past_departure_is_rejected(self):
        past = (utcnow() - timedelta(hours=2)).isoformat()
        self.assert_validation_error(self.payload(departure_time=past), "departure_time", "past")

    def test_departure_beyond_forecast_horizon_is_rejected(self):
        far_future = (utcnow() + timedelta(days=30)).isoformat()
        self.assert_validation_error(self.payload(departure_time=far_future), "departure_time", "forecast horizon")

    def test_invalid_checkpoint_interval(self):
        for interval in (0, 15, 20, 100, -25):
            with self.subTest(interval=interval):
                self.assert_validation_error(
                    self.payload(checkpoint_interval_miles=interval), "checkpoint_interval_miles", "10, 25, 50"
                )

    def test_invalid_load_weight(self):
        self.assert_validation_error(self.payload(load_weight_lbs=0), "load_weight_lbs")
        self.assert_validation_error(self.payload(load_weight_lbs=-100), "load_weight_lbs")
        self.assert_validation_error(self.payload(load_weight_lbs="heavy"), "load_weight_lbs")
        self.assert_validation_error(self.payload(load_weight_lbs=1_000_001), "load_weight_lbs")
        self.assert_validation_error(self.payload(load_weight_lbs="0.001"), "load_weight_lbs")

    def test_invalid_coordinates(self):
        self.assert_validation_error(
            self.payload(origin={"latitude": 95, "longitude": -97}), "origin"
        )
        self.assert_validation_error(
            self.payload(destination={"latitude": 33, "longitude": 181}), "destination"
        )
        self.assert_validation_error(
            self.payload(origin={"latitude": "north", "longitude": -97}), "origin"
        )
        self.assert_validation_error(
            self.payload(destination={"latitude": 33}), "destination"
        )
        self.assert_validation_error(self.payload(origin=["32", "-97"]), "origin")
        self.assert_validation_error(self.payload(origin="   "), "origin")

    def test_same_origin_and_destination_is_rejected(self):
        same_coords = {"latitude": 32.0, "longitude": -97.0}
        self.assert_validation_error(
            self.payload(origin=same_coords, destination=same_coords), "destination", "different"
        )
        # Same coordinate expressed with different numeric types / precision.
        self.assert_validation_error(
            self.payload(
                origin={"latitude": 32, "longitude": -97},
                destination={"latitude": 32.0, "longitude": -97.0},
            ),
            "destination",
            "different",
        )
        self.assert_validation_error(
            self.payload(origin="Dallas, TX", destination="dallas, tx"), "destination", "different"
        )

    def test_coordinates_too_close_for_a_trip_are_rejected_after_resolution(self):
        # Distinct serialized coordinates that are only a few metres apart.
        self.assert_validation_error(
            self.payload(
                origin={"latitude": 32.0, "longitude": -97.0},
                destination={"latitude": 32.00001, "longitude": -97.0},
            ),
            "destination",
            "different",
        )


@override_settings(
    BUILD_HEATMAP_ON_TRIP_CREATE=False,
    HEATMAP_SAMPLE_SPACING_MILES=50.0,
    HEATMAP_LATERAL_OFFSET_MILES=0.0,
    HEATMAP_MAX_CORRIDOR_CELLS=50,
)
class TripRetrievalEndpointTests(TripApiTestMixin, TestCase):
    """GET endpoints: history, detail, routes, checkpoints, risks, recommendation, heatmap."""

    def setUp(self):
        super().setUp()
        self.created = self.create_trip()
        self.trip_id = self.created["id"]
        self.routes = self.created["routes"]
        self.route_a, self.route_b, self.route_c = self.routes
        self.corridor_weather_calls_before = None

    def test_trip_list_is_paginated_and_lightweight(self):
        payload = self.created
        response = self.client.get("/api/v1/trips/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["count"], 1)
        self.assertIsNone(data["next"])
        self.assertIsNone(data["previous"])
        self.assertEqual(len(data["results"]), 1)
        item = data["results"][0]
        self.assertEqual(item["id"], self.trip_id)
        self.assertEqual(item["status"], "completed")
        self.assertEqual(item["origin"]["label"], "32.00000, -97.00000")
        self.assertEqual(item["destination"]["label"], "33.00000, -97.00000")
        self.assertEqual(parse_iso(item["departure_time"]), self.departure)
        self.assertEqual(item["load_weight_lbs"], 20000.0)
        self.assertEqual(item["checkpoint_interval_miles"], 25)
        self.assertEqual(item["recommendation_status"], "recommended")
        self.assertEqual(item["recommended_route_id"], payload["recommendation"]["recommended_route_id"])
        self.assertEqual(item["recommended_route_label"], "Route 2")
        self.assertEqual(item["route_count"], 3)
        self.assertNotIn("routes", item)
        self.assertNotIn("checkpoints", item)
        self.assertIsNotNone(item["created_at"])
        self.assertIsNotNone(item["updated_at"])

        # Pagination with a second trip.
        self.create_trip(checkpoint_interval_miles=50)
        page_one = self.client.get("/api/v1/trips/?page_size=1").json()
        self.assertEqual(page_one["count"], 2)
        self.assertEqual(len(page_one["results"]), 1)
        self.assertIsNotNone(page_one["next"])
        self.assertIsNone(page_one["previous"])
        page_two = self.client.get("/api/v1/trips/?page_size=1&page=2").json()
        self.assertEqual(len(page_two["results"]), 1)
        self.assertIsNone(page_two["next"])
        self.assertIsNotNone(page_two["previous"])
        ids = {page_one["results"][0]["id"], page_two["results"][0]["id"]}
        self.assertEqual(len(ids), 2)
        self.assertIn(self.trip_id, ids)

    def test_trip_detail_matches_creation_response(self):
        response = self.client.get(f"/api/v1/trips/{self.trip_id}/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["id"], self.trip_id)
        self.assertEqual(data["status"], "completed")
        self.assertEqual(len(data["routes"]), 3)
        self.assertEqual(data["recommendation"], self.created["recommendation"])
        self.assertEqual(data["analysis_metadata"], self.created["analysis_metadata"])
        self.assertEqual(data["providers"], self.created["providers"])
        self.assertEqual(data["assumptions"], ASSUMPTIONS)
        for route in data["routes"]:
            self.assertIn("checkpoints", route)
            self.assertIn("geometry", route)
        self.assertEqual([len(route["checkpoints"]) for route in data["routes"]], [5, 5, 5])

    def test_routes_endpoint_lists_alternatives_without_checkpoints(self):
        response = self.client.get(f"/api/v1/trips/{self.trip_id}/routes/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["trip_id"], self.trip_id)
        self.assertEqual(data["route_count"], 3)
        self.assertEqual([route["id"] for route in data["routes"]], [route["id"] for route in self.routes])
        for route in data["routes"]:
            self.assertNotIn("checkpoints", route)
            self.assertIn("risk_summary", route)
            self.assertIn("geometry", route)
            self.assertIn("encoded_polyline", route)

    def test_route_detail_and_subresources(self):
        route_id = self.route_a["id"]
        detail = self.client.get(f"/api/v1/trips/{self.trip_id}/routes/{route_id}/")
        self.assertEqual(detail.status_code, 200)
        detail_data = detail.json()
        self.assertEqual(detail_data["id"], route_id)
        self.assertEqual(len(detail_data["checkpoints"]), 5)
        self.assertEqual(detail_data["risk_summary"], self.route_a["risk_summary"])

        checkpoints = self.client.get(
            f"/api/v1/trips/{self.trip_id}/routes/{route_id}/checkpoints/"
        )
        self.assertEqual(checkpoints.status_code, 200)
        cp_data = checkpoints.json()
        self.assertEqual(cp_data["trip_id"], self.trip_id)
        self.assertEqual(cp_data["route_id"], route_id)
        self.assertEqual(cp_data["checkpoint_count"], 5)
        self.assertEqual(len(cp_data["checkpoints"]), 5)
        self.assertEqual(
            [cp["sequence"] for cp in cp_data["checkpoints"]], [0, 1, 2, 3, 4]
        )
        self.assertEqual(
            [cp["distance_from_origin_miles"] for cp in cp_data["checkpoints"]],
            [0.0, 25.0, 50.0, 75.0, 100.0],
        )
        self.assertEqual(cp_data["checkpoints"][2]["risk"]["risk_level"], SEVERE)
        self.assertEqual(cp_data["checkpoints"][2]["weather"]["wind_speed_mph"], 46.0)

        risks = self.client.get(f"/api/v1/trips/{self.trip_id}/routes/{route_id}/risks/")
        self.assertEqual(risks.status_code, 200)
        risk_data = risks.json()
        self.assertEqual(risk_data["trip_id"], self.trip_id)
        self.assertEqual(risk_data["route_id"], route_id)
        self.assertEqual(risk_data["risk_summary"], self.route_a["risk_summary"])
        self.assertEqual(risk_data["risk_summary"]["max_risk_score"], 3)

        recommendation = self.client.get(f"/api/v1/trips/{self.trip_id}/recommendation/")
        self.assertEqual(recommendation.status_code, 200)
        rec_data = recommendation.json()
        self.assertEqual(rec_data["trip_id"], self.trip_id)
        self.assertEqual(rec_data["recommendation"], self.created["recommendation"])

    def test_unknown_resources_return_404_error_envelope(self):
        urls = [
            "/api/v1/trips/00000000-0000-0000-0000-000000000000/",
            "/api/v1/trips/not-a-uuid/",
            "/api/v1/trips/00000000-0000-0000-0000-000000000000/routes/",
            f"/api/v1/trips/{self.trip_id}/routes/00000000-0000-0000-0000-000000000000/",
            f"/api/v1/trips/{self.trip_id}/routes/not-a-uuid/checkpoints/",
            f"/api/v1/trips/{self.trip_id}/routes/00000000-0000-0000-0000-000000000000/risks/",
            "/api/v1/trips/not-a-uuid/recommendation/",
            "/api/v1/trips/not-a-uuid/heatmap/",
            "/api/v1/trips/not-a-uuid/forecast/?hour_offset=0",
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 404, response.content.decode())
                error = response.json()["error"]
                self.assertEqual(error["code"], "not_found")
                self.assertEqual(set(error.keys()), {"code", "message", "details"})
                # No credentials or stack traces leak.
                self.assertNotIn(self.departure.isoformat(), error["message"])

        # A route from a different trip is also a 404 under this trip.
        other = self.create_trip(checkpoint_interval_miles=50)
        other_route_id = other["routes"][0]["id"]
        response = self.client.get(
            f"/api/v1/trips/{self.trip_id}/routes/{other_route_id}/"
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "not_found")

    def test_heatmap_builds_lazily_once_and_lists_all_hours(self):
        # No corridor cells or corridor weather calls before the first request.
        self.assertEqual(CorridorCell.objects.filter(trip__public_id=self.trip_id).count(), 0)
        calls_before = len(self.weather_provider.calls)
        # Analysis made one weather call for checkpoint ETAs.
        self.assertEqual(calls_before, 1)
        self.assertEqual(self.created["analysis_metadata"]["heatmap"], {"status": "pending"})

        response = self.client.get(f"/api/v1/trips/{self.trip_id}/heatmap/")
        self.assertEqual(response.status_code, 200, response.content.decode())
        data = response.json()
        self.assertEqual(data["trip_id"], self.trip_id)
        self.assertEqual(parse_iso(data["base_time"]), self.departure)
        self.assertEqual(data["forecast_horizon_hours"], 48)
        self.assertEqual(data["hour_offsets"], list(range(49)))
        self.assertEqual(data["load_weight_lbs"], 20000.0)
        self.assertIsNone(data["selection"])
        self.assertEqual(
            data["risk_legend"],
            [
                {"risk_level": LOW, "score": 0},
                {"risk_level": MODERATE, "score": 1},
                {"risk_level": HIGH, "score": 2},
                {"risk_level": SEVERE, "score": 3},
                {"risk_level": NO_TRAVEL, "score": 4},
            ],
        )

        # Sampling at 50 mi spacing along 3 straight routes yields 5 unique cells:
        # lat 32.0, 32.5, 33.0 (route 1), 32.625 (route 2, 50 mi of 80), 32.5556 (route 3).
        self.assertEqual(data["cell_count"], 5)
        self.assertEqual(len(data["cells"]), 5)
        self.assertEqual(CorridorCell.objects.filter(trip__public_id=self.trip_id).count(), 5)
        cell_lat_keys = sorted(round(cell["latitude"], 3) for cell in data["cells"])
        self.assertEqual(cell_lat_keys, [32.0, 32.5, 32.556, 32.625, 33.0])
        for cell in data["cells"]:
            self.assertEqual(
                set(cell.keys()),
                {"cell_id", "cell_key", "latitude", "longitude", "hours"},
            )
            self.assertEqual(cell["longitude"], -97.0)
            self.assertEqual(len(cell["hours"]), 49)
            self.assertEqual([entry["hour_offset"] for entry in cell["hours"]], list(range(49)))
            for entry in cell["hours"]:
                self.assertEqual(entry["weather_status"], "available")
                self.assertEqual(
                    set(entry.keys()),
                    {"hour_offset", "forecast_time", "weather_status", "weather", "risk"},
                )
                self.assertEqual(
                    parse_iso(entry["forecast_time"]),
                    self.departure + timedelta(hours=entry["hour_offset"]),
                )
                self.assertEqual(entry["weather"]["rain_inches_per_hour"], 0.0)
                self.assertEqual(entry["weather"]["snow_inches_per_hour"], 0.0)
                self.assertIn(entry["risk"]["risk_level"], (LOW, HIGH, SEVERE))

        # Cell at origin (lat 32.0) is Low; cell at lat 32.5 is Severe (wind 46).
        by_lat = {round(cell["latitude"], 3): cell for cell in data["cells"]}
        origin_hour0 = by_lat[32.0]["hours"][0]
        self.assertEqual(origin_hour0["risk"]["risk_level"], LOW)
        self.assertEqual(origin_hour0["risk"]["risk_score"], 0)
        self.assertEqual(origin_hour0["weather"]["wind_speed_mph"], 10.0)
        midpoint_hour0 = by_lat[32.5]["hours"][0]
        self.assertEqual(midpoint_hour0["weather"]["wind_speed_mph"], 46.0)
        self.assertEqual(midpoint_hour0["risk"]["risk_level"], SEVERE)
        self.assertEqual(midpoint_hour0["risk"]["risk_score"], 3)
        self.assertEqual(midpoint_hour0["risk"]["risk_basis"], ["wind"])
        self.assertIsNone(midpoint_hour0["risk"]["load_rule_applied"])
        # Last hour is present and aligned to departure + 48h.
        last = by_lat[32.5]["hours"][48]
        self.assertEqual(last["forecast_time"], to_expected_iso(self.departure + timedelta(hours=48)))

        # One batched corridor weather call covering 0..48h was added, and the
        # lazy build is recorded in trip metadata.
        self.assertEqual(len(self.weather_provider.calls), calls_before + 1)
        corridor_call = self.weather_provider.calls[-1]
        self.assertEqual(corridor_call["start"], self.departure)
        self.assertEqual(corridor_call["end"], self.departure + timedelta(hours=48))
        self.assertEqual(
            set(corridor_call["keys"]),
            {"32.000,-97.000", "32.500,-97.000", "33.000,-97.000", "32.625,-97.000", "32.556,-97.000"},
        )
        trip = Trip.objects.get(public_id=self.trip_id)
        self.assertEqual(
            trip.analysis_metadata["heatmap"],
            {
                "status": "ready",
                "cell_count": 5,
                "built_during": "first_request",
                "forecast_horizon_hours": 48,
            },
        )

        # Repeated heatmap requests reuse persisted cells (no new provider calls).
        second = self.client.get(f"/api/v1/trips/{self.trip_id}/heatmap/").json()
        self.assertEqual(second["cell_count"], 5)
        self.assertEqual(len(self.weather_provider.calls), calls_before + 1)
        self.assertEqual(
            CorridorCell.objects.filter(trip__public_id=self.trip_id).count(), 5
        )

    def test_forecast_selected_hour_and_heatmap_hour_parameter(self):
        # Hour 0.
        forecast = self.client.get(f"/api/v1/trips/{self.trip_id}/forecast/?hour_offset=0")
        self.assertEqual(forecast.status_code, 200, forecast.content.decode())
        snapshot = forecast.json()
        self.assertEqual(snapshot["trip_id"], self.trip_id)
        self.assertEqual(snapshot["base_time"], to_expected_iso(self.departure))
        self.assertEqual(snapshot["load_weight_lbs"], 20000.0)
        self.assertEqual(snapshot["cell_count"], 5)
        self.assertEqual(
            snapshot["selection"],
            {
                "hour_offset": 0,
                "target_time": to_expected_iso(self.departure),
                "available_cells": 5,
                "unavailable_cells": 0,
            },
        )
        self.assertEqual(
            snapshot["risk_summary"],
            {
                "cells_by_risk_level": {LOW: 2, MODERATE: 0, HIGH: 0, SEVERE: 3, NO_TRAVEL: 0},
                "available_cells": 5,
                "unavailable_cells": 0,
            },
        )
        self.assertEqual(len(snapshot["cells"]), 5)
        for cell in snapshot["cells"]:
            self.assertEqual(
                set(cell.keys()),
                {
                    "cell_id",
                    "cell_key",
                    "latitude",
                    "longitude",
                    "hour_offset",
                    "forecast_time",
                    "weather_status",
                    "weather",
                    "risk",
                },
            )
            self.assertEqual(cell["hour_offset"], 0)
            self.assertEqual(cell["forecast_time"], to_expected_iso(self.departure))
            self.assertEqual(cell["weather_status"], "available")
            self.assertNotIn("hours", cell)
            self.assertEqual(cell["weather"]["rain_inches_per_hour"], 0.0)
            self.assertEqual(cell["weather"]["snow_inches_per_hour"], 0.0)
            self.assertEqual(
                set(cell["risk"].keys()),
                {
                    "risk_level",
                    "risk_score",
                    "base_risk_level",
                    "wind_risk",
                    "wind_risk_with_load",
                    "rain_risk",
                    "snow_risk",
                    "load_rule_applied",
                    "risk_basis",
                },
            )
        severe_cells = [cell for cell in snapshot["cells"] if cell["risk"]["risk_level"] == SEVERE]
        self.assertEqual(len(severe_cells), 3)
        self.assertTrue(all(cell["weather"]["wind_speed_mph"] == 46.0 for cell in severe_cells))
        low_cells = [cell for cell in snapshot["cells"] if cell["risk"]["risk_level"] == LOW]
        self.assertEqual({round(cell["latitude"], 3) for cell in low_cells}, {32.0, 33.0})

        # Heatmap with hour_offset returns the same snapshot plus base fields.
        selected_heatmap = self.client.get(
            f"/api/v1/trips/{self.trip_id}/heatmap/?hour_offset=0"
        )
        self.assertEqual(selected_heatmap.status_code, 200)
        selected = selected_heatmap.json()
        self.assertEqual(selected["selection"], snapshot["selection"])
        self.assertEqual(selected["risk_summary"], snapshot["risk_summary"])
        self.assertEqual(selected["cells"], snapshot["cells"])
        self.assertEqual(selected["forecast_horizon_hours"], 48)
        self.assertEqual(selected["hour_offsets"], list(range(49)))

        # Hour 48 is aligned to departure + 48h.
        last_hour = self.client.get(f"/api/v1/trips/{self.trip_id}/forecast/?hour_offset=48")
        self.assertEqual(last_hour.status_code, 200)
        last_snapshot = last_hour.json()
        self.assertEqual(last_snapshot["selection"]["hour_offset"], 48)
        self.assertEqual(
            last_snapshot["selection"]["target_time"],
            to_expected_iso(self.departure + timedelta(hours=48)),
        )
        self.assertEqual(
            {cell["forecast_time"] for cell in last_snapshot["cells"]},
            {to_expected_iso(self.departure + timedelta(hours=48))},
        )
        self.assertEqual(last_snapshot["risk_summary"]["cells_by_risk_level"][SEVERE], 3)
        # The lazy build happened once; both heatmap and forecast reused cells.
        self.assertEqual(len(self.weather_provider.calls), 2)

    def test_invalid_hour_offset_parameters_return_400(self):
        cases = [
            "/forecast/",
            "/forecast/?hour_offset=",
            "/forecast/?hour_offset=abc",
            "/forecast/?hour_offset=1.5",
            "/forecast/?hour_offset=-1",
            "/forecast/?hour_offset=49",
            "/heatmap/?hour_offset=abc",
            "/heatmap/?hour_offset=-1",
            "/heatmap/?hour_offset=49",
            "/heatmap/?hour_offset=48.5",
        ]
        for suffix in cases:
            with self.subTest(suffix=suffix):
                response = self.client.get(f"/api/v1/trips/{self.trip_id}{suffix}")
                self.assertEqual(response.status_code, 400, response.content.decode())
                error = response.json()["error"]
                self.assertEqual(error["code"], "validation_error")
                self.assertEqual(set(error["details"].keys()), {"hour_offset"})
                self.assertTrue(error["details"]["hour_offset"])
        # Invalid offset must not trigger a corridor build.
        self.assertEqual(CorridorCell.objects.filter(trip__public_id=self.trip_id).count(), 0)
        self.assertEqual(len(self.weather_provider.calls), 1)


def to_expected_iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


@override_settings(
    BUILD_HEATMAP_ON_TRIP_CREATE=True,
    HEATMAP_SAMPLE_SPACING_MILES=50.0,
    HEATMAP_LATERAL_OFFSET_MILES=0.0,
    HEATMAP_MAX_CORRIDOR_CELLS=50,
)
class HeatmapEagerBuildTests(TripApiTestMixin, TestCase):
    """Eager heatmap build on trip creation is best-effort and tracked."""

    def test_heatmap_is_built_during_trip_creation_when_enabled(self):
        data = self.create_trip()
        self.assertEqual(
            data["analysis_metadata"]["heatmap"],
            {
                "status": "ready",
                "cell_count": 5,
                "built_during": "trip_creation",
                "forecast_horizon_hours": 48,
            },
        )
        # Checkpoint weather call + corridor weather call.
        self.assertEqual(len(self.weather_provider.calls), 2)
        self.assertEqual(self.weather_provider.calls[1]["start"], self.departure)
        self.assertEqual(self.weather_provider.calls[1]["end"], self.departure + timedelta(hours=48))
        self.assertEqual(CorridorCell.objects.filter(trip__public_id=data["id"]).count(), 5)

        # A subsequent heatmap request uses the persisted cells without refetching.
        response = self.client.get(f"/api/v1/trips/{data['id']}/heatmap/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["cell_count"], 5)
        self.assertEqual(len(self.weather_provider.calls), 2)

    def test_heatmap_failure_during_creation_does_not_fail_trip_and_lazy_build_recovers(self):
        with patch(
            "apps.weather.services.corridor_service.CorridorService.build_for_trip",
            side_effect=ProviderTimeoutError("open_meteo"),
        ):
            data = self.create_trip()
        self.assertEqual(data["status"], "completed")
        self.assertEqual(len(data["routes"]), 3)
        metadata = data["analysis_metadata"]["heatmap"]
        self.assertEqual(metadata["status"], "unavailable")
        self.assertEqual(metadata["error_code"], "provider_timeout")
        self.assertEqual(metadata["forecast_horizon_hours"], 48)
        self.assertIn("built on first request", metadata["message"])
        self.assertEqual(CorridorCell.objects.filter(trip__public_id=data["id"]).count(), 0)
        self.assertEqual(Trip.objects.filter(public_id=data["id"]).count(), 1)

        # First heatmap request now builds lazily and updates metadata.
        response = self.client.get(f"/api/v1/trips/{data['id']}/heatmap/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["cell_count"], 5)
        trip = Trip.objects.get(public_id=data["id"])
        self.assertEqual(trip.analysis_metadata["heatmap"]["status"], "ready")
        self.assertEqual(trip.analysis_metadata["heatmap"]["built_during"], "first_request")
        self.assertEqual(trip.analysis_metadata["heatmap"]["cell_count"], 5)
        self.assertEqual(CorridorCell.objects.filter(trip__public_id=data["id"]).count(), 5)

    def test_heatmap_failure_during_creation_returns_provider_error_if_lazy_build_still_fails(self):
        with patch(
            "apps.weather.services.corridor_service.CorridorService.build_for_trip",
            side_effect=ProviderTimeoutError("open_meteo"),
        ):
            data = self.create_trip()
            response = self.client.get(f"/api/v1/trips/{data['id']}/forecast/?hour_offset=0")
        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json()["error"]["code"], "provider_timeout")
        self.assertEqual(response.json()["error"]["details"]["provider"], "open_meteo")
