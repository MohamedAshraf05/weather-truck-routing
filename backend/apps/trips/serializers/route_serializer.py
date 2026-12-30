"""Route list representation with geometry and risk summary."""

from __future__ import annotations

from rest_framework import serializers

from apps.trips.serializers.route_risk_summary_serializer import RouteRiskSummarySerializer


class RouteSerializer(serializers.Serializer):
    id = serializers.UUIDField(source="public_id")
    label = serializers.CharField()
    alternative_index = serializers.IntegerField()
    provider_route_id = serializers.CharField()
    rank = serializers.IntegerField(allow_null=True)
    is_recommended = serializers.BooleanField()
    has_no_travel_conditions = serializers.BooleanField()
    distance_miles = serializers.FloatField()
    duration_seconds = serializers.FloatField()
    duration_minutes = serializers.SerializerMethodField()
    eta = serializers.DateTimeField()
    bounds = serializers.JSONField()
    geometry = serializers.JSONField(
        help_text="GeoJSON LineString with [longitude, latitude] pairs."
    )
    encoded_polyline = serializers.CharField(
        help_text="Google encoded polyline (precision 5)."
    )
    provider_summary = serializers.JSONField()
    risk_summary = RouteRiskSummarySerializer(read_only=True)

    def get_duration_minutes(self, obj) -> float:
        return round(obj.duration_seconds / 60.0, 2)
