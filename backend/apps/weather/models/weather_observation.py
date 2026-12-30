"""Cached hourly weather forecasts for a coordinate slot."""

from __future__ import annotations

import uuid

from django.db import models


class WeatherObservation(models.Model):
    """One provider forecast slot for a rounded coordinate at one hour (UTC).

    Rows exist even when the provider reported missing values (``None``): this
    records that the slot was fetched and unavailable, so the cache can
    distinguish "fetched and unavailable" from "never fetched".  A slot is
    usable only when wind, rain and snow are all present.
    """

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, db_index=True)
    provider = models.CharField(max_length=50)
    coordinate_key = models.CharField(max_length=64, db_index=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    forecast_time = models.DateTimeField(db_index=True)
    wind_speed_mph = models.FloatField(null=True, blank=True)
    rain_inches_per_hour = models.FloatField(null=True, blank=True)
    snow_inches_per_hour = models.FloatField(null=True, blank=True)
    weather_code = models.IntegerField(null=True, blank=True)
    fetched_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["coordinate_key", "forecast_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "coordinate_key", "forecast_time"],
                name="uniq_weather_observation_slot",
            )
        ]

    def __str__(self) -> str:
        return f"{self.provider} {self.coordinate_key} @ {self.forecast_time:%Y-%m-%dT%H:%MZ}"

    @property
    def is_complete(self) -> bool:
        return (
            self.wind_speed_mph is not None
            and self.rain_inches_per_hour is not None
            and self.snow_inches_per_hour is not None
        )
