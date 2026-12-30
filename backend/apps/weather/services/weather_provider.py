"""Weather provider contract and canonical weather dataclasses."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

from apps.core.geo import GeoPoint


@dataclass(frozen=True)
class HourlyWeather:
    """Weather at one hourly slot in canonical units.

    ``wind_speed_mph``, ``rain_inches_per_hour`` and ``snow_inches_per_hour``
    are ``None`` when the provider did not report a value.  ``None`` is never
    coerced to zero.  ``observation_pk`` links to the persisted
    :class:`apps.weather.models.WeatherObservation` when available.
    """

    forecast_time: datetime
    wind_speed_mph: float | None
    rain_inches_per_hour: float | None
    snow_inches_per_hour: float | None
    weather_code: int | None = None
    observation_pk: int | None = None

    def __post_init__(self) -> None:
        for value in (self.wind_speed_mph, self.rain_inches_per_hour, self.snow_inches_per_hour):
            if value is not None and not (isinstance(value, (int, float)) and math.isfinite(value)):
                raise ValueError("Weather values must be finite numbers or None.")

    @property
    def is_complete(self) -> bool:
        """True only when wind, rain and snow are all present."""
        return (
            self.wind_speed_mph is not None
            and self.rain_inches_per_hour is not None
            and self.snow_inches_per_hour is not None
        )

    @property
    def missing_fields(self) -> tuple[str, ...]:
        fields = []
        if self.wind_speed_mph is None:
            fields.append("wind_speed_mph")
        if self.rain_inches_per_hour is None:
            fields.append("rain_inches_per_hour")
        if self.snow_inches_per_hour is None:
            fields.append("snow_inches_per_hour")
        return tuple(fields)

    def with_observation_pk(self, observation_pk: int | None) -> "HourlyWeather":
        return HourlyWeather(
            forecast_time=self.forecast_time,
            wind_speed_mph=self.wind_speed_mph,
            rain_inches_per_hour=self.rain_inches_per_hour,
            snow_inches_per_hour=self.snow_inches_per_hour,
            weather_code=self.weather_code,
            observation_pk=observation_pk,
        )


@dataclass(frozen=True)
class WeatherPoint:
    """A coordinate to fetch forecasts for, keyed by its rounded coordinate key."""

    key: str
    latitude: float
    longitude: float

    @property
    def geo_point(self) -> GeoPoint:
        return GeoPoint(latitude=self.latitude, longitude=self.longitude)


class WeatherProvider(ABC):
    name: str = "unknown"

    @abstractmethod
    def fetch_hourly(
        self,
        points: list[WeatherPoint],
        start: datetime,
        end: datetime,
    ) -> dict[str, dict[datetime, HourlyWeather]]:
        """Return hourly weather keyed by ``WeatherPoint.key`` then UTC timestamp.

        Timestamps absent from the provider response are omitted; values that
        are present in the response but missing are returned as ``None``.
        """
