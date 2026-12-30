"""RoutingService orchestration tests (provider mocked, no network)."""

from __future__ import annotations

from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from apps.core.exceptions import InvalidRouteGeometryError
from apps.core.geo import GeoPoint
from apps.routing.services import RoutingService
from apps.routing.services.providers.base import RouteAlternative, RoutingResult

ORIGIN = GeoPoint(32.7767, -96.7970)
DESTINATION = GeoPoint(30.2672, -97.7431)


class FakeRoutingProvider:
    name = "fake_routes"

    def __init__(self, result):
        self.result = result
        self.calls = []

    def get_routes(self, origin, destination, *, request_alternatives=3):
        self.calls.append(
            {
                "origin": origin,
                "destination": destination,
                "request_alternatives": request_alternatives,
            }
        )
        return self.result


def make_result(routes):
    return RoutingResult(
        provider="fake_routes",
        routes=routes,
        alternatives_requested=3,
        alternatives_returned=len(routes),
        limitations=[],
    )


def make_route(index=0):
    return RouteAlternative(
        provider_route_id=f"route-{index}",
        alternative_index=index,
        geometry=[[-96.797, 32.7767], [-97.7431, 30.2672]],
        distance_miles=195.0,
        duration_seconds=7200.0,
        provider_summary={},
    )


class RoutingServiceTests(SimpleTestCase):
    @patch("apps.routing.services.providers.registry.get_routing_provider")
    def test_requests_configured_number_of_alternatives(self, get_provider):
        provider = FakeRoutingProvider(make_result([make_route()]))
        get_provider.return_value = provider
        with override_settings(NUMBER_OF_ALTERNATIVE_ROUTES=3):
            result = RoutingService.get_routes(ORIGIN, DESTINATION)
        self.assertEqual(provider.calls, [{"origin": ORIGIN, "destination": DESTINATION, "request_alternatives": 3}])
        self.assertEqual(result.alternatives_returned, 1)

    @patch("apps.routing.services.providers.registry.get_routing_provider")
    def test_explicit_alternatives_override_setting(self, get_provider):
        provider = FakeRoutingProvider(make_result([make_route()]))
        get_provider.return_value = provider
        with override_settings(NUMBER_OF_ALTERNATIVE_ROUTES=3):
            RoutingService.get_routes(ORIGIN, DESTINATION, alternatives=1)
        self.assertEqual(provider.calls[0]["request_alternatives"], 1)

    @patch("apps.routing.services.providers.registry.get_routing_provider")
    def test_empty_provider_result_raises_invalid_geometry(self, get_provider):
        provider = FakeRoutingProvider(make_result([]))
        get_provider.return_value = provider
        with self.assertRaises(InvalidRouteGeometryError) as context:
            RoutingService.get_routes(ORIGIN, DESTINATION)
        self.assertEqual(context.exception.code, "invalid_route_geometry")
        self.assertEqual(context.exception.details["provider"], "fake_routes")
