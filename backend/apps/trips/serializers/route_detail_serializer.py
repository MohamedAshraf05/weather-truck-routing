"""Detailed route representation including checkpoints."""

from __future__ import annotations

from rest_framework import serializers

from apps.trips.serializers.checkpoint_serializer import CheckpointSerializer
from apps.trips.serializers.route_serializer import RouteSerializer


class RouteDetailSerializer(RouteSerializer):
    checkpoints = CheckpointSerializer(many=True, read_only=True)
