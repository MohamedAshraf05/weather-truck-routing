"""Checkpoint representation with weather and risk blocks."""

from __future__ import annotations

from rest_framework import serializers

from apps.trips.serializers.checkpoint_risk_serializer import CheckpointRiskSerializer
from apps.trips.serializers.checkpoint_weather_serializer import CheckpointWeatherSerializer


class CheckpointSerializer(serializers.Serializer):
    sequence = serializers.IntegerField()
    distance_from_origin_miles = serializers.FloatField()
    segment_length_miles = serializers.FloatField(
        help_text="Miles represented by this checkpoint in the distance-weighted aggregation."
    )
    latitude = serializers.FloatField()
    longitude = serializers.FloatField()
    estimated_arrival_time = serializers.DateTimeField()
    is_destination = serializers.BooleanField()
    weather = CheckpointWeatherSerializer(source="*", read_only=True)
    risk = CheckpointRiskSerializer(source="*", read_only=True)
