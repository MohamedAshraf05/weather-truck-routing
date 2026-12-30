"""Heatmap corridor cell with its raw 0-48h forecast slice.

Lives in the trips app because it is a trip-scoped artifact; this keeps the
model dependency graph acyclic (trips -> weather, never weather -> trips).
"""

from __future__ import annotations

import uuid

from django.db import models


class CorridorCell(models.Model):
    """A sampled point along/around a trip's routes with 0-48h forecasts.

    ``hours`` stores one entry per forecast offset (relative to the trip's
    departure time) with raw matched weather values in canonical units and a
    ``weather_status`` of ``available`` or ``unavailable``.  Risk
    classification is computed on read because it depends on the trip load.
    """

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, db_index=True)
    trip = models.ForeignKey("trips.Trip", on_delete=models.CASCADE, related_name="corridor_cells")
    cell_index = models.PositiveIntegerField()
    cell_key = models.CharField(max_length=64)
    latitude = models.FloatField()
    longitude = models.FloatField()
    hours = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["trip_id", "cell_index"]
        constraints = [
            models.UniqueConstraint(fields=["trip", "cell_key"], name="uniq_corridor_cell_per_trip")
        ]

    def __str__(self) -> str:
        return f"CorridorCell {self.cell_key} (trip {self.trip_id})"
