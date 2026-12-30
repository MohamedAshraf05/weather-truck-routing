"""OpenRouteService provider tests using a stub HTTP client (no network)."""

from __future__ import annotations

import copy

from django.test import SimpleTestCase

from apps.core.exceptions import (
    InvalidRouteGeometryError,
    ProviderConfigurationError,
    ProviderResponseError,
)
from apps.core.geo import GeoPoint, polyline_decode
from apps.routing.services.providers import OpenRouteServiceRoutingProvider

ORIGIN = GeoPoint(32.7767, -96.7970)
DESTINATION = GeoPoint(30.2672, -97.7431)
BASE_URL = "https://api.heigit.org"

GEOMETRY_A = [[-96.797, 32.7767], [-96.5, 31.5], [-97.7431, 30.2672]]
GEOMETRY_B = [[-96.797, 32.7767], [-96.2, 31.9], [-97.0, 30.8], [-97.7431, 30.2672]]
GEOMETRY_C = [[-96.797, 32.7767], [-97.4, 31.8], [-97.2, 30.9], [-97.7431, 30.2672]]
MILES_IN_METERS = 1609.344


class StubClient:
    """Emulates ExternalApiClient.request_json with canned responses/exceptions."""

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


def feature(coords, distance_m, duration_s, *, feature_id=None, summary=True):
    properties = {}
    if summary:
        properties["summary"] = {"distance": distance_m, "duration": duration_s}
    item = {
        "type": "Feature",
        "geometry": {"type": "LineString", "coordinates": coords},
        "properties": properties,
    }
    if feature_id is not None:
        item["id"] = feature_id
    return item


def collection(*features):
    return {"type": "FeatureCollection", "features": list(features)}


def build_provider(client, *, api_key="secret-key", target_count=3):
    return OpenRouteServiceRoutingProvider(
        api_key=api_key,
        base_url=BASE_URL,
        profile="driving-hgv",
        target_count=target_count,
        weight_factor=1.4,
        share_factor=0.6,
        client=client,
    )


class OpenRouteServiceSuccessTests(SimpleTestCase):
    def test_returns_three_alternative_routes(self):
        client = StubClient(
            [
                collection(
                    feature(GEOMETRY_A, 60000, 3600, feature_id="route-a"),
                    feature(GEOMETRY_B, 70000, 4200, feature_id="route-b"),
                    feature(GEOMETRY_C, 65000, 3900, feature_id="route-c"),
                )
            ]
        )
        provider = build_provider(client)
        result = provider.get_routes(ORIGIN, DESTINATION, request_alternatives=3)

        self.assertEqual(result.provider, "openrouteservice")
        self.assertEqual(result.alternatives_requested, 3)
        self.assertEqual(result.alternatives_returned, 3)
        self.assertEqual(result.limitations, [])
        self.assertEqual([r.alternative_index for r in result.routes], [0, 1, 2])
        self.assertEqual([r.provider_route_id for r in result.routes], ["route-a", "route-b", "route-c"])
        self.assertAlmostEqual(result.routes[0].distance_miles, 60000 / MILES_IN_METERS)
        self.assertEqual(result.routes[0].duration_seconds, 3600.0)
        self.assertEqual(result.routes[1].distance_miles, 70000 / MILES_IN_METERS)
        self.assertEqual(result.routes[2].duration_seconds, 3900.0)
        self.assertEqual(result.routes[0].geometry, GEOMETRY_A)
        self.assertEqual(result.routes[0].provider_summary["distance_meters"], 60000.0)

        call = client.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(
            call["url"], "https://api.heigit.org/openrouteservice/v2/directions/driving-hgv/geojson"
        )
        self.assertEqual(call["headers"]["Authorization"], "secret-key")
        body = call["json_body"]
        self.assertEqual(body["coordinates"], [[-96.797, 32.7767], [-97.7431, 30.2672]])
        self.assertEqual(
            body["alternative_routes"],
            {"target_count": 3, "weight_factor": 1.4, "share_factor": 0.6},
        )
        self.assertEqual(body["instructions"], False)
        self.assertEqual(body["units"], "m")
        # The API key is only sent in the header, never in the request body or result.
        self.assertNotIn("secret-key", str(body))
        self.assertNotIn("secret-key", str(result))

    def test_target_count_is_clamped_to_provider_maximum(self):
        client = StubClient([collection(feature(GEOMETRY_A, 60000, 3600))])
        provider = build_provider(client)
        provider.get_routes(ORIGIN, DESTINATION, request_alternatives=7)
        self.assertEqual(client.calls[0]["json_body"]["alternative_routes"]["target_count"], 3)

    def test_requested_single_route_does_not_send_alternative_routes(self):
        client = StubClient([collection(feature(GEOMETRY_A, 60000, 3600, feature_id="only"))])
        provider = build_provider(client)
        result = provider.get_routes(ORIGIN, DESTINATION, request_alternatives=1)
        self.assertNotIn("alternative_routes", client.calls[0]["json_body"])
        self.assertEqual(result.alternatives_requested, 1)
        self.assertEqual(result.alternatives_returned, 1)
        self.assertEqual(result.limitations, [])

    def test_falls_back_to_segments_when_summary_missing(self):
        item = feature(GEOMETRY_A, 0, 0, summary=False)
        item["properties"]["segments"] = [
            {"distance": 1000.0, "duration": 60.0},
            {"distance": 2500.5, "duration": 140.0},
        ]
        client = StubClient([collection(item)])
        provider = build_provider(client)
        result = provider.get_routes(ORIGIN, DESTINATION, request_alternatives=1)
        self.assertAlmostEqual(result.routes[0].distance_miles, 3500.5 / MILES_IN_METERS)
        self.assertEqual(result.routes[0].duration_seconds, 200.0)
        self.assertEqual(result.routes[0].provider_route_id, "openrouteservice:0")

    def test_encoded_polyline_helper_matches_geometry(self):
        from apps.core.geo import polyline_encode

        encoded = polyline_encode([(lat, lon) for lon, lat in GEOMETRY_A])
        decoded = polyline_decode(encoded)
        for (lat, lon), (expected_lon, expected_lat) in zip(decoded, GEOMETRY_A):
            self.assertAlmostEqual(lat, expected_lat, places=5)
            self.assertAlmostEqual(lon, expected_lon, places=5)


class OpenRouteServiceLimitTests(SimpleTestCase):
    def test_fewer_than_three_routes_are_reported_and_never_duplicated(self):
        client = StubClient([collection(feature(GEOMETRY_A, 60000, 3600, feature_id="only"))])
        provider = build_provider(client)
        result = provider.get_routes(ORIGIN, DESTINATION, request_alternatives=3)
        self.assertEqual(len(result.routes), 1)
        self.assertEqual(result.alternatives_requested, 3)
        self.assertEqual(result.alternatives_returned, 1)
        self.assertEqual(len(result.limitations), 1)
        self.assertIn("returned 1 of 3", result.limitations[0])
        self.assertIn("rather than duplicating", result.limitations[0])

    def test_duplicate_provider_routes_are_removed(self):
        client = StubClient(
            [
                collection(
                    feature(GEOMETRY_A, 60000, 3600, feature_id="a"),
                    feature(GEOMETRY_A, 60000, 3600, feature_id="a-copy"),
                    feature(GEOMETRY_B, 70000, 4200, feature_id="b"),
                )
            ]
        )
        provider = build_provider(client)
        result = provider.get_routes(ORIGIN, DESTINATION, request_alternatives=3)
        self.assertEqual(len(result.routes), 2)
        self.assertEqual([r.provider_route_id for r in result.routes], ["a", "b"])
        self.assertEqual([r.alternative_index for r in result.routes], [0, 1])
        self.assertTrue(any("duplicate" in text for text in result.limitations))
        self.assertTrue(any("returned 2 of 3" in text for text in result.limitations))

    def test_alternatives_distance_restriction_falls_back_to_primary(self):
        restriction = ProviderResponseError(
            "openrouteservice",
            "The openrouteservice provider rejected the request: Error code 2004: The approximated route distance must not be greater than 100000.0 meters. (code 2004)",
            details={"http_status": 400},
        )
        client = StubClient([restriction, collection(feature(GEOMETRY_A, 150000, 7200, feature_id="primary"))])
        provider = build_provider(client)
        result = provider.get_routes(ORIGIN, DESTINATION, request_alternatives=3)

        self.assertEqual(len(result.routes), 1)
        self.assertEqual(result.routes[0].provider_route_id, "primary")
        self.assertEqual(result.alternatives_requested, 3)
        self.assertEqual(result.alternatives_returned, 1)
        self.assertEqual(len(result.limitations), 1)
        self.assertIn("100 km", result.limitations[0])
        self.assertIn("Only the primary route was returned", result.limitations[0])
        self.assertEqual(len(client.calls), 2)
        self.assertIn("alternative_routes", client.calls[0]["json_body"])
        self.assertNotIn("alternative_routes", client.calls[1]["json_body"])

    def test_non_alternative_client_errors_are_not_retried_as_fallback(self):
        client = StubClient(
            [ProviderResponseError("openrouteservice", "bad request (code 2003)", details={"http_status": 400})]
        )
        provider = build_provider(client)
        with self.assertRaises(ProviderResponseError):
            provider.get_routes(ORIGIN, DESTINATION, request_alternatives=3)
        self.assertEqual(len(client.calls), 1)

    def test_single_route_request_does_not_fallback(self):
        client = StubClient(
            [ProviderResponseError("openrouteservice", "alternative route error", details={"http_status": 400})]
        )
        provider = build_provider(client)
        with self.assertRaises(ProviderResponseError):
            provider.get_routes(ORIGIN, DESTINATION, request_alternatives=1)
        self.assertEqual(len(client.calls), 1)


class OpenRouteServiceErrorTests(SimpleTestCase):
    def test_missing_api_key_raises_configuration_error_without_calling_client(self):
        client = StubClient([])
        provider = build_provider(client, api_key="")
        with self.assertRaises(ProviderConfigurationError) as context:
            provider.get_routes(ORIGIN, DESTINATION)
        self.assertEqual(context.exception.code, "provider_not_configured")
        self.assertEqual(client.calls, [])

    def test_unexpected_payload_format(self):
        client = StubClient([{"unexpected": True}])
        provider = build_provider(client)
        with self.assertRaises(ProviderResponseError):
            provider.get_routes(ORIGIN, DESTINATION)

        client = StubClient([collection()])
        with self.assertRaises(InvalidRouteGeometryError):
            build_provider(client).get_routes(ORIGIN, DESTINATION)

    def test_invalid_geometry_everywhere_raises(self):
        for bad_geometry in (
            [[-96.7, 32.7]],  # single point
            [[-96.7, 32.7], [200.0, 32.8]],  # invalid longitude
            [[-96.7, 32.7], [-96.6, 99.0]],  # invalid latitude
            [[-96.7, 32.7], ["x", 32.8]],
        ):
            with self.subTest(bad_geometry=bad_geometry):
                client = StubClient([collection(feature(bad_geometry, 60000, 3600))])
                with self.assertRaises(InvalidRouteGeometryError):
                    build_provider(client).get_routes(ORIGIN, DESTINATION)

    def test_mixed_valid_and_invalid_features_keep_valid_routes_only(self):
        client = StubClient(
            [
                collection(
                    feature([[-96.7, 32.7]], 60000, 3600, feature_id="bad"),
                    feature(GEOMETRY_A, 60000, 3600, feature_id="good"),
                )
            ]
        )
        result = build_provider(client).get_routes(ORIGIN, DESTINATION, request_alternatives=3)
        self.assertEqual(len(result.routes), 1)
        self.assertEqual(result.routes[0].provider_route_id, "good")
        self.assertTrue(any("returned 1 of 3" in text for text in result.limitations))

    def test_zero_distance_or_duration_is_invalid_geometry(self):
        for distance, duration in ((0, 3600), (60000, 0), (-10, 3600)):
            with self.subTest(distance=distance, duration=duration):
                client = StubClient([collection(feature(GEOMETRY_A, distance, duration))])
                with self.assertRaises(InvalidRouteGeometryError):
                    build_provider(client).get_routes(ORIGIN, DESTINATION)
