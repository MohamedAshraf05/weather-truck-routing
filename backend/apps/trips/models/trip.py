"""Trip model: the persisted trip request and analysis outcome."""

from __future__ import annotations

import uuid

from django.db import models

from apps.risk_engine.rules import RISK_LEVELS


def risk_level_choices() -> list[tuple[str, str]]:
    return [(level.value, level.value.replace("_", " ").title()) for level in RISK_LEVELS]


def recommendation_status_choices() -> list[tuple[str, str]]:
    return [("recommended", "Recommended"), ("no_safe_route", "No safe route")]


class Trip(models.Model):
    class Status(models.TextChoices):
        COMPLETED = "completed", "Completed"
        NO_SAFE_ROUTE = "no_safe_route", "No safe route"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, db_index=True)

    # Origin / destination: original query (when geocoded) + resolved point.
    origin_query = models.CharField(max_length=300, blank=True)
    origin_label = models.CharField(max_length=255)
    origin_latitude = models.FloatField()
    origin_longitude = models.FloatField()
    destination_query = models.CharField(max_length=300, blank=True)
    destination_label = models.CharField(max_length=255)
    destination_latitude = models.FloatField()
    destination_longitude = models.FloatField()
    origin_geocoded = models.BooleanField(default=False)
    destination_geocoded = models.BooleanField(default=False)

    departure_time = models.DateTimeField(db_index=True)
    load_weight_lbs = models.DecimalField(max_digits=10, decimal_places=2)
    checkpoint_interval_miles = models.PositiveSmallIntegerField(default=25)

    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.COMPLETED, db_index=True
    )
    providers = models.JSONField(default=dict, blank=True)
    analysis_metadata = models.JSONField(default=dict, blank=True)

    recommendation_status = models.CharField(
        max_length=20, choices=recommendation_status_choices(), default="recommended"
    )
    recommendation_reason = models.TextField(blank=True)
    recommendation_decided_by = models.CharField(max_length=40, blank=True)
    recommendation_details = models.JSONField(default=dict, blank=True)
    recommended_route = models.ForeignKey(
        "trips.Route",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"], name="trip_status_created_idx"),
            models.Index(fields=["departure_time"], name="trip_departure_idx"),
        ]

    def __str__(self) -> str:
        return f"Trip {self.public_id} ({self.origin_label} -> {self.destination_label})"

    @property
    def has_recommended_route(self) -> bool:
        return self.recommended_route_id is not None
