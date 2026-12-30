"""Lookup helpers shared by trip views and services."""

from __future__ import annotations

import uuid

from django.http import Http404
from django.shortcuts import get_object_or_404

from apps.trips.models import Checkpoint, Route, Trip


class TripLookupService:
    """Resolve public UUIDs to trip/route records with consistent 404 handling."""

    @staticmethod
    def _parse_uuid(value, resource_name: str) -> uuid.UUID:
        try:
            return uuid.UUID(str(value))
        except (ValueError, AttributeError, TypeError):
            raise Http404(f"{resource_name} not found.")

    @classmethod
    def get_trip_or_404(cls, trip_id) -> Trip:
        parsed = cls._parse_uuid(trip_id, "Trip")
        queryset = Trip.objects.select_related("recommended_route").prefetch_related(
            "routes",
            "routes__risk_summary",
            "routes__checkpoints",
        )
        return get_object_or_404(queryset, public_id=parsed)

    @classmethod
    def get_route_or_404(cls, trip: Trip, route_id) -> Route:
        parsed = cls._parse_uuid(route_id, "Route")
        queryset = Route.objects.select_related("trip", "risk_summary").prefetch_related(
            "checkpoints"
        )
        return get_object_or_404(queryset, trip=trip, public_id=parsed)

    @staticmethod
    def list_route_checkpoints(route: Route) -> list[Checkpoint]:
        return list(route.checkpoints.all().order_by("sequence"))
