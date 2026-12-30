"""Per-route risk aggregation model."""

from __future__ import annotations

from django.db import models

from apps.trips.models.trip import risk_level_choices


class RouteRiskSummary(models.Model):
    route = models.OneToOneField(
        "trips.Route", on_delete=models.CASCADE, related_name="risk_summary"
    )

    risk_miles = models.JSONField(default=dict)
    checkpoint_counts = models.JSONField(default=dict)
    total_checkpoints = models.PositiveSmallIntegerField()
    average_risk_score = models.FloatField()
    max_risk_level = models.CharField(max_length=16, choices=risk_level_choices())
    total_distance_miles = models.FloatField()
    duration_seconds = models.FloatField()
    eta = models.DateTimeField()
    weather_data_complete = models.BooleanField(default=True)
    missing_weather_checkpoints = models.PositiveSmallIntegerField(default=0)
    load_rule_adjusted_checkpoints = models.PositiveSmallIntegerField(default=0)
    total_represented_miles = models.FloatField()

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["route_id"]

    def __str__(self) -> str:
        return f"Risk summary for route {self.route_id}"
