"""Distance-weighted route risk summary serializer."""

from __future__ import annotations

from rest_framework import serializers

from apps.risk_engine.rules import risk_score


class RouteRiskSummarySerializer(serializers.Serializer):
    risk_miles = serializers.DictField(child=serializers.FloatField())
    checkpoint_counts = serializers.DictField(child=serializers.IntegerField())
    total_checkpoints = serializers.IntegerField()
    average_risk_score = serializers.FloatField()
    max_risk_level = serializers.CharField()
    max_risk_score = serializers.SerializerMethodField()
    total_distance_miles = serializers.FloatField()
    duration_seconds = serializers.FloatField()
    duration_minutes = serializers.SerializerMethodField()
    eta = serializers.DateTimeField()
    weather_data_complete = serializers.BooleanField()
    missing_weather_checkpoints = serializers.IntegerField()
    load_rule_adjusted_checkpoints = serializers.IntegerField()
    total_represented_miles = serializers.FloatField()

    def get_max_risk_score(self, obj) -> int:
        return risk_score(obj.max_risk_level)

    def get_duration_minutes(self, obj) -> float:
        return round(obj.duration_seconds / 60.0, 2)
