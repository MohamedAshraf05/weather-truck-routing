"""Route risk summary view."""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.trips.docs import route_risk_doc
from apps.trips.serializers import RouteRiskEnvelopeSerializer
from apps.trips.services import TripLookupService


class RouteRiskView(APIView):
    """GET /api/v1/trips/{trip_id}/routes/{route_id}/risks/"""

    @route_risk_doc
    def get(self, request: Request, trip_id: str, route_id: str) -> Response:
        trip = TripLookupService.get_trip_or_404(trip_id)
        route = TripLookupService.get_route_or_404(trip, route_id)
        payload = RouteRiskEnvelopeSerializer(
            {
                "trip_id": str(trip.public_id),
                "route_id": str(route.public_id),
                "risk_summary": route.risk_summary,
            }
        ).data
        return Response(payload)
