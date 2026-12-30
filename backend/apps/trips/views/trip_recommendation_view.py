"""Trip recommendation view."""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.trips.docs import trip_recommendation_doc
from apps.trips.serializers import (
    TripRecommendationEnvelopeSerializer,
    build_recommendation_payload,
)
from apps.trips.services import TripLookupService


class TripRecommendationView(APIView):
    """GET /api/v1/trips/{trip_id}/recommendation/"""

    @trip_recommendation_doc
    def get(self, request: Request, trip_id: str) -> Response:
        trip = TripLookupService.get_trip_or_404(trip_id)
        payload = TripRecommendationEnvelopeSerializer(
            {
                "trip_id": str(trip.public_id),
                "recommendation": build_recommendation_payload(trip),
            }
        ).data
        return Response(payload)
