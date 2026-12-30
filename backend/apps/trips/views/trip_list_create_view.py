"""Trip collection view: analysis submission and paginated history."""

from __future__ import annotations

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.pagination import StandardResultsPagination
from apps.trips.docs import create_trip_doc, list_trips_doc
from apps.trips.models import Trip
from apps.trips.serializers import TripCreateSerializer, TripDetailSerializer, TripListSerializer
from apps.trips.services import TripAnalysisService, TripLookupService


class TripListCreateView(APIView):
    """POST /api/v1/trips/ (analyze) and GET /api/v1/trips/ (history)."""

    @create_trip_doc
    def post(self, request: Request) -> Response:
        serializer = TripCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data

        trip = TripAnalysisService.analyze(
            origin_input=validated["origin"],
            destination_input=validated["destination"],
            departure_time=validated["departure_time"],
            load_weight_lbs=validated["load_weight_lbs"],
            checkpoint_interval_miles=validated["checkpoint_interval_miles"],
        )
        trip = TripLookupService.get_trip_or_404(trip.public_id)
        return Response(TripDetailSerializer(trip).data, status=status.HTTP_201_CREATED)

    @list_trips_doc
    def get(self, request: Request) -> Response:
        queryset = Trip.objects.select_related("recommended_route").all()
        paginator = StandardResultsPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = TripListSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)
