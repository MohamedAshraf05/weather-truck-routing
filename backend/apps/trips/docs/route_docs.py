"""drf-spectacular documentation for routes, checkpoints, risk and recommendation."""

from __future__ import annotations

from drf_spectacular.utils import OpenApiResponse, extend_schema

from apps.core.serializers import ErrorEnvelopeSerializer
from apps.trips.docs.common import ROUTE_ID_PARAMETER, TRIP_ID_PARAMETER
from apps.trips.serializers import (
    RouteCheckpointsEnvelopeSerializer,
    RouteDetailSerializer,
    RouteRiskEnvelopeSerializer,
    TripRecommendationEnvelopeSerializer,
    TripRoutesSerializer,
)

list_routes_doc = extend_schema(
    tags=["Routes"],
    operation_id="v1_trips_routes_list",
    summary="List route alternatives of a trip with risk summaries",
    parameters=[TRIP_ID_PARAMETER],
    responses={
        200: TripRoutesSerializer,
        404: OpenApiResponse(ErrorEnvelopeSerializer, description="Trip not found."),
    },
)

retrieve_route_doc = extend_schema(
    tags=["Routes"],
    operation_id="v1_trips_routes_retrieve",
    summary="Retrieve one route with geometry, polyline, checkpoints, weather and risk summary",
    parameters=[TRIP_ID_PARAMETER, ROUTE_ID_PARAMETER],
    responses={
        200: RouteDetailSerializer,
        404: OpenApiResponse(ErrorEnvelopeSerializer, description="Trip or route not found."),
    },
)

list_checkpoints_doc = extend_schema(
    tags=["Checkpoints"],
    summary="List checkpoints of a route with ETA-matched weather and risk classification",
    parameters=[TRIP_ID_PARAMETER, ROUTE_ID_PARAMETER],
    responses={
        200: RouteCheckpointsEnvelopeSerializer,
        404: OpenApiResponse(ErrorEnvelopeSerializer, description="Trip or route not found."),
    },
)

route_risk_doc = extend_schema(
    tags=["Risk"],
    summary="Retrieve the distance-weighted risk summary of a route",
    parameters=[TRIP_ID_PARAMETER, ROUTE_ID_PARAMETER],
    responses={
        200: RouteRiskEnvelopeSerializer,
        404: OpenApiResponse(ErrorEnvelopeSerializer, description="Trip or route not found."),
    },
)

trip_recommendation_doc = extend_schema(
    tags=["Recommendation"],
    summary="Retrieve the route recommendation and ranking explanation for a trip",
    description=(
        "Returns the recommended Route ID (or `null` when every route contains No-Travel "
        "conditions, `status='no_safe_route'`), the deciding criterion, a human-readable "
        "reason, the lexicographic criteria, per-route rankings and comparisons against "
        "the recommended route."
    ),
    parameters=[TRIP_ID_PARAMETER],
    responses={
        200: TripRecommendationEnvelopeSerializer,
        404: OpenApiResponse(ErrorEnvelopeSerializer, description="Trip not found."),
    },
)
