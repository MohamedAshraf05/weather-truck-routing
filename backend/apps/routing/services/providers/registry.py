"""Provider factories driven by Django settings."""

from __future__ import annotations

from django.conf import settings

from apps.core.exceptions import ProviderConfigurationError
from apps.routing.services.providers.base import GeocodingProvider, RoutingProvider
from apps.routing.services.providers.nominatim import NominatimGeocodingProvider
from apps.routing.services.providers.openrouteservice import OpenRouteServiceRoutingProvider
from apps.routing.services.providers.osrm import OsrmRoutingProvider
from apps.routing.services.providers.photon import PhotonGeocodingProvider


def get_routing_provider() -> RoutingProvider:
    name = getattr(settings, "ROUTING_PROVIDER", "openrouteservice")
    if name == OpenRouteServiceRoutingProvider.name:
        return OpenRouteServiceRoutingProvider(
            api_key=settings.ORS_API_KEY,
            base_url=settings.ORS_BASE_URL,
            profile=settings.ORS_PROFILE,
            target_count=settings.ORS_ALTERNATIVE_TARGET_COUNT,
            weight_factor=settings.ORS_ALTERNATIVE_WEIGHT_FACTOR,
            share_factor=settings.ORS_ALTERNATIVE_SHARE_FACTOR,
        )
    if name == OsrmRoutingProvider.name:
        return OsrmRoutingProvider(
            base_url=settings.OSRM_BASE_URL,
            profile=settings.OSRM_PROFILE,
        )
    raise ProviderConfigurationError(name, f"Unsupported routing provider '{name}'.")


def get_geocoding_provider() -> GeocodingProvider:
    name = getattr(settings, "GEOCODING_PROVIDER", "photon")
    if name == PhotonGeocodingProvider.name:
        return PhotonGeocodingProvider(
            base_url=settings.PHOTON_BASE_URL,
            api_key=settings.PHOTON_API_KEY,
            language=settings.GEOCODING_LANGUAGE,
        )
    if name == NominatimGeocodingProvider.name:
        return NominatimGeocodingProvider(
            base_url=settings.NOMINATIM_BASE_URL,
            user_agent=settings.GEOCODING_USER_AGENT,
            language=settings.GEOCODING_LANGUAGE,
        )
    raise ProviderConfigurationError(name, f"Unsupported geocoding provider '{name}'.")
