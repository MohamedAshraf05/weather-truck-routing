"""Operational health-check endpoint."""

from __future__ import annotations

from django.conf import settings
from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.serializers import ErrorEnvelopeSerializer, HealthCheckSerializer
from apps.core.time_utils import to_iso_utc, utcnow


class HealthCheckView(APIView):
    """Liveness/readiness probe with non-sensitive provider configuration flags."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        summary="Health check",
        description=(
            "Returns service health, database connectivity and whether the external "
            "provider credentials are configured. Never exposes credentials."
        ),
        tags=["Operations"],
        responses={
            200: HealthCheckSerializer,
            503: ErrorEnvelopeSerializer,
        },
    )
    def get(self, request: Request) -> Response:
        database_ok = True
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except Exception:  # pragma: no cover - defensive probe
            database_ok = False

        # "configured" reports whether each active provider is ready to use.
        # Keyless providers (OSRM, Nominatim, public Open-Meteo) are configured
        # without credentials; ORS and Photon require an API key.
        routing_configured = (
            bool(settings.ORS_API_KEY)
            if settings.ROUTING_PROVIDER == "openrouteservice"
            else settings.ROUTING_PROVIDER == "osrm"
        )
        geocoding_configured = (
            bool(settings.PHOTON_API_KEY)
            if settings.GEOCODING_PROVIDER == "photon"
            else settings.GEOCODING_PROVIDER == "nominatim"
        )
        weather_configured = settings.WEATHER_PROVIDER == "open_meteo"

        payload = {
            "status": "ok" if database_ok else "degraded",
            "time": to_iso_utc(utcnow()),
            "database": "ok" if database_ok else "unavailable",
            "providers": {
                "routing": settings.ROUTING_PROVIDER,
                "geocoding": settings.GEOCODING_PROVIDER,
                "weather": settings.WEATHER_PROVIDER,
            },
            "configured": {
                "routing_api_key": routing_configured,
                "geocoding_api_key": geocoding_configured,
                "weather_api_key": weather_configured,
            },
            "forecast_days": settings.WEATHER_FORECAST_DAYS,
        }
        return Response(
            payload,
            status=status.HTTP_200_OK if database_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
        )
