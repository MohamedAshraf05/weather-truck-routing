"""Trip route alternatives view."""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.trips.docs import list_routes_doc
from apps.trips.serializers import TripRoutesSerializer
from apps.trips.services import TripLookupService


class TripRoutesView(APIView):
    """GET /api/v1/trips/{trip_id}/routes/"""

    @list_routes_doc
    def get(self, request: Request, trip_id: str) -> Response:
        trip = TripLookupService.get_trip_or_404(trip_id)
        routes = list(trip.routes.select_related("risk_summary").order_by("alternative_index"))
        payload = TripRoutesSerializer(
            {
                "trip_id": str(trip.public_id),
                "route_count": len(routes),
                "routes": routes,
            }
        ).data
        return Response(payload)
