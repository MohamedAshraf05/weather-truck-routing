"""Routing service: request up to N alternatives from the configured provider."""

from __future__ import annotations

import logging

from django.conf import settings

from apps.core.exceptions import InvalidRouteGeometryError
from apps.core.geo import GeoPoint
from apps.routing.services.providers import registry as provider_registry
from apps.routing.services.providers.base import RoutingResult

logger = logging.getLogger("apps.routing")


class RoutingService:
    """Thin orchestration layer between trip analysis and routing providers."""

    @classmethod
    def get_routes(
        cls,
        origin: GeoPoint,
        destination: GeoPoint,
        *,
        alternatives: int | None = None,
    ) -> RoutingResult:
        requested = alternatives if alternatives is not None else int(
            getattr(settings, "NUMBER_OF_ALTERNATIVE_ROUTES", 3)
        )
        provider = provider_registry.get_routing_provider()
        result = provider.get_routes(origin, destination, request_alternatives=requested)

        if not result.routes:
            # Providers should raise instead; guard the service contract anyway.
            raise InvalidRouteGeometryError(
                provider.name, "The routing provider returned no usable routes."
            )

        logger.info(
            "routing.alternatives_resolved",
            extra={
                "event": "routing_alternatives_resolved",
                "provider": result.provider,
                "routes_requested": result.alternatives_requested,
                "routes_returned": result.alternatives_returned,
                "limitations": len(result.limitations),
            },
        )
        return result
