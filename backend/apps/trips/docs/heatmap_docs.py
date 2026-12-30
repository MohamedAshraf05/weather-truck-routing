"""drf-spectacular documentation for heatmap and forecast endpoints."""

from __future__ import annotations

from drf_spectacular.openapi import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema

from apps.core.serializers import ErrorEnvelopeSerializer
from apps.trips.docs.common import HOUR_OFFSET_QUERY_PARAMETER, TRIP_ID_PARAMETER

heatmap_doc = extend_schema(
    tags=["Heatmap & Forecast"],
    summary="Retrieve 0-48h corridor heatmap data (optionally for a selected hour offset)",
    description=(
        "Without `hour_offset`: returns every corridor cell with its full 0-48h series "
        "(wind/rain/snow values, availability, load-aware risk classification per hour). "
        "Cells are sampled along all routes at configurable spacing and lateral offsets "
        "(defaults: 25-mile spacing, +/-25 mile offsets), deduplicated and capped, and "
        "cached. Hours beyond the provider horizon are "
        "returned as `weather_status='unavailable'` with risk `no_travel` (no fabricated "
        "data).\n\n"
        "With `hour_offset` (0-48): returns a single snapshot for "
        "`departure_time + hour_offset hours` with risk-level counts and per-cell risk.\n\n"
        "The heatmap JSON shape is documented in the README (`GET /api/v1/trips/{id}/heatmap/`)."
    ),
    parameters=[TRIP_ID_PARAMETER, HOUR_OFFSET_QUERY_PARAMETER],
    responses={
        200: OpenApiTypes.OBJECT,
        400: OpenApiResponse(ErrorEnvelopeSerializer, description="Invalid hour_offset."),
        404: OpenApiResponse(ErrorEnvelopeSerializer, description="Trip not found."),
        502: OpenApiResponse(
            ErrorEnvelopeSerializer,
            description="Weather provider error while building the heatmap.",
        ),
        503: OpenApiResponse(
            ErrorEnvelopeSerializer, description="Weather provider unavailable/rate limited."
        ),
        504: OpenApiResponse(
            ErrorEnvelopeSerializer, description="Weather provider timed out."
        ),
    },
)

forecast_doc = extend_schema(
    tags=["Heatmap & Forecast"],
    summary="Retrieve the corridor forecast and risk classification for one hour offset",
    description=(
        "Requires `hour_offset` (integer 0-48). Returns the forecast snapshot for "
        "`departure_time + hour_offset hours`: one entry per corridor cell with matched "
        "forecast timestamp, weather values in canonical units (or null when unavailable), "
        "load-aware risk classification and a summary count of cells per risk level."
    ),
    parameters=[
        TRIP_ID_PARAMETER,
        OpenApiParameter(
            name="hour_offset",
            description="Forecast hour offset from departure time (integer 0-48).",
            required=True,
            type=OpenApiTypes.INT,
            location=OpenApiParameter.QUERY,
        ),
    ],
    responses={
        200: OpenApiTypes.OBJECT,
        400: OpenApiResponse(
            ErrorEnvelopeSerializer, description="Missing or invalid hour_offset."
        ),
        404: OpenApiResponse(ErrorEnvelopeSerializer, description="Trip not found."),
        502: OpenApiResponse(
            ErrorEnvelopeSerializer,
            description="Weather provider error while building the heatmap.",
        ),
        503: OpenApiResponse(
            ErrorEnvelopeSerializer, description="Weather provider unavailable/rate limited."
        ),
        504: OpenApiResponse(
            ErrorEnvelopeSerializer, description="Weather provider timed out."
        ),
    },
)
