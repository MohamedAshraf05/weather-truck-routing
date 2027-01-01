"""Health check, OpenAPI schema and documentation endpoints."""

from __future__ import annotations

from django.test import TestCase, override_settings


class OperationsEndpointTests(TestCase):
    def test_health_check_reports_status_and_configuration_flags_only(self):
        with override_settings(ORS_API_KEY="secret-ors-key", OPEN_METEO_API_KEY=""):
            response = self.client.get("/api/v1/health/")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["database"], "ok")
        self.assertEqual(
            payload["providers"],
            {"routing": "openrouteservice", "geocoding": "photon", "weather": "open_meteo"},
        )
        self.assertTrue(payload["configured"]["routing_api_key"])
        self.assertTrue(payload["configured"]["geocoding_api_key"])
        # The public Open-Meteo endpoint is keyless, so it is ready without a key.
        self.assertTrue(payload["configured"]["weather_api_key"])
        # Secrets are never echoed.
        self.assertNotIn("secret-ors-key", response.content.decode())
        self.assertIn("X-Request-ID", response)

    def test_health_check_reports_keyless_providers_as_configured(self):
        with override_settings(
            ROUTING_PROVIDER="osrm",
            ORS_API_KEY="",
            GEOCODING_PROVIDER="nominatim",
            PHOTON_API_KEY="",
            WEATHER_PROVIDER="open_meteo",
            OPEN_METEO_API_KEY="",
        ):
            response = self.client.get("/api/v1/health/")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(
            payload["providers"],
            {"routing": "osrm", "geocoding": "nominatim", "weather": "open_meteo"},
        )
        self.assertEqual(
            payload["configured"],
            {"routing_api_key": True, "geocoding_api_key": True, "weather_api_key": True},
        )

    def test_health_check_reports_missing_ors_and_photon_keys(self):
        with override_settings(
            ROUTING_PROVIDER="openrouteservice",
            ORS_API_KEY="",
            GEOCODING_PROVIDER="photon",
            PHOTON_API_KEY="",
            WEATHER_PROVIDER="open_meteo",
        ):
            response = self.client.get("/api/v1/health/")
        payload = response.json()
        self.assertFalse(payload["configured"]["routing_api_key"])
        self.assertFalse(payload["configured"]["geocoding_api_key"])
        self.assertTrue(payload["configured"]["weather_api_key"])

    def test_openapi_schema_is_valid_and_contains_endpoints(self):
        response = self.client.get("/api/schema/")
        self.assertEqual(response.status_code, 200)
        schema = response.content.decode()
        for path in (
            "/api/v1/trips/",
            "/api/v1/trips/{trip_id}/",
            "/api/v1/trips/{trip_id}/routes/",
            "/api/v1/trips/{trip_id}/routes/{route_id}/",
            "/api/v1/trips/{trip_id}/routes/{route_id}/checkpoints/",
            "/api/v1/trips/{trip_id}/routes/{route_id}/risks/",
            "/api/v1/trips/{trip_id}/recommendation/",
            "/api/v1/trips/{trip_id}/heatmap/",
            "/api/v1/trips/{trip_id}/forecast/",
            "/api/v1/health/",
        ):
            self.assertIn(path, schema)

    def test_swagger_and_redoc_docs_pages_render(self):
        self.assertEqual(self.client.get("/api/docs/").status_code, 200)
        self.assertEqual(self.client.get("/api/redoc/").status_code, 200)

    def test_unknown_route_returns_error_envelope(self):
        response = self.client.get("/api/v1/does-not-exist/")
        self.assertEqual(response.status_code, 404)
        payload = response.json()
        self.assertEqual(payload["error"]["code"], "not_found")
        self.assertIn("message", payload["error"])
