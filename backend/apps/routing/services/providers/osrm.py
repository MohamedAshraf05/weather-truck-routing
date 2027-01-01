"""OSRM (Open Source Routing Machine) routing provider.

Endpoint: ``GET {OSRM_BASE_URL}/route/v1/{profile}/{lon},{lat};{lon},{lat}``

This adapter targets the public OSRM demo server (``router.project-osrm.org``)
or any self-hosted OSRM instance.  It is keyless, which makes it useful for
local demos and assessment environments when an OpenRouteService key is not
available.  The public demo server is shared infrastructure and is not
intended for production traffic; configure ``ROUTING_PROVIDER=osrm`` only
where its usage policy is acceptable.

OSRM capabilities:
- ``alternatives`` accepts ``false``, ``true`` or an integer up to 3
  (the requested route count, including the primary route).
- The demo server may return fewer alternatives than requested depending on
  the road network; routes are never fabricated or duplicated.
- The public demo server uses the car profile; heavy-truck restrictions are
  not modelled by the router (the risk engine still applies load-aware
  weather rules).
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from urllib.parse import quote

from apps.core.exceptions import (
    InvalidRouteGeometryError,
    ProviderResponseError,
)
from apps.core.geo import METERS_PER_MILE, GeoPoint
from apps.core.http import ExternalApiClient
from apps.routing.services.providers.base import (
    RouteAlternative,
    RoutingProvider,
    RoutingResult,
)
from apps.routing.services.route_processing import (
    cumulative_distances_miles,
    validate_route_geometry,
)

logger = logging.getLogger("apps.routing")

MAX_ALTERNATIVE_ROUTES = 3


def _is_number(value) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


class OsrmRoutingProvider(RoutingProvider):
    name = "osrm"

    def __init__(
        self,
        *,
        base_url: str = "https://router.project-osrm.org",
        profile: str = "driving",
        client: ExternalApiClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._profile = profile or "driving"
        self._client = client or ExternalApiClient(self.name)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_routes(
        self,
        origin: GeoPoint,
        destination: GeoPoint,
        *,
        request_alternatives: int = 3,
    ) -> RoutingResult:
        requested = max(1, int(request_alternatives))
        target_count = min(requested, MAX_ALTERNATIVE_ROUTES)
        limitations: list[str] = []

        coordinates = (
            f"{origin.longitude:.6f},{origin.latitude:.6f};"
            f"{destination.longitude:.6f},{destination.latitude:.6f}"
        )
        url = f"{self._base_url}/route/v1/{quote(self._profile, safe='-_.~')}/{coordinates}"
        params = {
            "overview": "full",
            "geometries": "geojson",
            "steps": "false",
            "alternatives": str(target_count) if target_count > 1 else "false",
        }

        payload = self._client.request_json("GET", url, params=params)
        routes = self._parse_routes(payload)
        if not routes:
            raise InvalidRouteGeometryError(
                self.name, "The routing provider returned no usable routes."
            )

        unique_routes: list[RouteAlternative] = []
        seen_keys: set[str] = set()
        duplicates_removed = False
        for route in routes:
            key = self._route_fingerprint(route)
            if key in seen_keys:
                duplicates_removed = True
                continue
            seen_keys.add(key)
            unique_routes.append(
                RouteAlternative(
                    provider_route_id=route.provider_route_id,
                    alternative_index=len(unique_routes),
                    geometry=route.geometry,
                    distance_miles=route.distance_miles,
                    duration_seconds=route.duration_seconds,
                    provider_summary=route.provider_summary,
                )
            )

        if duplicates_removed:
            limitations.append(
                "The routing provider returned duplicate route geometries; duplicates were removed."
            )

        returned = len(unique_routes)
        if returned < requested:
            limitations.append(
                f"The routing provider returned {returned} of {requested} requested routes; "
                "fewer routes are returned rather than duplicating or fabricating alternatives."
            )

        logger.info(
            "routing.routes_generated",
            extra={
                "event": "routing_routes_generated",
                "provider": self.name,
                "routes_requested": requested,
                "routes_returned": returned,
            },
        )
        return RoutingResult(
            provider=self.name,
            routes=unique_routes,
            alternatives_requested=requested,
            alternatives_returned=returned,
            limitations=limitations,
        )

    # ------------------------------------------------------------------
    # Parsing helpers
    # ------------------------------------------------------------------

    def _parse_routes(self, payload) -> list[RouteAlternative]:
        if not isinstance(payload, dict):
            raise ProviderResponseError(
                self.name, "The routing provider returned an unexpected response format."
            )
        if payload.get("code") != "Ok":
            code = payload.get("code")
            detail = payload.get("message")
            message = "The routing provider did not return a successful route response"
            if code:
                message += f" (code {code})"
            if detail:
                message += f": {detail}"
            raise ProviderResponseError(self.name, f"{message}.")

        raw_routes = payload.get("routes")
        if not isinstance(raw_routes, list):
            raise ProviderResponseError(
                self.name, "The routing provider returned an unexpected response format."
            )

        routes: list[RouteAlternative] = []
        first_geometry_error: InvalidRouteGeometryError | None = None
        for index, raw_route in enumerate(raw_routes):
            try:
                routes.append(self._parse_route(raw_route, index))
            except InvalidRouteGeometryError as exc:
                logger.warning(
                    "routing.feature_rejected",
                    extra={
                        "event": "routing_feature_rejected",
                        "provider": self.name,
                        "feature_index": index,
                        "reason": exc.message,
                    },
                )
                if first_geometry_error is None:
                    first_geometry_error = exc
        if not routes and first_geometry_error is not None:
            raise first_geometry_error
        return routes

    def _parse_route(self, raw_route, index: int) -> RouteAlternative:
        if not isinstance(raw_route, dict):
            raise InvalidRouteGeometryError(self.name, "A route is not an object.")

        geometry = raw_route.get("geometry")
        coordinates = validate_route_geometry(geometry, self.name)

        distance_m = raw_route.get("distance")
        duration_s = raw_route.get("duration")
        if (
            not _is_number(distance_m)
            or not _is_number(duration_s)
            or float(distance_m) <= 0
            or float(duration_s) <= 0
        ):
            raise InvalidRouteGeometryError(
                self.name, "A route is missing a valid distance or duration."
            )

        distance_m = float(distance_m)
        duration_s = float(duration_s)
        distance_miles = distance_m / METERS_PER_MILE
        cumulative = cumulative_distances_miles(coordinates)
        if cumulative[-1] <= 0 or distance_miles <= 0:
            raise InvalidRouteGeometryError(
                self.name, "A route has a zero distance, duration or geometry length."
            )

        summary: dict = {
            "distance_meters": distance_m,
            "duration_seconds": duration_s,
            "provider_summary": {},
        }
        weight = raw_route.get("weight")
        if _is_number(weight):
            summary["provider_summary"]["weight"] = float(weight)
        if isinstance(raw_route.get("weight_name"), str):
            summary["provider_summary"]["weight_name"] = raw_route["weight_name"]
        legs = raw_route.get("legs")
        if isinstance(legs, list):
            summary["provider_summary"]["legs"] = len(legs)

        return RouteAlternative(
            provider_route_id=f"{self.name}:{index}",
            alternative_index=index,
            geometry=coordinates,
            distance_miles=distance_miles,
            duration_seconds=duration_s,
            provider_summary=summary,
        )

    @staticmethod
    def _route_fingerprint(route: RouteAlternative) -> str:
        serialized = json.dumps(
            [[round(lon, 5), round(lat, 5)] for lon, lat in route.geometry],
            separators=(",", ":"),
        )
        digest = hashlib.sha1(serialized.encode("utf-8")).hexdigest()
        return f"{digest}:{round(route.distance_miles, 3)}"
