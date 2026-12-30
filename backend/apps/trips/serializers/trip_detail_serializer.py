"""Complete trip analysis representation."""

from __future__ import annotations

from rest_framework import serializers

from apps.trips.methodology import ASSUMPTIONS, METHODOLOGY_VERSION
from apps.trips.models import Trip
from apps.trips.serializers.payload_builders import build_recommendation_payload
from apps.trips.serializers.route_detail_serializer import RouteDetailSerializer
from apps.trips.serializers.trip_list_serializer import TripListSerializer


class TripDetailSerializer(TripListSerializer):
    routes = RouteDetailSerializer(many=True, read_only=True)
    recommendation = serializers.SerializerMethodField()
    providers = serializers.JSONField()
    analysis_metadata = serializers.JSONField()
    assumptions = serializers.SerializerMethodField()
    methodology_version = serializers.SerializerMethodField()

    def get_recommendation(self, obj: Trip) -> dict:
        return build_recommendation_payload(obj)

    def get_assumptions(self, obj: Trip) -> list:
        return ASSUMPTIONS

    def get_methodology_version(self, obj: Trip) -> str:
        return METHODOLOGY_VERSION
