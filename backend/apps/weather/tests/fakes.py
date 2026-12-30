"""Shared fake weather provider for service and API tests (no network)."""

from __future__ import annotations

from datetime import datetime, timedelta

from apps.weather.services.weather_provider import HourlyWeather, WeatherPoint, WeatherProvider


def pleasant_weather(timestamp: datetime, *, wind=10.0, rain=0.0, snow=0.0, code=0) -> HourlyWeather:
    return HourlyWeather(
        forecast_time=timestamp,
        wind_speed_mph=wind,
        rain_inches_per_hour=rain,
        snow_inches_per_hour=snow,
        weather_code=code,
    )


class FakeWeatherProvider(WeatherProvider):
    """Deterministic in-memory provider.

    ``generator(point, hour)`` returns an :class:`HourlyWeather` or ``None`` to
    omit that hour (simulating a provider horizon).  By default every hour for
    every point is pleasant weather.
    """

    name = "fake_weather"

    def __init__(self, generator=None):
        self.generator = generator or (lambda point, hour: pleasant_weather(hour))
        self.calls: list[dict] = []

    def fetch_hourly(self, points: list[WeatherPoint], start: datetime, end: datetime):
        self.calls.append(
            {
                "keys": [point.key for point in points],
                "points": list(points),
                "start": start,
                "end": end,
            }
        )
        result: dict[str, dict[datetime, HourlyWeather]] = {point.key: {} for point in points}
        hour = start
        while hour <= end:
            for point in points:
                weather = self.generator(point, hour)
                if weather is not None:
                    result[point.key][hour] = weather
            hour += timedelta(hours=1)
        return result
