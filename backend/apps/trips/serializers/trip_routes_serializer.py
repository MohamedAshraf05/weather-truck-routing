"""Envelope serializer for a trip's route alternatives."""

from __future__ import annotations

from rest_framework import serializers

from apps.trips.serializers.route_serializer import RouteSerializer


class TripRoutesSerializer(serializers.Serializer):
    trip_id = serializers.UUIDField()
    route_count = serializers.IntegerField()
    routes = RouteSerializer(many=True)
