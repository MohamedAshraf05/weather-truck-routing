"""Checkpoint weather risk classification.

Combination rule (assumption A1, see README): the overall risk of a
checkpoint is the **most severe** of its applicable condition classifications
(wind after load adjustment, rain, snow).  No averaging or weighting between
conditions is applied.  The load-unaware classification is preserved as
``base_risk_level`` for transparency.
"""

from __future__ import annotations

from dataclasses import dataclass

from apps.risk_engine.bands import to_decimal
from apps.risk_engine.levels import RiskLevel, max_risk
from apps.risk_engine.services.load_risk_service import LoadRiskService
from apps.risk_engine.services.rain_risk_service import RainRiskService
from apps.risk_engine.services.snow_risk_service import SnowRiskService
from apps.risk_engine.services.wind_risk_service import WindRiskService

MISSING_WEATHER_BASIS = "missing_weather"
CONDITION_NAMES: tuple[str, ...] = ("wind", "rain", "snow")


@dataclass(frozen=True)
class WeatherValues:
    """Weather values in canonical units (mph, inches/hour, inches/hour)."""

    wind_speed_mph: float | str
    rain_inches_per_hour: float | str
    snow_inches_per_hour: float | str


@dataclass(frozen=True)
class RiskAssessment:
    wind_risk: RiskLevel | None
    wind_risk_with_load: RiskLevel | None
    rain_risk: RiskLevel | None
    snow_risk: RiskLevel | None
    base_risk_level: RiskLevel
    risk_level: RiskLevel
    load_rule_applied: str | None
    load_rule_reason: str | None
    risk_basis: tuple[str, ...]
    base_risk_basis: tuple[str, ...]

    @property
    def missing_weather(self) -> bool:
        return self.risk_basis == (MISSING_WEATHER_BASIS,)

    @property
    def wind_risk_adjusted_by_load(self) -> bool:
        return (
            self.wind_risk is not None
            and self.wind_risk_with_load is not None
            and self.wind_risk_with_load != self.wind_risk
        )


class RiskCalculator:
    """Pure, deterministic weather risk classification."""

    @staticmethod
    def classify_wind(wind_speed_mph) -> RiskLevel:
        return WindRiskService.classify(wind_speed_mph)

    @staticmethod
    def classify_rain(rain_inches_per_hour) -> RiskLevel:
        return RainRiskService.classify(rain_inches_per_hour)

    @staticmethod
    def classify_snow(snow_inches_per_hour) -> RiskLevel:
        return SnowRiskService.classify(snow_inches_per_hour)

    @classmethod
    def assess(cls, weather: WeatherValues, load_weight_lbs) -> RiskAssessment:
        wind = to_decimal(weather.wind_speed_mph, "wind_speed_mph")
        rain = to_decimal(weather.rain_inches_per_hour, "rain_inches_per_hour")
        snow = to_decimal(weather.snow_inches_per_hour, "snow_inches_per_hour")
        if wind < 0 or rain < 0 or snow < 0:
            raise ValueError("Weather values must be non-negative.")

        wind_risk = cls.classify_wind(wind)
        rain_risk = cls.classify_rain(rain)
        snow_risk = cls.classify_snow(snow)

        adjustment = LoadRiskService.apply(wind, load_weight_lbs, base_level=wind_risk)

        final_by_condition = {
            "wind": adjustment.adjusted_level,
            "rain": rain_risk,
            "snow": snow_risk,
        }
        base_by_condition = {
            "wind": wind_risk,
            "rain": rain_risk,
            "snow": snow_risk,
        }

        base_risk_level = max_risk(base_by_condition.values())
        risk_level = max_risk(final_by_condition.values())
        base_risk_basis = tuple(
            name for name in CONDITION_NAMES if base_by_condition[name] == base_risk_level
        )
        risk_basis = tuple(
            name for name in CONDITION_NAMES if final_by_condition[name] == risk_level
        )

        return RiskAssessment(
            wind_risk=wind_risk,
            wind_risk_with_load=adjustment.adjusted_level,
            rain_risk=rain_risk,
            snow_risk=snow_risk,
            base_risk_level=base_risk_level,
            risk_level=risk_level,
            load_rule_applied=adjustment.applied_rule,
            load_rule_reason=adjustment.reason,
            risk_basis=risk_basis,
            base_risk_basis=base_risk_basis,
        )

    @classmethod
    def missing_weather_assessment(cls) -> RiskAssessment:
        """Fail-safe classification when no usable forecast data exists (A3)."""
        return RiskAssessment(
            wind_risk=None,
            wind_risk_with_load=None,
            rain_risk=None,
            snow_risk=None,
            base_risk_level=RiskLevel.NO_TRAVEL,
            risk_level=RiskLevel.NO_TRAVEL,
            load_rule_applied=None,
            load_rule_reason=None,
            risk_basis=(MISSING_WEATHER_BASIS,),
            base_risk_basis=(MISSING_WEATHER_BASIS,),
        )
