"""Envelope serializer for a trip recommendation payload."""

from __future__ import annotations

from rest_framework import serializers


class TripRecommendationEnvelopeSerializer(serializers.Serializer):
    trip_id = serializers.UUIDField()
    recommendation = serializers.JSONField()
