"""Plain-dict payload builders shared by trip serializers and views."""

from __future__ import annotations

from apps.recommendations.services import RECOMMENDATION_CRITERIA
from apps.trips.models import Trip


def trip_location_payload(prefix: str, trip: Trip) -> dict:
    """Represent a trip's origin or destination location fields."""
    return {
        "query": getattr(trip, f"{prefix}_query") or None,
        "label": getattr(trip, f"{prefix}_label"),
        "latitude": getattr(trip, f"{prefix}_latitude"),
        "longitude": getattr(trip, f"{prefix}_longitude"),
        "geocoded": bool(getattr(trip, f"{prefix}_geocoded")),
    }


def build_recommendation_payload(trip: Trip) -> dict:
    """Assemble the stored recommendation details into the API representation."""
    details = trip.recommendation_details or {}
    recommended_route = trip.recommended_route
    return {
        "status": trip.recommendation_status,
        "available": recommended_route is not None,
        "recommended_route_id": str(recommended_route.public_id) if recommended_route else None,
        "recommended_route_label": recommended_route.label if recommended_route else None,
        "decided_by": trip.recommendation_decided_by or None,
        "reason": trip.recommendation_reason,
        "criteria": details.get("criteria", list(RECOMMENDATION_CRITERIA)),
        "no_travel_route_ids": details.get("no_travel_route_ids", []),
        "all_routes_have_no_travel": details.get(
            "all_routes_have_no_travel", not bool(recommended_route)
        ),
        "rankings": details.get("rankings", []),
        "comparisons": details.get("comparisons", []),
    }
