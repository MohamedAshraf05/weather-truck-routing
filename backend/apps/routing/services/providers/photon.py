"""HeiGIT Photon geocoding provider.

Endpoint: ``{PHOTON_BASE_URL}/api?q=...&limit=...`` with the HeiGIT API key in
the ``Authorization`` header (same key as OpenRouteService).

HeiGIT announced on 2026-12-18 that Pelias (``/pelias/v1``) is deprecated in
favour of Photon (``/photon/v1``); this provider uses the new Photon endpoint.
"""

from __future__ import annotations

from apps.core.exceptions import ProviderConfigurationError, ProviderResponseError
from apps.core.geo import is_valid_coordinate
from apps.core.http import ExternalApiClient
from apps.routing.services.providers.base import GeocodingProvider, LocationCandidate


class PhotonGeocodingProvider(GeocodingProvider):
    name = "photon"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str = "",
        language: str = "en",
        client: ExternalApiClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = (api_key or "").strip()
        self._language = language
        self._client = client or ExternalApiClient(self.name)

    def search(self, query: str, *, limit: int = 1) -> list[LocationCandidate]:
        if not self._api_key:
            raise ProviderConfigurationError(
                self.name,
                "Photon geocoding is not configured: set ORS_API_KEY (or PHOTON_API_KEY), "
                "or set GEOCODING_PROVIDER=nominatim.",
            )

        params = {
            "q": query,
            "limit": max(1, min(int(limit), 20)),
            "lang": self._language,
        }
        payload = self._client.request_json(
            "GET",
            f"{self._base_url}/api",
            params=params,
            headers={"Authorization": self._api_key},
        )

        if not isinstance(payload, dict) or not isinstance(payload.get("features"), list):
            raise ProviderResponseError(self.name, "The geocoding provider returned an unexpected response format.")

        candidates: list[LocationCandidate] = []
        for feature in payload["features"]:
            candidate = self._parse_feature(feature)
            if candidate is not None:
                candidates.append(candidate)
            if len(candidates) >= limit:
                break
        return candidates

    @staticmethod
    def _parse_feature(feature) -> LocationCandidate | None:
        if not isinstance(feature, dict):
            return None
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict):
            return None
        coordinates = geometry.get("coordinates")
        if not isinstance(coordinates, (list, tuple)) or len(coordinates) < 2:
            return None
        lon, lat = coordinates[0], coordinates[1]
        if isinstance(lon, bool) or isinstance(lat, bool):
            return None
        if not isinstance(lon, (int, float)) or not isinstance(lat, (int, float)):
            return None
        lat, lon = float(lat), float(lon)
        if not is_valid_coordinate(lat, lon):
            return None

        properties = feature.get("properties") if isinstance(feature.get("properties"), dict) else {}
        label = PhotonGeocodingProvider._build_label(properties)
        if not label:
            label = f"{lat:.5f}, {lon:.5f}"
        return LocationCandidate(label=label, latitude=lat, longitude=lon)

    @staticmethod
    def _build_label(properties: dict) -> str:
        name = str(properties.get("name") or "").strip()
        street_line = " ".join(
            str(part).strip()
            for part in (properties.get("housenumber"), properties.get("street"))
            if part
        ).strip()

        parts: list[str] = []
        if name:
            parts.append(name)
        if street_line and street_line.lower() not in name.lower():
            parts.append(street_line)
        for key in ("postcode", "city", "state", "country"):
            value = properties.get(key)
            if value is None:
                continue
            text = str(value).strip()
            if text and text not in parts:
                parts.append(text)
        return ", ".join(parts)
