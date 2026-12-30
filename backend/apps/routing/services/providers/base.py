"""Provider contracts for routing and geocoding.

Business services depend only on these dataclasses and abstract base classes,
so a provider can be replaced without touching the risk or recommendation
engines.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from apps.core.geo import GeoPoint


@dataclass(frozen=True)
class LocationCandidate:
    label: str
    latitude: float
    longitude: float


@dataclass(frozen=True)
class RouteAlternative:
    """A single route returned by a routing provider.

    ``geometry`` is a list of GeoJSON-style ``[longitude, latitude]`` pairs.
    ``distance_miles`` and ``duration_seconds`` are already converted to the
    canonical units used by the rest of the application.
    """

    provider_route_id: str
    alternative_index: int
    geometry: list[list[float]]
    distance_miles: float
    duration_seconds: float
    provider_summary: dict = field(default_factory=dict)


@dataclass(frozen=True)
class RoutingResult:
    provider: str
    routes: list[RouteAlternative]
    alternatives_requested: int
    alternatives_returned: int
    limitations: list[str] = field(default_factory=list)


class RoutingProvider(ABC):
    name: str = "unknown"

    @abstractmethod
    def get_routes(
        self,
        origin: GeoPoint,
        destination: GeoPoint,
        *,
        request_alternatives: int = 3,
    ) -> RoutingResult:
        """Return the available routes, ordered by the provider's preference."""


class GeocodingProvider(ABC):
    name: str = "unknown"

    @abstractmethod
    def search(self, query: str, *, limit: int = 1) -> list[LocationCandidate]:
        """Return candidate locations ordered by relevance (may be empty)."""
