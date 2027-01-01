from .base import (
    GeocodingProvider,
    LocationCandidate,
    RouteAlternative,
    RoutingProvider,
    RoutingResult,
)
from .nominatim import NominatimGeocodingProvider
from .openrouteservice import OpenRouteServiceRoutingProvider
from .osrm import OsrmRoutingProvider
from .photon import PhotonGeocodingProvider
from .registry import get_geocoding_provider, get_routing_provider

__all__ = [
    "GeocodingProvider",
    "LocationCandidate",
    "NominatimGeocodingProvider",
    "OpenRouteServiceRoutingProvider",
    "OsrmRoutingProvider",
    "PhotonGeocodingProvider",
    "RouteAlternative",
    "RoutingProvider",
    "RoutingResult",
    "get_geocoding_provider",
    "get_routing_provider",
]
