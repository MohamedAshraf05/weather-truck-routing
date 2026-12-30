"""Open-Meteo hourly forecast provider.

Endpoint: ``GET {OPEN_METEO_BASE_URL}/forecast`` (free non-commercial API, no
key required; a commercial customer key can be supplied through
``OPEN_METEO_API_KEY``).

Implementation notes (verified against the live API on 2026-12-29):

* Multiple coordinates are requested in one call with comma separated
  ``latitude`` / ``longitude`` parameters.  The response is a JSON list for
  multiple coordinates and a JSON object for a single coordinate.
* ``start_hour`` and ``end_hour`` (UTC, ``YYYY-MM-DDTHH:MM``) select the
  forecast window.  ``forecast_days`` is mutually exclusive with them, so it
  is not sent.
* Requested units: wind ``mp/h``, rain/showers ``mm``, snowfall ``cm``.
  Conversion happens here (providers own unit conversion): rain is
  ``(rain + showers) / 25.4`` inches/hour and snow is ``snowfall / 2.54``
  inches/hour.  ``None`` values stay ``None`` and are never treated as zero.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from django.conf import settings

from apps.core.exceptions import ProviderResponseError
from apps.core.http import ExternalApiClient
from apps.core.time_utils import ceil_to_hour, ensure_utc, floor_to_hour
from apps.weather.services.weather_provider import HourlyWeather, WeatherPoint, WeatherProvider

logger = logging.getLogger("apps.weather.open_meteo")

HOURLY_VARIABLES = "wind_speed_10m,rain,showers,snowfall,weather_code"

MM_PER_INCH = 25.4
CM_PER_INCH = 2.54
KMH_PER_MPH = 1.609344


def _as_float(value) -> float | None:
    """Return a finite float or ``None``; booleans and non-numeric are missing."""
    if value is None or isinstance(value, bool):
        return None
    if not isinstance(value, (int, float)):
        return None
    result = float(value)
    if result != result or result in (float("inf"), float("-inf")):
        return None
    return result


def _as_int(value) -> int | None:
    number = _as_float(value)
    return int(number) if number is not None else None


def _sum_optional(first: float | None, second: float | None) -> float | None:
    if first is None or second is None:
        return None
    return first + second


def _convert_wind(value: float | None, unit: str | None) -> float | None:
    if value is None:
        return None
    normalised = (unit or "").strip().lower()
    if normalised in ("mp/h", "mph"):
        return value
    if normalised in ("km/h", "kmh"):
        return value / KMH_PER_MPH
    if normalised in ("m/s", "ms"):
        return value * 2.2369362921
    if normalised in ("kn", "kt", "knots"):
        return value * 1.1507794480
    raise ProviderResponseError("open_meteo", f"Unsupported wind speed unit '{unit}'.")


def _convert_precipitation(value: float | None, unit: str | None) -> float | None:
    if value is None:
        return None
    normalised = (unit or "").strip().lower()
    if normalised in ("mm",):
        return value / MM_PER_INCH
    if normalised in ("inch", "inches", "in"):
        return value
    raise ProviderResponseError("open_meteo", f"Unsupported precipitation unit '{unit}'.")


def _convert_snowfall(value: float | None, unit: str | None) -> float | None:
    if value is None:
        return None
    normalised = (unit or "").strip().lower()
    if normalised in ("cm",):
        return value / CM_PER_INCH
    if normalised in ("inch", "inches", "in"):
        return value
    if normalised in ("mm",):
        return value / MM_PER_INCH
    raise ProviderResponseError("open_meteo", f"Unsupported snowfall unit '{unit}'.")


def _parse_provider_time(value) -> datetime | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    for candidate in (text, text.replace(" ", "T")):
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError:
            continue
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    return None


class OpenMeteoWeatherProvider(WeatherProvider):
    name = "open_meteo"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str = "",
        batch_size: int = 50,
        client: ExternalApiClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = (api_key or "").strip()
        self._batch_size = max(1, int(batch_size))
        self._client = client or ExternalApiClient(self.name)

    def fetch_hourly(
        self,
        points: list[WeatherPoint],
        start: datetime,
        end: datetime,
    ) -> dict[str, dict[datetime, HourlyWeather]]:
        start_hour = floor_to_hour(start)
        end_hour = ceil_to_hour(end)
        if end_hour < start_hour:
            return {}

        # Preserve first occurrence order and deduplicate by key.
        unique_points: list[WeatherPoint] = []
        seen: set[str] = set()
        for point in points:
            if point.key in seen:
                continue
            seen.add(point.key)
            unique_points.append(point)
        if not unique_points:
            return {}

        results: dict[str, dict[datetime, HourlyWeather]] = {}
        for offset in range(0, len(unique_points), self._batch_size):
            batch = unique_points[offset : offset + self._batch_size]
            results.update(self._fetch_batch(batch, start_hour, end_hour))
        return results

    # ------------------------------------------------------------------
    # Request / response handling
    # ------------------------------------------------------------------

    def _fetch_batch(
        self, batch: list[WeatherPoint], start_hour: datetime, end_hour: datetime
    ) -> dict[str, dict[datetime, HourlyWeather]]:
        params: dict[str, object] = {
            "latitude": ",".join(f"{point.latitude:.6f}" for point in batch),
            "longitude": ",".join(f"{point.longitude:.6f}" for point in batch),
            "hourly": HOURLY_VARIABLES,
            "wind_speed_unit": "mph",
            "timezone": "UTC",
            "start_hour": start_hour.strftime("%Y-%m-%dT%H:%M"),
            "end_hour": end_hour.strftime("%Y-%m-%dT%H:%M"),
        }
        if self._api_key:
            params["apikey"] = self._api_key

        payload = self._client.request_json("GET", f"{self._base_url}/forecast", params=params)

        if len(batch) == 1:
            items = [payload]
        else:
            if not isinstance(payload, list):
                raise ProviderResponseError(
                    self.name, "The weather provider returned an unexpected response format."
                )
            items = payload

        if len(items) != len(batch):
            raise ProviderResponseError(
                self.name,
                "The weather provider returned a different number of locations than requested.",
            )

        results: dict[str, dict[datetime, HourlyWeather]] = {}
        for point, item in zip(batch, items):
            results[point.key] = self._parse_location_payload(item)
        return results

    def _parse_location_payload(self, item) -> dict[datetime, HourlyWeather]:
        if not isinstance(item, dict):
            raise ProviderResponseError(
                self.name, "The weather provider returned an unexpected location entry."
            )
        hourly = item.get("hourly")
        if not isinstance(hourly, dict):
            raise ProviderResponseError(self.name, "The weather provider response has no hourly block.")
        times = hourly.get("time")
        if not isinstance(times, list):
            raise ProviderResponseError(self.name, "The weather provider response has no hourly times.")

        units = item.get("hourly_units") if isinstance(item.get("hourly_units"), dict) else {}
        wind_unit = units.get("wind_speed_10m", "mp/h")
        rain_unit = units.get("rain", "mm")
        showers_unit = units.get("showers", rain_unit)
        snowfall_unit = units.get("snowfall", "cm")

        wind_values = self._series(hourly, "wind_speed_10m", len(times))
        rain_values = self._series(hourly, "rain", len(times))
        shower_values = self._series(hourly, "showers", len(times))
        snow_values = self._series(hourly, "snowfall", len(times))
        code_values = self._series(hourly, "weather_code", len(times))

        series: dict[datetime, HourlyWeather] = {}
        for index, raw_time in enumerate(times):
            forecast_time = _parse_provider_time(raw_time)
            if forecast_time is None:
                continue

            wind = _convert_wind(_as_float(wind_values[index]), wind_unit)
            rain_mm = _convert_precipitation(_as_float(rain_values[index]), rain_unit)
            showers_mm = _convert_precipitation(_as_float(shower_values[index]), showers_unit)
            rain = _sum_optional(rain_mm, showers_mm)
            snow = _convert_snowfall(_as_float(snow_values[index]), snowfall_unit)
            code = _as_int(code_values[index])

            series[forecast_time] = HourlyWeather(
                forecast_time=forecast_time,
                wind_speed_mph=wind,
                rain_inches_per_hour=rain,
                snow_inches_per_hour=snow,
                weather_code=code,
            )
        return series

    @staticmethod
    def _series(hourly: dict, name: str, expected_length: int) -> list:
        values = hourly.get(name)
        if not isinstance(values, list):
            # A missing variable array means "not reported" for every hour.
            logger.warning(
                "weather.variable_missing",
                extra={"event": "weather_variable_missing", "variable": name},
            )
            return [None] * expected_length
        if len(values) < expected_length:
            return list(values) + [None] * (expected_length - len(values))
        return values[:expected_length]
