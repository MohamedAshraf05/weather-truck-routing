"""Envelope serializer for a route's checkpoints."""

from __future__ import annotations

from rest_framework import serializers

from apps.trips.serializers.checkpoint_serializer import CheckpointSerializer


class RouteCheckpointsEnvelopeSerializer(serializers.Serializer):
    trip_id = serializers.UUIDField()
    route_id = serializers.UUIDField()
    checkpoint_count = serializers.IntegerField()
    checkpoints = CheckpointSerializer(many=True)
