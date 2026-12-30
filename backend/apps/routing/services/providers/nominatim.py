"""OpenStreetMap Nominatim geocoding provider (keyless alternative).

Usage policy: https://operations.osmfoundation.org/policies/nominatim/
A descriptive ``User-Agent`` is mandatory and requests should be cached.
Results are cached by :class:`GeocodingService`.
"""

from __future__ import annotations

from apps.core.exceptions import ProviderResponseError
from apps.core.geo import is_valid_coordinate
from apps.core.http import ExternalApiClient
from apps.routing.services.providers.base import GeocodingProvider, LocationCandidate


class NominatimGeocodingProvider(GeocodingProvider):
    name = "nominatim"

    def __init__(
        self,
        *,
        base_url: str,
        user_agent: str,
        language: str = "en",
        client: ExternalApiClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._user_agent = user_agent
        self._language = language
        self._client = client or ExternalApiClient(self.name)

    def search(self, query: str, *, limit: int = 1) -> list[LocationCandidate]:
        params = {
            "q": query,
            "format": "jsonv2",
            "limit": max(1, min(int(limit), 20)),
            "addressdetails": 0,
        }
        payload = self._client.request_json(
            "GET",
            f"{self._base_url}/search",
            params=params,
            headers={
                "User-Agent": self._user_agent,
                "Accept-Language": self._language,
            },
        )
        if not isinstance(payload, list):
            raise ProviderResponseError(self.name, "The geocoding provider returned an unexpected response format.")

        candidates: list[LocationCandidate] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            try:
                lat = float(item.get("lat"))
                lon = float(item.get("lon"))
            except (TypeError, ValueError):
                continue
            if not is_valid_coordinate(lat, lon):
                continue
            label = str(item.get("display_name") or f"{lat:.5f}, {lon:.5f}").strip()
            candidates.append(LocationCandidate(label=label[:255], latitude=lat, longitude=lon))
            if len(candidates) >= limit:
                break
        return candidates
