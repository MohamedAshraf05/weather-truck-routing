"""Checkpoint weather observation serializer."""

from __future__ import annotations

from rest_framework import serializers


class CheckpointWeatherSerializer(serializers.Serializer):
    status = serializers.CharField(source="weather_status")
    available = serializers.SerializerMethodField()
    forecast_time = serializers.DateTimeField(source="forecast_timestamp", allow_null=True)
    wind_speed_mph = serializers.FloatField(allow_null=True)
    rain_inches_per_hour = serializers.FloatField(allow_null=True)
    snow_inches_per_hour = serializers.FloatField(allow_null=True)
    weather_code = serializers.IntegerField(allow_null=True)

    def get_available(self, obj) -> bool:
        return (
            obj.weather_status == "available"
            and obj.wind_speed_mph is not None
            and obj.rain_inches_per_hour is not None
            and obj.snow_inches_per_hour is not None
        )
