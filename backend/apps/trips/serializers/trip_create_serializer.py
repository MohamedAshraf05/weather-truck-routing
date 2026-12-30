"""Input validation for trip submission."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from django.conf import settings
from rest_framework import serializers

from apps.core.time_utils import ensure_utc, to_iso_utc, utcnow
from apps.trips.serializers.aware_datetime_field import AwareDateTimeField
from apps.trips.serializers.location_input_field import LocationInputField


class TripCreateSerializer(serializers.Serializer):
    origin = LocationInputField(
        help_text="Origin address string, or object {latitude, longitude, label?}."
    )
    destination = LocationInputField(
        help_text="Destination address string, or object {latitude, longitude, label?}."
    )
    departure_time = AwareDateTimeField(
        help_text="Departure time as ISO 8601 with timezone, e.g. 2026-12-29T14:00:00Z."
    )
    load_weight_lbs = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal("0.01"),
        max_value=Decimal(str(settings.MAX_TRUCK_LOAD_LBS)),
        help_text="Truck load weight in pounds (greater than 0).",
    )
    checkpoint_interval_miles = serializers.IntegerField(
        required=False,
        default=settings.DEFAULT_CHECKPOINT_INTERVAL_MILES,
        help_text="Distance between checkpoints: 10, 25 or 50 miles (default 25).",
    )

    def validate_checkpoint_interval_miles(self, value: int) -> int:
        if value not in settings.CHECKPOINT_INTERVAL_CHOICES:
            allowed = ", ".join(str(item) for item in settings.CHECKPOINT_INTERVAL_CHOICES)
            raise serializers.ValidationError(f"Must be one of: {allowed}.")
        return value

    def validate_departure_time(self, value: datetime) -> datetime:
        value = ensure_utc(value)
        now = utcnow()
        tolerance = timedelta(seconds=int(settings.TRIP_DEPARTURE_PAST_TOLERANCE_SECONDS))
        if value < now - tolerance:
            raise serializers.ValidationError(
                "Departure time cannot be in the past. Submit a current or future departure time."
            )
        forecast_days = int(settings.WEATHER_FORECAST_DAYS)
        latest = now + timedelta(days=max(0, forecast_days - 1))
        if value > latest:
            raise serializers.ValidationError(
                f"Departure time is beyond the weather forecast horizon "
                f"({forecast_days} days; latest accepted is {to_iso_utc(latest)})."
            )
        return value

    def validate(self, attrs):
        origin = attrs.get("origin") or {}
        destination = attrs.get("destination") or {}
        if (
            origin.get("query")
            and destination.get("query")
            and origin["query"].lower() == destination["query"].lower()
        ):
            raise serializers.ValidationError(
                {"destination": ["Origin and destination must be different locations."]}
            )
        if (
            origin.get("latitude") is not None
            and destination.get("latitude") is not None
            and abs(origin["latitude"] - destination["latitude"]) < 1e-7
            and abs(origin["longitude"] - destination["longitude"]) < 1e-7
        ):
            raise serializers.ValidationError(
                {"destination": ["Origin and destination must be different locations."]}
            )
        return attrs
