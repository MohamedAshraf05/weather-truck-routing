"""Shared OpenAPI parameters and error responses for the trips API."""

from __future__ import annotations

from drf_spectacular.openapi import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter

from apps.core.serializers import ErrorEnvelopeSerializer

ERROR_RESPONSES = {
    400: ErrorEnvelopeSerializer,
    404: ErrorEnvelopeSerializer,
    429: ErrorEnvelopeSerializer,
    500: ErrorEnvelopeSerializer,
    502: ErrorEnvelopeSerializer,
    503: ErrorEnvelopeSerializer,
    504: ErrorEnvelopeSerializer,
}

TRIP_ID_PARAMETER = OpenApiParameter(
    name="trip_id",
    description="Trip public UUID (returned as `id` when the trip was created).",
    required=True,
    type=OpenApiTypes.UUID,
    location=OpenApiParameter.PATH,
)
ROUTE_ID_PARAMETER = OpenApiParameter(
    name="route_id",
    description="Route public UUID (returned as `id` in route objects).",
    required=True,
    type=OpenApiTypes.UUID,
    location=OpenApiParameter.PATH,
)
HOUR_OFFSET_QUERY_PARAMETER = OpenApiParameter(
    name="hour_offset",
    description="Forecast hour offset from departure time (integer 0-48).",
    required=False,
    type=OpenApiTypes.INT,
    location=OpenApiParameter.QUERY,
)
