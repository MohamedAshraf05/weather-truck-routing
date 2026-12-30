"""Summary representation of a trip for the history list endpoint."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.trips.models import Trip
from apps.trips.serializers.payload_builders import trip_location_payload
from apps.trips.serializers.trip_location_serializer import TripLocationSerializer


class TripListSerializer(serializers.Serializer):
    id = serializers.UUIDField(source="public_id")
    status = serializers.CharField()
    origin = serializers.SerializerMethodField()
    destination = serializers.SerializerMethodField()
    departure_time = serializers.DateTimeField()
    load_weight_lbs = serializers.DecimalField(
        max_digits=10, decimal_places=2, coerce_to_string=False, read_only=True
    )
    checkpoint_interval_miles = serializers.IntegerField()
    recommendation_status = serializers.CharField()
    recommended_route_id = serializers.SerializerMethodField()
    recommended_route_label = serializers.SerializerMethodField()
    route_count = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

    @extend_schema_field(TripLocationSerializer)
    def get_origin(self, obj: Trip) -> dict:
        return trip_location_payload("origin", obj)

    @extend_schema_field(TripLocationSerializer)
    def get_destination(self, obj: Trip) -> dict:
        return trip_location_payload("destination", obj)

    def get_recommended_route_id(self, obj: Trip) -> str | None:
        return str(obj.recommended_route.public_id) if obj.recommended_route_id else None

    def get_recommended_route_label(self, obj: Trip) -> str | None:
        return obj.recommended_route.label if obj.recommended_route_id else None

    def get_route_count(self, obj: Trip) -> int:
        return obj.routes.count()
