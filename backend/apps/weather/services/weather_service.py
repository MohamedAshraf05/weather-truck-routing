"""Weather service: database-backed forecast cache and forecast matching.

Caching strategy
----------------
Hourly forecasts are persisted in :class:`WeatherObservation` keyed by
``(provider, rounded coordinate key, forecast hour)``.  A row is fresh for
``WEATHER_OBSERVATION_CACHE_TTL_MINUTES`` minutes.  Repeated checkpoint or
corridor requests for the same coordinates/hours therefore reuse database
rows and do not call the provider again.  Requests are also deduplicated
within a call: identical rounded coordinates are fetched once.

Rows with ``None`` weather values are stored too, so "fetched and missing" is
distinct from "never fetched".  Missing values are never treated as safe:
callers receive the slot (to match the closest forecast interval) and must
apply the fail-safe missing-weather policy when it is incomplete.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction

from apps.core.geo import GeoPoint, coordinate_key
from apps.core.time_utils import ceil_to_hour, ensure_utc, floor_to_hour, utcnow
from apps.weather.models import WeatherObservation
from apps.weather.services.registry import get_weather_provider
from apps.weather.services.weather_provider import HourlyWeather, WeatherPoint

logger = logging.getLogger("apps.weather.service")

# An hourly target should only match a slot within one forecast interval.
# Beyond this gap (for example when the provider returned no data for hours
# past its horizon) there is no usable forecast for the target time.
MAX_FORECAST_MATCH_GAP = timedelta(hours=1)


def _iter_hours(start: datetime, end: datetime) -> list[datetime]:
    hours: list[datetime] = []
    cursor = start
    while cursor <= end:
        hours.append(cursor)
        cursor = cursor + timedelta(hours=1)
    return hours


class WeatherService:
    """Fetch, cache and match hourly forecasts in canonical units."""

    @classmethod
    def coordinate_key(cls, latitude: float, longitude: float) -> str:
        precision = int(getattr(settings, "WEATHER_COORDINATE_PRECISION", 3))
        return coordinate_key(latitude, longitude, precision)

    @classmethod
    def build_points(cls, coordinates: list[GeoPoint | tuple[float, float]]) -> list[WeatherPoint]:
        """Round and deduplicate coordinates into provider ``WeatherPoint`` objects."""
        points: list[WeatherPoint] = []
        seen: set[str] = set()
        for coordinate in coordinates:
            if isinstance(coordinate, GeoPoint):
                latitude, longitude = coordinate.latitude, coordinate.longitude
            else:
                latitude, longitude = float(coordinate[0]), float(coordinate[1])
            key = cls.coordinate_key(latitude, longitude)
            if key in seen:
                continue
            seen.add(key)
            points.append(WeatherPoint(key=key, latitude=latitude, longitude=longitude))
        return points

    @classmethod
    def horizon_end(cls, now: datetime | None = None) -> datetime:
        """Last forecast hour the provider is expected to cover (UTC)."""
        reference = floor_to_hour(now or utcnow())
        return reference + timedelta(days=int(getattr(settings, "WEATHER_FORECAST_DAYS", 16)))

    @classmethod
    def get_hourly_weather(
        cls,
        coordinates: list[GeoPoint | tuple[float, float]],
        start: datetime,
        end: datetime,
    ) -> dict[str, dict[datetime, HourlyWeather]]:
        """Return hourly weather for ``coordinates`` between ``start`` and ``end``.

        Keys of the result are rounded coordinate keys; inner keys are UTC
        hourly timestamps.  Hours outside the provider horizon (or not returned
        by the provider) are simply absent.
        """
        points = cls.build_points(coordinates)
        if not points:
            return {}

        start_hour = floor_to_hour(start)
        end_hour = min(ceil_to_hour(end), cls.horizon_end())
        if end_hour < start_hour:
            return {}
        expected_hours = _iter_hours(start_hour, end_hour)

        provider = get_weather_provider()
        ttl_minutes = int(getattr(settings, "WEATHER_OBSERVATION_CACHE_TTL_MINUTES", 60))
        fresh_after = utcnow() - timedelta(minutes=max(0, ttl_minutes))

        fresh_rows = cls._load_fresh_rows(
            provider_name=provider.name,
            keys=[point.key for point in points],
            expected_hours=expected_hours,
            fresh_after=fresh_after,
        )

        keys_needing_fetch = [point for point in points if point.key not in fresh_rows]
        fetched: dict[str, dict[datetime, HourlyWeather]] = {}
        if keys_needing_fetch:
            fetched = provider.fetch_hourly(keys_needing_fetch, start_hour, end_hour)
            fetched = cls._persist_fetched(
                provider_name=provider.name,
                points=keys_needing_fetch,
                fetched=fetched,
            )

        result: dict[str, dict[datetime, HourlyWeather]] = {}
        for point in points:
            if point.key in fetched:
                result[point.key] = fetched[point.key]
            else:
                result[point.key] = fresh_rows.get(point.key, {})

        logger.info(
            "weather.hourly_resolved",
            extra={
                "event": "weather_hourly_resolved",
                "provider": provider.name,
                "locations": len(points),
                "locations_from_cache": len(points) - len(keys_needing_fetch),
                "locations_fetched": len(keys_needing_fetch),
                "hours_requested": len(expected_hours),
            },
        )
        return result

    @classmethod
    def _load_fresh_rows(
        cls,
        *,
        provider_name: str,
        keys: list[str],
        expected_hours: list[datetime],
        fresh_after: datetime,
    ) -> dict[str, dict[datetime, HourlyWeather]]:
        """Return complete fresh series for keys that have rows for every expected hour."""
        if not expected_hours:
            return {}
        rows = (
            WeatherObservation.objects.filter(
                provider=provider_name,
                coordinate_key__in=keys,
                forecast_time__gte=expected_hours[0],
                forecast_time__lte=expected_hours[-1],
                fetched_at__gte=fresh_after,
            )
            .order_by("forecast_time")
        )
        grouped: dict[str, dict[datetime, WeatherObservation]] = {}
        for row in rows:
            grouped.setdefault(row.coordinate_key, {})[ensure_utc(row.forecast_time)] = row

        expected = set(expected_hours)
        complete: dict[str, dict[datetime, HourlyWeather]] = {}
        for key, series in grouped.items():
            if not expected.issubset(series.keys()):
                continue
            complete[key] = {
                timestamp: cls._row_to_hourly(row) for timestamp, row in sorted(series.items())
            }
        return complete

    @classmethod
    def _persist_fetched(
        cls,
        *,
        provider_name: str,
        points: list[WeatherPoint],
        fetched: dict[str, dict[datetime, HourlyWeather]],
    ) -> dict[str, dict[datetime, HourlyWeather]]:
        points_by_key = {point.key: point for point in points}
        now = utcnow()
        persisted: dict[str, dict[datetime, HourlyWeather]] = {}

        with transaction.atomic():
            for key, point in points_by_key.items():
                series = fetched.get(key) or {}
                output_series: dict[datetime, HourlyWeather] = {}
                for timestamp, weather in series.items():
                    forecast_time = ensure_utc(timestamp)
                    try:
                        observation, _created = WeatherObservation.objects.update_or_create(
                            provider=provider_name,
                            coordinate_key=key,
                            forecast_time=forecast_time,
                            defaults={
                                "latitude": point.latitude,
                                "longitude": point.longitude,
                                "wind_speed_mph": weather.wind_speed_mph,
                                "rain_inches_per_hour": weather.rain_inches_per_hour,
                                "snow_inches_per_hour": weather.snow_inches_per_hour,
                                "weather_code": weather.weather_code,
                                "fetched_at": now,
                            },
                        )
                    except Exception:  # pragma: no cover - defensive DB failure
                        logger.exception(
                            "weather.persist_failed",
                            extra={"event": "weather_persist_failed", "provider": provider_name},
                        )
                        observation = None
                    output_series[forecast_time] = weather.with_observation_pk(
                        observation.pk if observation is not None else None
                    )
                persisted[key] = output_series
        return persisted

    @staticmethod
    def _row_to_hourly(row: WeatherObservation) -> HourlyWeather:
        return HourlyWeather(
            forecast_time=ensure_utc(row.forecast_time),
            wind_speed_mph=row.wind_speed_mph,
            rain_inches_per_hour=row.rain_inches_per_hour,
            snow_inches_per_hour=row.snow_inches_per_hour,
            weather_code=row.weather_code,
            observation_pk=row.pk,
        )

    @staticmethod
    def select_forecast(
        series: dict[datetime, HourlyWeather] | None,
        target_time: datetime,
        *,
        max_gap: timedelta = MAX_FORECAST_MATCH_GAP,
    ) -> HourlyWeather | None:
        """Match the closest hourly forecast slot to ``target_time``.

        Ties (equidistant slots) resolve to the later slot.  A slot more than
        ``max_gap`` away (one hour by default) is not a usable forecast for
        the target, so ``None`` is returned instead of clamping distant edge
        data onto times the provider did not cover.

        Returns the matched slot even when its values are incomplete so
        callers can apply the fail-safe missing-weather policy; ``None`` means
        no usable slot exists for that location and target time.
        """
        if not series:
            return None
        target = ensure_utc(target_time)
        best: HourlyWeather | None = None
        best_difference: timedelta | None = None
        for timestamp in sorted(series.keys()):
            candidate = series[timestamp]
            difference = abs(ensure_utc(timestamp) - target)
            if (
                best is None
                or best_difference is None
                or difference < best_difference
                or (difference == best_difference and ensure_utc(timestamp) > best.forecast_time)
            ):
                best = candidate
                best_difference = difference
        if best is None or best_difference is None or best_difference > max_gap:
            return None
        return best
