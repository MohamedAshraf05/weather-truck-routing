"""Snow-risk classification service (PDF snow thresholds).

Bands (in/hr): low < 0.5; moderate [0.5, 1.0); high [1.0, 2.0);
severe [2.0, 3.0] (3.0 inclusive); no_travel > 3.0.
"""

from __future__ import annotations

from decimal import Decimal

from apps.risk_engine.bands import RiskBand, classify_value
from apps.risk_engine.levels import RiskLevel

SNOW_LOW_MAX_IN_PER_HR = Decimal("0.5")
SNOW_MODERATE_MAX_IN_PER_HR = Decimal("1.0")
SNOW_HIGH_MAX_IN_PER_HR = Decimal("2.0")
SNOW_SEVERE_MAX_IN_PER_HR = Decimal("3.0")

SNOW_BANDS: tuple[RiskBand, ...] = (
    RiskBand(RiskLevel.LOW, None, False, SNOW_LOW_MAX_IN_PER_HR, False),
    RiskBand(RiskLevel.MODERATE, SNOW_LOW_MAX_IN_PER_HR, True, SNOW_MODERATE_MAX_IN_PER_HR, False),
    RiskBand(RiskLevel.HIGH, SNOW_MODERATE_MAX_IN_PER_HR, True, SNOW_HIGH_MAX_IN_PER_HR, False),
    RiskBand(RiskLevel.SEVERE, SNOW_HIGH_MAX_IN_PER_HR, True, SNOW_SEVERE_MAX_IN_PER_HR, True),
    RiskBand(RiskLevel.NO_TRAVEL, SNOW_SEVERE_MAX_IN_PER_HR, False, None, False),
)


def classify_snow_inches_per_hour(snow_inches_per_hour) -> RiskLevel:
    """Classify snow intensity in inches/hour using the exact PDF bands."""
    return classify_value(snow_inches_per_hour, SNOW_BANDS, "snow_inches_per_hour")


class SnowRiskService:
    """Pure service exposing snow classification."""

    @staticmethod
    def classify(snow_inches_per_hour) -> RiskLevel:
        return classify_snow_inches_per_hour(snow_inches_per_hour)
