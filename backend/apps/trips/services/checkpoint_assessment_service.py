"""Classify checkpoint forecasts and aggregate route weather risk."""

from __future__ import annotations

import uuid
from datetime import datetime

from apps.risk_engine.services import (
    CheckpointRiskInput,
    RiskAggregator,
    RiskCalculator,
    WeatherValues,
)
from apps.routing.services import CheckpointPlanResult
from apps.routing.services.providers.base import RouteAlternative
from apps.trips.services.analysis_drafts import CheckpointDraft, RouteDraft
from apps.weather.services import WeatherService
from apps.weather.services.weather_provider import HourlyWeather


class CheckpointAssessmentService:
    """Turn planned route checkpoints and hourly forecasts into route drafts."""

    @classmethod
    def assess_routes(
        cls,
        planned: list[tuple[RouteAlternative, CheckpointPlanResult]],
        weather_by_key: dict[str, dict[datetime, HourlyWeather]],
        load_weight_lbs,
    ) -> list[RouteDraft]:
        drafts: list[RouteDraft] = []
        for alternative, plan in planned:
            checkpoint_drafts: list[CheckpointDraft] = []
            for checkpoint in plan.checkpoints:
                key = WeatherService.coordinate_key(checkpoint.latitude, checkpoint.longitude)
                matched = WeatherService.select_forecast(
                    weather_by_key.get(key), checkpoint.estimated_arrival_time
                )
                if matched is not None and matched.is_complete:
                    assessment = RiskCalculator.assess(
                        WeatherValues(
                            wind_speed_mph=matched.wind_speed_mph,
                            rain_inches_per_hour=matched.rain_inches_per_hour,
                            snow_inches_per_hour=matched.snow_inches_per_hour,
                        ),
                        load_weight_lbs,
                    )
                    available = True
                else:
                    assessment = RiskCalculator.missing_weather_assessment()
                    available = False
                checkpoint_drafts.append(
                    CheckpointDraft(
                        plan=checkpoint,
                        matched=matched,
                        assessment=assessment,
                        available=available,
                    )
                )

            aggregate = RiskAggregator.aggregate(
                [
                    CheckpointRiskInput(
                        risk_level=draft.assessment.risk_level,
                        represents_miles=draft.plan.represented_miles,
                        weather_available=draft.available,
                        load_rule_applied=draft.assessment.load_rule_applied,
                    )
                    for draft in checkpoint_drafts
                ]
            )
            drafts.append(
                RouteDraft(
                    public_id=uuid.uuid4(),
                    alternative=alternative,
                    plan=plan,
                    checkpoints=checkpoint_drafts,
                    aggregate=aggregate,
                )
            )
        return drafts
