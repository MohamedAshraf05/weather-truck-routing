"""In-memory analysis drafts used before a trip is persisted."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from apps.risk_engine.services import RiskAssessment, RouteRiskAggregate
from apps.routing.services import CheckpointPlan, CheckpointPlanResult
from apps.routing.services.providers.base import RouteAlternative
from apps.weather.services.weather_provider import HourlyWeather


@dataclass
class CheckpointDraft:
    """A planned checkpoint with its matched forecast and risk assessment."""

    plan: CheckpointPlan
    matched: HourlyWeather | None
    assessment: RiskAssessment
    available: bool


@dataclass
class RouteDraft:
    """A planned route with assessed checkpoints and aggregated risk."""

    public_id: uuid.UUID
    alternative: RouteAlternative
    plan: CheckpointPlanResult
    checkpoints: list[CheckpointDraft]
    aggregate: RouteRiskAggregate

    @property
    def label(self) -> str:
        return f"Route {self.alternative.alternative_index + 1}"
