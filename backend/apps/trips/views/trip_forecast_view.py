"""Trip selected-hour corridor forecast view."""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.trips.docs import forecast_doc
from apps.trips.services import TripLookupService
from apps.weather.services import HeatmapService


class TripForecastView(APIView):
    """GET /api/v1/trips/{trip_id}/forecast/?hour_offset=N"""

    @forecast_doc
    def get(self, request: Request, trip_id: str) -> Response:
        trip = TripLookupService.get_trip_or_404(trip_id)
        hour_offset = HeatmapService.parse_hour_offset(
            request.query_params.get("hour_offset"), required=True
        )
        return Response(HeatmapService.get_forecast(trip, hour_offset))
