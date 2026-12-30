"""Stable facade for the centralised weather risk rules.

The implementation is split into cohesive modules:

* :mod:`apps.risk_engine.levels` - risk enum, ordering and scores;
* :mod:`apps.risk_engine.bands` - exact decimal classification bands;
* :mod:`apps.risk_engine.services.wind_risk_service` / ``rain`` / ``snow`` -
  condition-specific thresholds;
* :mod:`apps.risk_engine.services.load_risk_service` - wind-only load rules.

Historical imports from ``apps.risk_engine.rules`` continue to work through
this facade.
"""

from __future__ import annotations

from apps.risk_engine.bands import RiskBand, classify_value, to_decimal
from apps.risk_engine.levels import (
    RISK_LEVEL_DESCRIPTIONS,
    RISK_LEVELS,
    RISK_SCORES,
    RiskLevel,
    max_risk,
    risk_score,
)
from apps.risk_engine.services.load_risk_service import (
    ANY_LOAD_WIND_NO_TRAVEL_MPH,
    HEAVY_LOAD_THRESHOLD_LBS,
    HEAVY_LOAD_WIND_NO_TRAVEL_LIMIT_MPH,
    HEAVY_LOAD_WIND_NO_TRAVEL_MIN_MPH,
    HEAVY_LOAD_WIND_SEVERE_LIMIT_MPH,
    HEAVY_LOAD_WIND_SEVERE_MIN_MPH,
    LOAD_RULE_ANY_LOAD_WIND_NO_TRAVEL,
    LOAD_RULE_HEAVY_LOAD_WIND_NO_TRAVEL,
    LOAD_RULE_SUPER_HEAVY_LOAD_WIND_SEVERE,
    SUPER_HEAVY_LOAD_THRESHOLD_LBS,
)
from apps.risk_engine.services.rain_risk_service import (
    RAIN_BANDS,
    RAIN_HIGH_MAX_IN_PER_HR,
    RAIN_LOW_MAX_IN_PER_HR,
    RAIN_MODERATE_MAX_IN_PER_HR,
    RAIN_SEVERE_MAX_IN_PER_HR,
    RainRiskService,
    classify_rain_inches_per_hour,
)
from apps.risk_engine.services.snow_risk_service import (
    SNOW_BANDS,
    SNOW_HIGH_MAX_IN_PER_HR,
    SNOW_LOW_MAX_IN_PER_HR,
    SNOW_MODERATE_MAX_IN_PER_HR,
    SNOW_SEVERE_MAX_IN_PER_HR,
    SnowRiskService,
    classify_snow_inches_per_hour,
)
from apps.risk_engine.services.wind_risk_service import (
    WIND_BANDS,
    WIND_HIGH_MAX_MPH,
    WIND_LOW_MAX_MPH,
    WIND_MODERATE_MAX_MPH,
    WIND_SEVERE_MAX_MPH,
    WindRiskService,
    classify_wind_mph,
)

__all__ = [
    "ANY_LOAD_WIND_NO_TRAVEL_MPH",
    "HEAVY_LOAD_THRESHOLD_LBS",
    "HEAVY_LOAD_WIND_NO_TRAVEL_LIMIT_MPH",
    "HEAVY_LOAD_WIND_NO_TRAVEL_MIN_MPH",
    "HEAVY_LOAD_WIND_SEVERE_LIMIT_MPH",
    "HEAVY_LOAD_WIND_SEVERE_MIN_MPH",
    "LOAD_RULE_ANY_LOAD_WIND_NO_TRAVEL",
    "LOAD_RULE_HEAVY_LOAD_WIND_NO_TRAVEL",
    "LOAD_RULE_SUPER_HEAVY_LOAD_WIND_SEVERE",
    "RAIN_BANDS",
    "RAIN_HIGH_MAX_IN_PER_HR",
    "RAIN_LOW_MAX_IN_PER_HR",
    "RAIN_MODERATE_MAX_IN_PER_HR",
    "RAIN_SEVERE_MAX_IN_PER_HR",
    "RISK_LEVELS",
    "RISK_LEVEL_DESCRIPTIONS",
    "RISK_SCORES",
    "RiskBand",
    "RiskLevel",
    "RainRiskService",
    "SNOW_BANDS",
    "SNOW_HIGH_MAX_IN_PER_HR",
    "SNOW_LOW_MAX_IN_PER_HR",
    "SNOW_MODERATE_MAX_IN_PER_HR",
    "SNOW_SEVERE_MAX_IN_PER_HR",
    "SUPER_HEAVY_LOAD_THRESHOLD_LBS",
    "SnowRiskService",
    "WIND_BANDS",
    "WIND_HIGH_MAX_MPH",
    "WIND_LOW_MAX_MPH",
    "WIND_MODERATE_MAX_MPH",
    "WIND_SEVERE_MAX_MPH",
    "WindRiskService",
    "classify_rain_inches_per_hour",
    "classify_snow_inches_per_hour",
    "classify_value",
    "classify_wind_mph",
    "max_risk",
    "risk_score",
    "to_decimal",
]
