"""OpenRouteService (HeiGIT) routing provider.

Endpoint: ``{ORS_BASE_URL}/openrouteservice/v2/directions/{profile}/geojson``

Verified provider capabilities / limitations (public hosted API, 2026):
- Profiles include ``driving-hgv`` and ``driving-car``.
- ``alternative_routes.target_count`` accepts 1..3 (including the primary
  route), so at most three routes in total can be requested.
- The public hosted API limits routes computed with ``alternative_routes`` to
  an approximated distance of 100 km.  Longer trips fall back to a single
  primary route and the limitation is reported in ``RoutingResult.limitations``.
- The legacy host ``api.openrouteservice.org`` was shut down on 2026-11-24;
  the default host is ``api.heigit.org``.
"""

from __future__ import annotations

import hashlib
import json
import logging

from django.conf import settings

from apps.core.exceptions import (
    ExternalProviderError,
    InvalidRouteGeometryError,
    ProviderConfigurationError,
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

MAX_ALTERNATIVE_ROUTES = 3  # provider hard limit (target_count maximum)


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class OpenRouteServiceRoutingProvider(RoutingProvider):
    name = "openrouteservice"

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        profile: str = "driving-hgv",
        target_count: int = 3,
        weight_factor: float = 1.4,
        share_factor: float = 0.6,
        client: ExternalApiClient | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip()
        self._base_url = base_url.rstrip("/")
        self._profile = profile
        self._target_count = max(1, min(int(target_count), MAX_ALTERNATIVE_ROUTES))
        self._weight_factor = weight_factor
        self._share_factor = share_factor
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
        if not self._api_key:
            raise ProviderConfigurationError(
                self.name,
                "The routing provider is not configured: set the ORS_API_KEY environment variable.",
            )

        requested = max(1, int(request_alternatives))
        target_count = min(requested, self._target_count, MAX_ALTERNATIVE_ROUTES)
        limitations: list[str] = []

        body = {
            "coordinates": [
                [origin.longitude, origin.latitude],
                [destination.longitude, destination.latitude],
            ],
            "instructions": False,
            "language": "en",
            "units": "m",
        }
        wants_alternatives = target_count > 1
        if wants_alternatives:
            body["alternative_routes"] = {
                "target_count": target_count,
                "weight_factor": self._weight_factor,
                "share_factor": self._share_factor,
            }

        url = f"{self._base_url}/openrouteservice/v2/directions/{self._profile}/geojson"
        headers = {"Authorization": self._api_key, "Content-Type": "application/json"}

        try:
            payload = self._client.request_json("POST", url, json_body=body, headers=headers)
        except ProviderResponseError as exc:
            if wants_alternatives and self._is_alternative_restriction_error(exc):
                logger.warning(
                    "routing.alternatives_unavailable_retrying_primary",
                    extra={
                        "event": "routing_alternatives_unavailable",
                        "provider": self.name,
                        "http_status": exc.details.get("http_status"),
                    },
                )
                body.pop("alternative_routes", None)
                payload = self._client.request_json("POST", url, json_body=body, headers=headers)
                limitations.append(
                    "The routing provider could not compute alternative routes for this trip "
                    "(hosted alternative routing is limited to an approximated distance of "
                    "100 km). Only the primary route was returned."
                )
            else:
                raise

        routes = self._parse_routes(payload)
        if not routes:
            raise InvalidRouteGeometryError(
                self.name, "The routing provider returned no usable routes."
            )

        # De-duplicate provider routes; never fabricate or copy routes.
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
        if returned < requested and not any("Only the primary route" in text for text in limitations):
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

    @staticmethod
    def _is_alternative_restriction_error(exc: ProviderResponseError) -> bool:
        message = (exc.message or "").lower()
        if exc.details.get("http_status") != 400:
            return False
        return (
            "alternative" in message
            or "approximated route distance" in message
            or "100000" in message
        )

    def _parse_routes(self, payload) -> list[RouteAlternative]:
        if not isinstance(payload, dict) or not isinstance(payload.get("features"), list):
            raise ProviderResponseError(
                self.name, "The routing provider returned an unexpected response format."
            )

        routes: list[RouteAlternative] = []
        first_geometry_error: InvalidRouteGeometryError | None = None

        for index, feature in enumerate(payload["features"]):
            try:
                routes.append(self._parse_feature(feature, index))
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

    def _parse_feature(self, feature, index: int) -> RouteAlternative:
        if not isinstance(feature, dict):
            raise InvalidRouteGeometryError(self.name, "A route feature is not an object.")

        geometry = feature.get("geometry")
        coordinates = validate_route_geometry(geometry, self.name)

        properties = feature.get("properties")
        if not isinstance(properties, dict):
            raise InvalidRouteGeometryError(self.name, "A route feature has no properties.")
        summary = properties.get("summary")
        distance_m, duration_s = self._extract_distance_and_duration(summary, properties)

        distance_miles = distance_m / METERS_PER_MILE
        # Guard against an inconsistent provider distance vs. geometry length.
        cumulative = cumulative_distances_miles(coordinates)
        if cumulative[-1] <= 0 or distance_miles <= 0 or duration_s <= 0:
            raise InvalidRouteGeometryError(
                self.name, "A route has a zero distance, duration or geometry length."
            )

        raw_id = feature.get("id")
        provider_route_id = str(raw_id) if isinstance(raw_id, (str, int)) and str(raw_id) else f"{self.name}:{index}"

        return RouteAlternative(
            provider_route_id=provider_route_id,
            alternative_index=index,
            geometry=coordinates,
            distance_miles=distance_miles,
            duration_seconds=float(duration_s),
            provider_summary={
                "distance_meters": float(distance_m),
                "duration_seconds": float(duration_s),
                "provider_summary": summary if isinstance(summary, dict) else {},
            },
        )

    def _extract_distance_and_duration(self, summary, properties) -> tuple[float, float]:
        if (
            isinstance(summary, dict)
            and _is_number(summary.get("distance"))
            and _is_number(summary.get("duration"))
            and summary["distance"] > 0
            and summary["duration"] > 0
        ):
            return float(summary["distance"]), float(summary["duration"])

        segments = properties.get("segments")
        if isinstance(segments, list) and segments:
            total_distance = 0.0
            total_duration = 0.0
            valid = True
            for segment in segments:
                if not isinstance(segment, dict):
                    valid = False
                    break
                seg_summary = segment.get("summary") if isinstance(segment.get("summary"), dict) else segment
                seg_distance = segment.get("distance", seg_summary.get("distance") if isinstance(seg_summary, dict) else None)
                seg_duration = segment.get("duration", seg_summary.get("duration") if isinstance(seg_summary, dict) else None)
                if not _is_number(seg_distance) or not _is_number(seg_duration):
                    valid = False
                    break
                total_distance += float(seg_distance)
                total_duration += float(seg_duration)
            if valid and total_distance > 0 and total_duration > 0:
                return total_distance, total_duration

        raise InvalidRouteGeometryError(
            self.name, "A route feature is missing a valid distance or duration."
        )

    @staticmethod
    def _route_fingerprint(route: RouteAlternative) -> str:
        serialized = json.dumps(
            [[round(lon, 5), round(lat, 5)] for lon, lat in route.geometry],
            separators=(",", ":"),
        )
        digest = hashlib.sha1(serialized.encode("utf-8")).hexdigest()
        return f"{digest}:{round(route.distance_miles, 3)}"
