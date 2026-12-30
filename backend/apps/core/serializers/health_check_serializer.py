"""Schema serializer for the health-check response."""

from __future__ import annotations

from rest_framework import serializers


class HealthCheckSerializer(serializers.Serializer):
    status = serializers.CharField()
    time = serializers.DateTimeField()
    database = serializers.CharField()
    providers = serializers.DictField(child=serializers.CharField())
    configured = serializers.DictField(child=serializers.BooleanField())
    forecast_days = serializers.IntegerField()
