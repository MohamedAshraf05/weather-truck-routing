"""Synchronous trip analysis orchestration.

Flow
----
1. Resolve origin/destination (geocode addresses, or accept coordinates).
2. Request up to three alternative routes from the routing provider.
3. Plan checkpoints along each route's real geometry with interpolated ETAs.
4. Fetch hourly forecasts (batched, cached) for every checkpoint coordinate
   covering all checkpoint ETAs.
5. Match each checkpoint ETA to the closest forecast slot and classify risk
   with the load-aware risk engine.  Missing/incomplete weather is fail-safe
   ``no_travel`` (assumption A3).
6. Aggregate distance-weighted risk miles, average risk score and counts.
7. Rank routes with the lexicographic recommendation engine.
8. Persist Trip, Route, Checkpoint, RouteRiskSummary atomically.
9. Best-effort eager heatmap corridor build (failure never fails the trip).

Only completed analyses are persisted: external provider failures abort
before any trip is written.
"""

from __future__ import annotations

import logging

from django.conf import settings

from apps.core.exceptions import DomainError, RequestValidationError
from apps.core.geo import GeoPoint, haversine_miles
from apps.core.time_utils import ensure_utc, utcnow
from apps.recommendations.services import RecommendationEngine, RouteCandidate
from apps.routing.services import (
    CheckpointPlanResult,
    CheckpointService,
    GeocodingService,
    RoutingService,
)
from apps.routing.services.providers.base import RouteAlternative
from apps.trips.methodology import METHODOLOGY_VERSION
from apps.trips.models import Trip
from apps.trips.services.checkpoint_assessment_service import CheckpointAssessmentService
from apps.trips.services.trip_persistence_service import TripPersistenceService
from apps.weather.services import WeatherService
from apps.weather.services.corridor_service import CorridorService

logger = logging.getLogger("apps.trips.analysis")

MIN_TRIP_DISTANCE_MILES = 0.05


class TripAnalysisService:
    """Coordinate geocoding, routing, weather, risk, ranking and persistence."""

    @classmethod
    def analyze(
        cls,
        *,
        origin_input: dict,
        destination_input: dict,
        departure_time,
        load_weight_lbs,
        checkpoint_interval_miles: int,
    ) -> Trip:
        departure = ensure_utc(departure_time)
        load_weight = load_weight_lbs

        origin = GeocodingService.resolve(origin_input, "origin")
        destination = GeocodingService.resolve(destination_input, "destination")
        straight_line = haversine_miles(
            origin.latitude, origin.longitude, destination.latitude, destination.longitude
        )
        if straight_line < MIN_TRIP_DISTANCE_MILES:
            raise RequestValidationError(
                {"destination": ["Origin and destination must be different locations."]}
            )

        routing_result = RoutingService.get_routes(
            GeoPoint(origin.latitude, origin.longitude),
            GeoPoint(destination.latitude, destination.longitude),
            alternatives=int(settings.NUMBER_OF_ALTERNATIVE_ROUTES),
        )

        # 1. Plan checkpoints for every route (pure geometry + ETA interpolation).
        planned: list[tuple[RouteAlternative, CheckpointPlanResult]] = []
        for alternative in routing_result.routes:
            plan = CheckpointService.build_plan(
                alternative.geometry,
                alternative.distance_miles,
                alternative.duration_seconds,
                departure,
                interval_miles=checkpoint_interval_miles,
                min_separation_miles=float(settings.TRIP_MIN_CHECKPOINT_SEPARATION_MILES),
                provider=routing_result.provider,
            )
            planned.append((alternative, plan))

        # 2. One batched weather lookup for all checkpoint coordinates/ETAs.
        all_coordinates = [
            (checkpoint.latitude, checkpoint.longitude)
            for _alternative, plan in planned
            for checkpoint in plan.checkpoints
        ]
        earliest_eta = min(
            checkpoint.estimated_arrival_time
            for _alternative, plan in planned
            for checkpoint in plan.checkpoints
        )
        latest_eta = max(
            checkpoint.estimated_arrival_time
            for _alternative, plan in planned
            for checkpoint in plan.checkpoints
        )
        weather_by_key = WeatherService.get_hourly_weather(
            all_coordinates, earliest_eta, latest_eta
        )

        # 3. Classify checkpoints and aggregate route risk.
        drafts = CheckpointAssessmentService.assess_routes(
            planned, weather_by_key, load_weight
        )

        # 4. Recommend using the distance-weighted aggregates.
        candidates: list[RouteCandidate] = [
            RouteCandidate(
                route_id=str(draft.public_id),
                alternative_index=draft.alternative.alternative_index,
                label=draft.label,
                severe_miles=round(draft.aggregate.risk_miles["severe"], 2),
                high_miles=round(draft.aggregate.risk_miles["high"], 2),
                average_risk_score=round(draft.aggregate.average_risk_score, 4),
                duration_minutes=round(draft.alternative.duration_seconds / 60.0, 2),
                no_travel_miles=round(draft.aggregate.risk_miles["no_travel"], 2),
            )
            for draft in drafts
        ]
        recommendation = RecommendationEngine.recommend(candidates)
        candidate_by_id = {candidate.route_id: candidate for candidate in candidates}

        # 5. Persist everything atomically.
        now = utcnow()
        total_missing_weather = sum(
            draft.aggregate.missing_weather_checkpoints for draft in drafts
        )
        total_load_adjusted = sum(
            draft.aggregate.load_rule_adjusted_checkpoints for draft in drafts
        )
        checkpoint_counts_by_route = {
            str(draft.public_id): len(draft.checkpoints) for draft in drafts
        }
        metadata: dict = {
            "methodology_version": METHODOLOGY_VERSION,
            "alternatives_requested": routing_result.alternatives_requested,
            "alternatives_returned": routing_result.alternatives_returned,
            "provider_limitations": list(routing_result.limitations),
            "checkpoint_counts_by_route": checkpoint_counts_by_route,
            "total_checkpoints": sum(checkpoint_counts_by_route.values()),
            "weather": {
                "provider": settings.WEATHER_PROVIDER,
                "forecast_horizon_days": int(settings.WEATHER_FORECAST_DAYS),
                "checkpoints_with_missing_weather": total_missing_weather,
                "load_rule_adjusted_checkpoints": total_load_adjusted,
            },
            "heatmap": {"status": "pending"},
        }

        trip = TripPersistenceService.persist(
            origin=origin,
            destination=destination,
            departure=departure,
            load_weight_lbs=load_weight,
            checkpoint_interval_miles=checkpoint_interval_miles,
            routing_result=routing_result,
            drafts=drafts,
            candidates_by_id=candidate_by_id,
            recommendation=recommendation,
            metadata=metadata,
        )

        # 6. Best-effort eager corridor heatmap build (never fails the trip).
        if bool(getattr(settings, "BUILD_HEATMAP_ON_TRIP_CREATE", True)):
            cls._build_heatmap_eagerly(trip, metadata)

        logger.info(
            "trips.analysis_completed",
            extra={
                "event": "trip_analysis_completed",
                "trip_id": str(trip.public_id),
                "routes": len(drafts),
                "status": trip.status,
                "recommendation_status": trip.recommendation_status,
                "missing_weather_checkpoints": total_missing_weather,
                "elapsed_ms": None,
                "started_at": now.isoformat(),
            },
        )
        return trip

    @classmethod
    def _build_heatmap_eagerly(cls, trip: Trip, metadata: dict) -> None:
        try:
            cells = CorridorService.build_for_trip(trip)
            metadata["heatmap"] = {
                "status": "ready",
                "cell_count": len(cells),
                "built_during": "trip_creation",
                "forecast_horizon_hours": 48,
            }
        except Exception as exc:  # noqa: BLE001 - heatmap is best-effort here
            error_code = exc.code if isinstance(exc, DomainError) else "heatmap_build_failed"
            logger.warning(
                "trips.heatmap_eager_build_failed",
                extra={
                    "event": "trips_heatmap_eager_build_failed",
                    "trip_id": str(trip.public_id),
                    "error_code": error_code,
                },
            )
            metadata["heatmap"] = {
                "status": "unavailable",
                "error_code": error_code,
                "message": (
                    "The heatmap could not be built during trip creation; "
                    "it will be built on first request."
                ),
                "forecast_horizon_hours": 48,
            }
        try:
            trip.analysis_metadata = metadata
            trip.save(update_fields=["analysis_metadata", "updated_at"])
        except Exception:  # pragma: no cover - defensive
            logger.exception(
                "trips.heatmap_metadata_save_failed",
                extra={
                    "event": "trips_heatmap_metadata_save_failed",
                    "trip_id": str(trip.public_id),
                },
            )
