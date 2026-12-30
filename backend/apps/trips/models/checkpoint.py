"""Checkpoint model: sampled point on a route with matched weather and risk."""

from __future__ import annotations

import uuid

from django.db import models

from apps.trips.models.trip import risk_level_choices
from apps.trips.models.weather_status import WeatherStatus


class Checkpoint(models.Model):
    route = models.ForeignKey("trips.Route", on_delete=models.CASCADE, related_name="checkpoints")

    sequence = models.PositiveSmallIntegerField()
    distance_from_origin_miles = models.FloatField()
    segment_length_miles = models.FloatField(
        help_text="Miles represented by this checkpoint (midpoint/Voronoi cell length)."
    )
    latitude = models.FloatField()
    longitude = models.FloatField()
    estimated_arrival_time = models.DateTimeField(db_index=True)
    is_destination = models.BooleanField(default=False)

    # Matched forecast slot and snapshot of its canonical values at analysis time.
    weather = models.ForeignKey(
        "weather.WeatherObservation",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="checkpoints",
    )
    weather_status = models.CharField(
        max_length=12, choices=WeatherStatus.choices, default=WeatherStatus.AVAILABLE
    )
    forecast_timestamp = models.DateTimeField(null=True, blank=True)
    wind_speed_mph = models.FloatField(null=True, blank=True)
    rain_inches_per_hour = models.FloatField(null=True, blank=True)
    snow_inches_per_hour = models.FloatField(null=True, blank=True)
    weather_code = models.IntegerField(null=True, blank=True)

    # Risk classification details (see apps.risk_engine).
    wind_risk = models.CharField(max_length=16, choices=risk_level_choices(), null=True, blank=True)
    wind_risk_with_load = models.CharField(
        max_length=16, choices=risk_level_choices(), null=True, blank=True
    )
    rain_risk = models.CharField(max_length=16, choices=risk_level_choices(), null=True, blank=True)
    snow_risk = models.CharField(max_length=16, choices=risk_level_choices(), null=True, blank=True)
    base_risk_level = models.CharField(max_length=16, choices=risk_level_choices())
    risk_level = models.CharField(max_length=16, choices=risk_level_choices(), db_index=True)
    load_rule_applied = models.CharField(max_length=64, blank=True)
    risk_basis = models.JSONField(default=list, blank=True)
    base_risk_basis = models.JSONField(default=list, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["route_id", "sequence"]
        constraints = [
            models.UniqueConstraint(
                fields=["route", "sequence"], name="uniq_checkpoint_sequence_per_route"
            )
        ]
        indexes = [
            models.Index(fields=["route", "sequence"], name="checkpoint_route_seq_idx"),
            models.Index(fields=["risk_level"], name="checkpoint_risk_level_idx"),
        ]

    def __str__(self) -> str:
        return f"Checkpoint {self.sequence} of route {self.route_id}"
