"""OSRM routing provider tests using a stub HTTP client (no network)."""

from __future__ import annotations

import copy

from django.test import SimpleTestCase

from apps.core.exceptions import InvalidRouteGeometryError, ProviderResponseError
from apps.core.geo import GeoPoint
from apps.routing.services.providers import OsrmRoutingProvider

ORIGIN = GeoPoint(39.7392, -104.9903)
DESTINATION = GeoPoint(40.7608, -111.8910)
BASE_URL = "https://router.project-osrm.org"

GEOMETRY_A = [[-104.9903, 39.7392], [-108.5, 40.2], [-111.891, 40.7608]]
GEOMETRY_B = [[-104.9903, 39.7392], [-107.0, 40.9], [-111.891, 40.7608]]
MILES_IN_METERS = 1609.344


class StubClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request_json(self, method, url, *, params=None, json_body=None, headers=None, timeout=None):
        self.calls.append(
            {
                "method": method,
                "url": url,
                "params": copy.deepcopy(params),
                "json_body": copy.deepcopy(json_body),
                "headers": copy.deepcopy(headers),
                "timeout": timeout,
            }
        )
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def route(coords, distance_m, duration_s, **extra):
    item = {
        "distance": distance_m,
        "duration": duration_s,
        "geometry": {"type": "LineString", "coordinates": coords},
        "legs": [],
    }
    item.update(extra)
    return item


def payload(*routes):
    return {"code": "Ok", "routes": list(routes), "waypoints": []}


def build_provider(client):
    return OsrmRoutingProvider(base_url=BASE_URL, profile="driving", client=client)


class OsrmSuccessTests(SimpleTestCase):
    def test_returns_alternatives_and_converts_units(self):
        client = StubClient(
            [
                payload(
                    route(GEOMETRY_A, 840000, 30000, weight=31000.5, weight_name="routability"),
                    route(GEOMETRY_B, 860000, 31000, weight=32000.0, weight_name="routability"),
                )
            ]
        )
        result = build_provider(client).get_routes(ORIGIN, DESTINATION, request_alternatives=3)

        self.assertEqual(result.provider, "osrm")
        self.assertEqual(result.alternatives_requested, 3)
        self.assertEqual(result.alternatives_returned, 2)
        self.assertEqual([r.alternative_index for r in result.routes], [0, 1])
        self.assertEqual([r.provider_route_id for r in result.routes], ["osrm:0", "osrm:1"])
        self.assertAlmostEqual(result.routes[0].distance_miles, 840000 / MILES_IN_METERS)
        self.assertEqual(result.routes[0].duration_seconds, 30000.0)
        self.assertEqual(result.routes[0].geometry, GEOMETRY_A)
        self.assertEqual(result.routes[0].provider_summary["distance_meters"], 840000.0)
        self.assertEqual(result.routes[0].provider_summary["provider_summary"]["weight"], 31000.5)
        self.assertTrue(any("returned 2 of 3" in text for text in result.limitations))

        call = client.calls[0]
        self.assertEqual(call["method"], "GET")
        self.assertEqual(
            call["url"],
            "https://router.project-osrm.org/route/v1/driving/-104.990300,39.739200;-111.891000,40.760800",
        )
        self.assertEqual(
            call["params"],
            {
                "overview": "full",
                "geometries": "geojson",
                "steps": "false",
                "alternatives": "3",
            },
        )
        self.assertIsNone(call["json_body"])
        self.assertNotIn("Authorization", call["headers"] or {})

    def test_request_alternatives_clamped_to_provider_maximum(self):
        client = StubClient([payload(route(GEOMETRY_A, 840000, 30000))])
        build_provider(client).get_routes(ORIGIN, DESTINATION, request_alternatives=7)
        self.assertEqual(client.calls[0]["params"]["alternatives"], "3")

    def test_single_route_request_disables_alternatives(self):
        client = StubClient([payload(route(GEOMETRY_A, 840000, 30000))])
        result = build_provider(client).get_routes(ORIGIN, DESTINATION, request_alternatives=1)
        self.assertEqual(client.calls[0]["params"]["alternatives"], "false")
        self.assertEqual(result.alternatives_requested, 1)
        self.assertEqual(result.alternatives_returned, 1)
        self.assertEqual(result.limitations, [])

    def test_duplicate_routes_are_removed(self):
        client = StubClient(
            [
                payload(
                    route(GEOMETRY_A, 840000, 30000),
                    route(GEOMETRY_A, 840000, 30000),
                    route(GEOMETRY_B, 860000, 31000),
                )
            ]
        )
        result = build_provider(client).get_routes(ORIGIN, DESTINATION, request_alternatives=3)
        self.assertEqual(len(result.routes), 2)
        self.assertEqual([r.alternative_index for r in result.routes], [0, 1])
        self.assertTrue(any("duplicate" in text for text in result.limitations))
        self.assertTrue(any("returned 2 of 3" in text for text in result.limitations))

    def test_mixed_valid_and_invalid_routes_keep_valid_only(self):
        client = StubClient(
            [
                payload(
                    route([[-104.9903, 39.7392]], 840000, 30000),
                    route(GEOMETRY_A, 840000, 30000),
                )
            ]
        )
        result = build_provider(client).get_routes(ORIGIN, DESTINATION, request_alternatives=3)
        self.assertEqual(len(result.routes), 1)
        self.assertEqual(result.routes[0].geometry, GEOMETRY_A)
        self.assertTrue(any("returned 1 of 3" in text for text in result.limitations))


class OsrmErrorTests(SimpleTestCase):
    def test_non_ok_payload_raises_provider_response_error(self):
        client = StubClient([{"code": "NoRoute", "message": "Impossible route between points"}])
        with self.assertRaises(ProviderResponseError) as context:
            build_provider(client).get_routes(ORIGIN, DESTINATION)
        self.assertIn("NoRoute", context.exception.message)
        self.assertIn("Impossible route", context.exception.message)

    def test_malformed_payload_raises_provider_response_error(self):
        for bad in ([], {"code": "Ok"}, {"code": "Ok", "routes": "not-a-list"}):
            with self.subTest(payload=bad):
                client = StubClient([bad])
                with self.assertRaises(ProviderResponseError):
                    build_provider(client).get_routes(ORIGIN, DESTINATION)

    def test_empty_routes_or_invalid_geometry_raises_invalid_geometry(self):
        for bad_payload in (
            payload(),
            payload(route([[-104.9903, 39.7392]], 840000, 30000)),
            payload(route(GEOMETRY_A, 0, 30000)),
            payload(route(GEOMETRY_A, 840000, 0)),
            payload(route(GEOMETRY_A, -5, 30000)),
            payload(route([[-104.9903, 39.7392], [200.0, 40.0]], 840000, 30000)),
        ):
            with self.subTest(bad_payload=bad_payload):
                client = StubClient([bad_payload])
                with self.assertRaises(InvalidRouteGeometryError):
                    build_provider(client).get_routes(ORIGIN, DESTINATION)

    def test_client_errors_propagate(self):
        client = StubClient([ProviderResponseError("osrm", "bad request")])
        with self.assertRaises(ProviderResponseError):
            build_provider(client).get_routes(ORIGIN, DESTINATION)
