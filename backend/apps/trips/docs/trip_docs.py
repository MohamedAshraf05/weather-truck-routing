"""drf-spectacular documentation for trip creation, listing and retrieval."""

from __future__ import annotations

from drf_spectacular.openapi import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema

from apps.core.serializers import ErrorEnvelopeSerializer
from apps.trips.docs.common import TRIP_ID_PARAMETER
from apps.trips.serializers import (
    TripCreateSerializer,
    TripDetailSerializer,
    TripListSerializer,
)

create_trip_doc = extend_schema(
    tags=["Trips"],
    summary="Submit a trip and generate the complete weather-aware route analysis",
    description=(
        "Accepts origin and destination (address strings to geocode, or explicit "
        "`{latitude, longitude, label?}` coordinates), a timezone-aware departure time, "
        "the truck load weight in pounds and an optional checkpoint interval (10, 25 or "
        "50 miles; default 25).\n\n"
        "Synchronously: geocodes inputs, requests up to 3 alternative routes from the "
        "routing provider (never duplicating routes; provider limits are reported in "
        "`analysis_metadata.provider_limitations`), plans checkpoints along each route's "
        "geometry with interpolated ETAs, fetches hourly forecasts at the checkpoint "
        "ETAs, classifies wind/rain/snow risk using the PDF thresholds and load rules, "
        "aggregates distance-weighted risk miles, ranks routes lexicographically "
        "(Severe miles, High miles, average risk score, travel time) and persists "
        "everything.\n\n"
        "An eager 0-48h corridor heatmap is built best-effort; a heatmap failure does "
        "not fail the trip and the heatmap is built lazily on first heatmap request."
    ),
    request=TripCreateSerializer,
    responses={
        201: TripDetailSerializer,
        400: OpenApiResponse(
            ErrorEnvelopeSerializer,
            description="Validation, geocoding or routing-request error.",
        ),
        429: OpenApiResponse(ErrorEnvelopeSerializer, description="API throttled."),
        502: OpenApiResponse(
            ErrorEnvelopeSerializer,
            description="External provider returned an invalid response.",
        ),
        503: OpenApiResponse(
            ErrorEnvelopeSerializer,
            description="External provider rate limited, unavailable or not configured.",
        ),
        504: OpenApiResponse(
            ErrorEnvelopeSerializer,
            description="External provider timed out.",
        ),
    },
)

list_trips_doc = extend_schema(
    tags=["Trips"],
    summary="List previously generated trips (paginated, newest first)",
    parameters=[
        OpenApiParameter(name="page", type=OpenApiTypes.INT, location=OpenApiParameter.QUERY),
        OpenApiParameter(name="page_size", type=OpenApiTypes.INT, location=OpenApiParameter.QUERY),
    ],
    responses={200: TripListSerializer(many=True), 404: ErrorEnvelopeSerializer},
)

retrieve_trip_doc = extend_schema(
    tags=["Trips"],
    summary="Retrieve a complete previously generated trip analysis",
    parameters=[TRIP_ID_PARAMETER],
    responses={
        200: TripDetailSerializer,
        404: OpenApiResponse(ErrorEnvelopeSerializer, description="Trip not found."),
    },
)
