"""Route alternative model."""

from __future__ import annotations

import uuid

from django.db import models


class Route(models.Model):
    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, db_index=True)
    trip = models.ForeignKey("trips.Trip", on_delete=models.CASCADE, related_name="routes")

    provider_route_id = models.CharField(max_length=255)
    alternative_index = models.PositiveSmallIntegerField()
    rank = models.PositiveSmallIntegerField(null=True, blank=True)
    label = models.CharField(max_length=50)
    is_recommended = models.BooleanField(default=False, db_index=True)
    has_no_travel_conditions = models.BooleanField(default=False)

    # GeoJSON LineString stored as {"type": "LineString", "coordinates": [[lon, lat], ...]}
    geometry = models.JSONField()
    encoded_polyline = models.TextField(blank=True)
    bounds = models.JSONField(default=dict, blank=True)

    distance_miles = models.FloatField()
    duration_seconds = models.FloatField()
    eta = models.DateTimeField()
    provider_summary = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["trip_id", "alternative_index"]
        constraints = [
            models.UniqueConstraint(
                fields=["trip", "alternative_index"], name="uniq_route_alternative_per_trip"
            )
        ]
        indexes = [
            models.Index(fields=["trip", "rank"], name="route_trip_rank_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.label} of trip {self.trip_id}"

    @property
    def duration_minutes(self) -> float:
        return self.duration_seconds / 60.0
