"""Atomic persistence of a completed trip analysis."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import transaction

from apps.core.geo import polyline_encode
from apps.recommendations.services import RecommendationResult, RouteCandidate
from apps.routing.services import ResolvedLocation, bounds_from_geometry
from apps.routing.services.providers.base import RoutingResult
from apps.trips.models import (
    Checkpoint,
    Route,
    RouteRiskSummary,
    Trip,
    WeatherStatus,
)
from apps.trips.services.analysis_drafts import RouteDraft


class TripPersistenceService:
    """Write a Trip with its routes, checkpoints and risk summaries atomically."""

    @classmethod
    def persist(
        cls,
        *,
        origin: ResolvedLocation,
        destination: ResolvedLocation,
        departure,
        load_weight_lbs,
        checkpoint_interval_miles: int,
        routing_result: RoutingResult,
        drafts: list[RouteDraft],
        candidates_by_id: dict[str, RouteCandidate],
        recommendation: RecommendationResult,
        metadata: dict,
    ) -> Trip:
        rank_by_id = {ranking.route_id: ranking.rank for ranking in recommendation.rankings}
        details = recommendation.to_dict()
        details.pop("available", None)

        with transaction.atomic():
            trip = Trip.objects.create(
                origin_query=origin.query or "",
                origin_label=origin.label,
                origin_latitude=origin.latitude,
                origin_longitude=origin.longitude,
                origin_geocoded=origin.geocoded,
                destination_query=destination.query or "",
                destination_label=destination.label,
                destination_latitude=destination.latitude,
                destination_longitude=destination.longitude,
                destination_geocoded=destination.geocoded,
                departure_time=departure,
                load_weight_lbs=load_weight_lbs,
                checkpoint_interval_miles=checkpoint_interval_miles,
                status=(
                    Trip.Status.COMPLETED
                    if recommendation.recommended
                    else Trip.Status.NO_SAFE_ROUTE
                ),
                providers={
                    "routing": routing_result.provider,
                    "routing_profile": (
                        getattr(settings, "ORS_PROFILE", None)
                        if routing_result.provider == "openrouteservice"
                        else None
                    ),
                    "geocoding": settings.GEOCODING_PROVIDER,
                    "weather": settings.WEATHER_PROVIDER,
                },
                analysis_metadata=metadata,
                recommendation_status=recommendation.status,
                recommendation_reason=recommendation.reason,
                recommendation_decided_by=recommendation.decided_by or "",
                recommendation_details=details,
            )

            route_model_by_id: dict[str, Route] = {}
            for draft in drafts:
                alternative = draft.alternative
                aggregate = draft.aggregate
                route_id = str(draft.public_id)
                candidate = candidates_by_id[route_id]
                eta = departure + timedelta(seconds=float(alternative.duration_seconds))
                encoded_polyline = polyline_encode(
                    [(coordinate[1], coordinate[0]) for coordinate in alternative.geometry]
                )
                route = Route.objects.create(
                    public_id=draft.public_id,
                    trip=trip,
                    provider_route_id=alternative.provider_route_id,
                    alternative_index=alternative.alternative_index,
                    rank=rank_by_id.get(route_id),
                    label=draft.label,
                    is_recommended=route_id == recommendation.recommended_route_id,
                    has_no_travel_conditions=not candidate.is_eligible,
                    geometry={"type": "LineString", "coordinates": alternative.geometry},
                    encoded_polyline=encoded_polyline,
                    bounds=bounds_from_geometry(alternative.geometry),
                    distance_miles=float(alternative.distance_miles),
                    duration_seconds=float(alternative.duration_seconds),
                    eta=eta,
                    provider_summary=alternative.provider_summary,
                )
                route_model_by_id[route_id] = route

                checkpoint_rows: list[Checkpoint] = []
                for checkpoint_draft in draft.checkpoints:
                    plan_item = checkpoint_draft.plan
                    matched = checkpoint_draft.matched
                    assessment = checkpoint_draft.assessment
                    available = checkpoint_draft.available
                    checkpoint_rows.append(
                        Checkpoint(
                            route=route,
                            sequence=plan_item.sequence,
                            distance_from_origin_miles=round(plan_item.distance_from_origin_miles, 3),
                            segment_length_miles=round(plan_item.represented_miles, 6),
                            latitude=plan_item.latitude,
                            longitude=plan_item.longitude,
                            estimated_arrival_time=plan_item.estimated_arrival_time,
                            is_destination=plan_item.is_destination,
                            weather_id=matched.observation_pk if matched is not None else None,
                            weather_status=(
                                WeatherStatus.AVAILABLE if available else WeatherStatus.UNAVAILABLE
                            ),
                            forecast_timestamp=matched.forecast_time if matched is not None else None,
                            wind_speed_mph=matched.wind_speed_mph if available else None,
                            rain_inches_per_hour=matched.rain_inches_per_hour if available else None,
                            snow_inches_per_hour=matched.snow_inches_per_hour if available else None,
                            weather_code=matched.weather_code if matched is not None else None,
                            wind_risk=(
                                assessment.wind_risk.value if assessment.wind_risk else None
                            ),
                            wind_risk_with_load=(
                                assessment.wind_risk_with_load.value
                                if assessment.wind_risk_with_load
                                else None
                            ),
                            rain_risk=(
                                assessment.rain_risk.value if assessment.rain_risk else None
                            ),
                            snow_risk=(
                                assessment.snow_risk.value if assessment.snow_risk else None
                            ),
                            base_risk_level=assessment.base_risk_level.value,
                            risk_level=assessment.risk_level.value,
                            load_rule_applied=assessment.load_rule_applied or "",
                            risk_basis=list(assessment.risk_basis),
                            base_risk_basis=list(assessment.base_risk_basis),
                        )
                    )
                Checkpoint.objects.bulk_create(checkpoint_rows)

                RouteRiskSummary.objects.create(
                    route=route,
                    risk_miles={
                        level: round(value, 2) for level, value in aggregate.risk_miles.items()
                    },
                    checkpoint_counts=aggregate.checkpoint_counts,
                    total_checkpoints=aggregate.total_checkpoints,
                    average_risk_score=round(aggregate.average_risk_score, 4),
                    max_risk_level=aggregate.max_risk_level.value,
                    total_distance_miles=round(float(alternative.distance_miles), 3),
                    duration_seconds=float(alternative.duration_seconds),
                    eta=eta,
                    weather_data_complete=aggregate.weather_data_complete,
                    missing_weather_checkpoints=aggregate.missing_weather_checkpoints,
                    load_rule_adjusted_checkpoints=aggregate.load_rule_adjusted_checkpoints,
                    total_represented_miles=round(aggregate.total_represented_miles, 3),
                )

            if recommendation.recommended_route_id:
                trip.recommended_route = route_model_by_id[recommendation.recommended_route_id]
            trip.save(
                update_fields=[
                    "recommended_route",
                    "status",
                    "recommendation_status",
                    "recommendation_reason",
                    "recommendation_decided_by",
                    "recommendation_details",
                    "analysis_metadata",
                    "updated_at",
                ]
            )
        return trip
