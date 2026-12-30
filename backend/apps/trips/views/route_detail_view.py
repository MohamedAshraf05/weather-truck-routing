"""Route detail view."""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.trips.docs import retrieve_route_doc
from apps.trips.serializers import RouteDetailSerializer
from apps.trips.services import TripLookupService


class RouteDetailView(APIView):
    """GET /api/v1/trips/{trip_id}/routes/{route_id}/"""

    @retrieve_route_doc
    def get(self, request: Request, trip_id: str, route_id: str) -> Response:
        trip = TripLookupService.get_trip_or_404(trip_id)
        route = TripLookupService.get_route_or_404(trip, route_id)
        return Response(RouteDetailSerializer(route).data)
