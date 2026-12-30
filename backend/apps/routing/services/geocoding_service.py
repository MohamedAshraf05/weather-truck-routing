"""Location input normalisation and geocoding with caching."""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

from apps.core.exceptions import LocationNotFoundError, RequestValidationError
from apps.core.geo import is_valid_coordinate
from apps.routing.services.providers import registry as provider_registry
from apps.routing.services.providers.base import LocationCandidate

logger = logging.getLogger("apps.routing.geocoding")


@dataclass(frozen=True)
class ResolvedLocation:
    field: str
    query: str | None
    label: str
    latitude: float
    longitude: float
    geocoded: bool


class GeocodingService:
    """Resolve an API location input (address or coordinates) to a point."""

    CACHE_KEY_PREFIX = "geocode"

    @classmethod
    def resolve(cls, location: dict, field: str) -> ResolvedLocation:
        """Resolve ``{"query", "label", "latitude", "longitude"}`` from validated input."""
        query = (location or {}).get("query")
        latitude = (location or {}).get("latitude")
        longitude = (location or {}).get("longitude")
        label = (location or {}).get("label")

        if query:
            candidate = cls.geocode(query, field=field)
            return ResolvedLocation(
                field=field,
                query=query,
                label=(label or candidate.label or query)[:255],
                latitude=candidate.latitude,
                longitude=candidate.longitude,
                geocoded=True,
            )

        if latitude is None or longitude is None or not is_valid_coordinate(latitude, longitude):
            raise RequestValidationError({field: ["Provide an address or valid coordinates."]})

        return ResolvedLocation(
            field=field,
            query=None,
            label=(label or f"{float(latitude):.5f}, {float(longitude):.5f}")[:255],
            latitude=float(latitude),
            longitude=float(longitude),
            geocoded=False,
        )

    @classmethod
    def geocode(cls, query: str, *, field: str | None = None) -> LocationCandidate:
        normalised_query = " ".join(query.split())
        provider = provider_registry.get_geocoding_provider()

        cache_key = cls._cache_key(provider.name, normalised_query)
        cached = cache.get(cache_key)
        if cached is not None:
            logger.info(
                "geocoding.cache_hit",
                extra={"event": "geocoding_cache_hit", "provider": provider.name},
            )
            return LocationCandidate(**cached)

        candidates = provider.search(normalised_query, limit=1)
        if not candidates:
            raise LocationNotFoundError(normalised_query, field=field)

        best = candidates[0]
        cache.set(
            cache_key,
            {"label": best.label, "latitude": best.latitude, "longitude": best.longitude},
            timeout=int(getattr(settings, "GEOCODING_CACHE_TTL_SECONDS", 86400)),
        )
        logger.info(
            "geocoding.resolved",
            extra={"event": "geocoding_resolved", "provider": provider.name},
        )
        return best

    @classmethod
    def _cache_key(cls, provider_name: str, query: str) -> str:
        digest = hashlib.sha1(f"{provider_name}:{query.lower()}".encode("utf-8")).hexdigest()
        return f"{cls.CACHE_KEY_PREFIX}:{digest}"
