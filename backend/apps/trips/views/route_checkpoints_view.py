"""Route checkpoints view."""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.trips.docs import list_checkpoints_doc
from apps.trips.serializers import RouteCheckpointsEnvelopeSerializer
from apps.trips.services import TripLookupService


class RouteCheckpointsView(APIView):
    """GET /api/v1/trips/{trip_id}/routes/{route_id}/checkpoints/"""

    @list_checkpoints_doc
    def get(self, request: Request, trip_id: str, route_id: str) -> Response:
        trip = TripLookupService.get_trip_or_404(trip_id)
        route = TripLookupService.get_route_or_404(trip, route_id)
        checkpoints = TripLookupService.list_route_checkpoints(route)
        payload = RouteCheckpointsEnvelopeSerializer(
            {
                "trip_id": str(trip.public_id),
                "route_id": str(route.public_id),
                "checkpoint_count": len(checkpoints),
                "checkpoints": checkpoints,
            }
        ).data
        return Response(payload)
