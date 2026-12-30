"""Envelope serializer for a route's risk summary."""

from __future__ import annotations

from rest_framework import serializers

from apps.trips.serializers.route_risk_summary_serializer import RouteRiskSummarySerializer


class RouteRiskEnvelopeSerializer(serializers.Serializer):
    trip_id = serializers.UUIDField()
    route_id = serializers.UUIDField()
    risk_summary = RouteRiskSummarySerializer()
