"""Geocoding provider and GeocodingService tests (mocked HTTP, cached results)."""

from __future__ import annotations

from django.core.cache import cache
from django.test import TestCase, override_settings
from unittest.mock import patch

from apps.core.exceptions import (
    LocationNotFoundError,
    ProviderConfigurationError,
    ProviderResponseError,
    RequestValidationError,
)
from apps.routing.services import GeocodingService
from apps.routing.services.providers import (
    NominatimGeocodingProvider,
    PhotonGeocodingProvider,
    get_geocoding_provider,
    get_routing_provider,
)
from apps.routing.services.providers.base import LocationCandidate
from apps.routing.services.providers.openrouteservice import OpenRouteServiceRoutingProvider


class StubClient:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def request_json(self, method, url, *, params=None, json_body=None, headers=None, timeout=None):
        self.calls.append(
            {"method": method, "url": url, "params": params, "json_body": json_body, "headers": headers}
        )
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


PHOTON_PAYLOAD = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [-96.7970, 32.7767]},
            "properties": {
                "name": "Dallas",
                "housenumber": "1500",
                "street": "Marilla St",
                "postcode": "75201",
                "city": "Dallas",
                "state": "Texas",
                "country": "United States",
            },
        }
    ],
}


class PhotonProviderTests(TestCase):
    def test_search_parses_feature_and_sends_expected_request(self):
        client = StubClient(PHOTON_PAYLOAD)
        provider = PhotonGeocodingProvider(
            base_url="https://api.heigit.org/photon/v1", api_key="photon-key", client=client
        )
        results = provider.search("Dallas, TX", limit=1)
        self.assertEqual(len(results), 1)
        candidate = results[0]
        self.assertEqual(candidate.latitude, 32.7767)
        self.assertEqual(candidate.longitude, -96.7970)
        self.assertEqual(
            candidate.label, "Dallas, 1500 Marilla St, 75201, Texas, United States"
        )
        call = client.calls[0]
        self.assertEqual(call["method"], "GET")
        self.assertEqual(call["url"], "https://api.heigit.org/photon/v1/api")
        self.assertEqual(call["params"], {"q": "Dallas, TX", "limit": 1, "lang": "en"})
        self.assertEqual(call["headers"], {"Authorization": "photon-key"})

    def test_respects_limit_and_skips_invalid_features(self):
        payload = {
            "features": [
                {"geometry": {"coordinates": ["x", 32]}, "properties": {}},
                {"geometry": {"coordinates": [200, 32]}, "properties": {}},
                {"geometry": {"coordinates": [-96.8, 32.8]}, "properties": {"name": "First"}},
                {"geometry": {"coordinates": [-96.7, 32.7]}, "properties": {}},
                {"geometry": {"coordinates": [-96.6, 32.6]}, "properties": {"name": "Third"}},
            ]
        }
        provider = PhotonGeocodingProvider(
            base_url="https://example.test/photon", api_key="k", client=StubClient(payload)
        )
        results = provider.search("q", limit=2)
        self.assertEqual([r.label for r in results], ["First", "32.70000, -96.70000"])
        self.assertEqual(len(results), 2)

    def test_missing_api_key(self):
        client = StubClient(PHOTON_PAYLOAD)
        provider = PhotonGeocodingProvider(base_url="https://example.test", api_key="", client=client)
        with self.assertRaises(ProviderConfigurationError):
            provider.search("Dallas")
        self.assertEqual(client.calls, [])

    def test_unexpected_payload(self):
        provider = PhotonGeocodingProvider(
            base_url="https://example.test", api_key="k", client=StubClient(["not", "a", "dict"])
        )
        with self.assertRaises(ProviderResponseError):
            provider.search("Dallas")


NOMINATIM_PAYLOAD = [
    {"lat": "32.7767", "lon": "-96.7970", "display_name": "Dallas, Dallas County, Texas, United States"},
    {"lat": "not-a-number", "lon": "-96.7", "display_name": "Invalid"},
    {"lat": "95", "lon": "-96.7", "display_name": "Out of range"},
    {"lat": "30.2672", "lon": "-97.7431", "display_name": "Austin, Texas, United States"},
]


class NominatimProviderTests(TestCase):
    def test_search_parses_list_and_sends_user_agent(self):
        client = StubClient(NOMINATIM_PAYLOAD)
        provider = NominatimGeocodingProvider(
            base_url="https://nominatim.openstreetmap.org",
            user_agent="weather-truck-routing-test/1.0",
            client=client,
        )
        results = provider.search("Texas", limit=2)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].label, "Dallas, Dallas County, Texas, United States")
        self.assertEqual((results[0].latitude, results[0].longitude), (32.7767, -96.7970))
        self.assertEqual(results[1].label, "Austin, Texas, United States")
        call = client.calls[0]
        self.assertEqual(call["url"], "https://nominatim.openstreetmap.org/search")
        self.assertEqual(call["params"]["q"], "Texas")
        self.assertEqual(call["params"]["format"], "jsonv2")
        self.assertEqual(call["params"]["limit"], 2)
        self.assertEqual(call["headers"]["User-Agent"], "weather-truck-routing-test/1.0")

    def test_unexpected_payload(self):
        provider = NominatimGeocodingProvider(
            base_url="https://example.test", user_agent="ua", client=StubClient({"not": "a list"})
        )
        with self.assertRaises(ProviderResponseError):
            provider.search("Dallas")


class FakeGeocodingProvider:
    def __init__(self, name="fake_geocoder", results=None):
        self.name = name
        self.results = results or {}
        self.calls = []

    def search(self, query, *, limit=1):
        self.calls.append({"query": query, "limit": limit})
        outcome = self.results.get(query.lower(), [])
        if isinstance(outcome, Exception):
            raise outcome
        return list(outcome)[:limit]


class GeocodingServiceTests(TestCase):
    def setUp(self):
        cache.clear()
        self.provider = FakeGeocodingProvider(
            results={
                "dallas, tx": [LocationCandidate("Dallas, Texas, United States", 32.7767, -96.7970)],
                "austin, tx": [LocationCandidate("Austin, Texas, United States", 30.2672, -97.7431)],
            }
        )
        self.patcher = patch(
            "apps.routing.services.providers.registry.get_geocoding_provider",
            return_value=self.provider,
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_resolves_address_and_caches_result(self):
        first = GeocodingService.resolve(
            {"query": "Dallas, TX", "label": None, "latitude": None, "longitude": None}, "origin"
        )
        second = GeocodingService.resolve(
            {"query": "  dallas,   tx ", "label": None, "latitude": None, "longitude": None}, "origin"
        )
        self.assertEqual(first.latitude, 32.7767)
        self.assertEqual(first.longitude, -96.7970)
        self.assertEqual(first.label, "Dallas, Texas, United States")
        self.assertTrue(first.geocoded)
        self.assertEqual(first.query, "Dallas, TX")
        self.assertEqual(second.latitude, 32.7767)
        # Near-identical normalised queries (case / whitespace) hit the cache.
        self.assertEqual(len(self.provider.calls), 1)
        self.assertEqual(self.provider.calls[0]["query"], "Dallas, TX")

    def test_distinct_queries_are_geocoded_separately(self):
        GeocodingService.resolve({"query": "Dallas, TX"}, "origin")
        GeocodingService.resolve({"query": "Austin, TX"}, "destination")
        self.assertEqual(len(self.provider.calls), 2)

    def test_custom_label_overrides_geocoder_label(self):
        resolved = GeocodingService.resolve(
            {"query": "Dallas, TX", "label": "Dallas HQ"}, "origin"
        )
        self.assertEqual(resolved.label, "Dallas HQ")

    def test_coordinates_skip_geocoding(self):
        resolved = GeocodingService.resolve(
            {"query": None, "label": None, "latitude": 32.7767, "longitude": -96.797}, "origin"
        )
        self.assertEqual(resolved.label, "32.77670, -96.79700")
        self.assertEqual(resolved.latitude, 32.7767)
        self.assertFalse(resolved.geocoded)
        self.assertIsNone(resolved.query)
        self.assertEqual(self.provider.calls, [])

        labelled = GeocodingService.resolve(
            {"query": None, "label": "Depot", "latitude": 32.7, "longitude": -96.8}, "origin"
        )
        self.assertEqual(labelled.label, "Depot")

    def test_location_not_found_is_raised_and_not_cached(self):
        for attempt in range(2):
            with self.assertRaises(LocationNotFoundError) as context:
                GeocodingService.geocode("Nowhereville", field="origin")
            self.assertEqual(context.exception.field, "origin")
        self.assertEqual(len(self.provider.calls), 2)

    def test_invalid_coordinate_input_without_query(self):
        with self.assertRaises(RequestValidationError):
            GeocodingService.resolve({"query": None, "latitude": None, "longitude": None}, "origin")
        with self.assertRaises(RequestValidationError):
            GeocodingService.resolve({"query": None, "latitude": 100, "longitude": 0}, "origin")

    def test_provider_errors_propagate(self):
        self.provider.results["broken"] = ProviderResponseError("fake_geocoder", "boom")
        with self.assertRaises(ProviderResponseError):
            GeocodingService.geocode("Broken")


class ProviderRegistryTests(TestCase):
    def test_defaults_build_expected_provider_types(self):
        with override_settings(
            GEOCODING_PROVIDER="photon",
            PHOTON_API_KEY="k",
            ROUTING_PROVIDER="openrouteservice",
            ORS_API_KEY="k",
            ORS_ALTERNATIVE_TARGET_COUNT=9,
        ):
            self.assertIsInstance(get_geocoding_provider(), PhotonGeocodingProvider)
            routing = get_routing_provider()
            self.assertIsInstance(routing, OpenRouteServiceRoutingProvider)
            # Target count is clamped to the provider maximum of 3.
            self.assertEqual(routing._target_count, 3)

        with override_settings(GEOCODING_PROVIDER="nominatim"):
            self.assertIsInstance(get_geocoding_provider(), NominatimGeocodingProvider)

        from apps.routing.services.providers import OsrmRoutingProvider

        with override_settings(
            ROUTING_PROVIDER="osrm",
            OSRM_BASE_URL="http://osrm.internal:5000/",
            OSRM_PROFILE="driving",
        ):
            routing = get_routing_provider()
            self.assertIsInstance(routing, OsrmRoutingProvider)
            self.assertEqual(routing._base_url, "http://osrm.internal:5000")
            self.assertEqual(routing._profile, "driving")

    def test_unsupported_provider_raises_configuration_error(self):
        with override_settings(GEOCODING_PROVIDER="unknown"):
            with self.assertRaises(ProviderConfigurationError):
                get_geocoding_provider()
        with override_settings(ROUTING_PROVIDER="unknown"):
            with self.assertRaises(ProviderConfigurationError):
                get_routing_provider()
