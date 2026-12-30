"""Serializer for a resolved trip location."""

from __future__ import annotations

from rest_framework import serializers


class TripLocationSerializer(serializers.Serializer):
    query = serializers.CharField(
        allow_null=True, help_text="Original address query, if geocoded."
    )
    label = serializers.CharField()
    latitude = serializers.FloatField()
    longitude = serializers.FloatField()
    geocoded = serializers.BooleanField()
