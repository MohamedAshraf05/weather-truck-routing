"""Trip detail view."""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.trips.docs import retrieve_trip_doc
from apps.trips.serializers import TripDetailSerializer
from apps.trips.services import TripLookupService


class TripDetailView(APIView):
    """GET /api/v1/trips/{trip_id}/"""

    @retrieve_trip_doc
    def get(self, request: Request, trip_id: str) -> Response:
        trip = TripLookupService.get_trip_or_404(trip_id)
        return Response(TripDetailSerializer(trip).data)
