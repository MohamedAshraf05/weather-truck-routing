"""OpenAPI documentation decorators for the trips API."""

from .common import (
    HOUR_OFFSET_QUERY_PARAMETER,
    ROUTE_ID_PARAMETER,
    TRIP_ID_PARAMETER,
)
from .heatmap_docs import forecast_doc, heatmap_doc
from .route_docs import (
    list_checkpoints_doc,
    list_routes_doc,
    retrieve_route_doc,
    route_risk_doc,
    trip_recommendation_doc,
)
from .trip_docs import create_trip_doc, list_trips_doc, retrieve_trip_doc

__all__ = [
    "HOUR_OFFSET_QUERY_PARAMETER",
    "ROUTE_ID_PARAMETER",
    "TRIP_ID_PARAMETER",
    "create_trip_doc",
    "forecast_doc",
    "heatmap_doc",
    "list_checkpoints_doc",
    "list_routes_doc",
    "list_trips_doc",
    "retrieve_route_doc",
    "retrieve_trip_doc",
    "route_risk_doc",
    "trip_recommendation_doc",
]
