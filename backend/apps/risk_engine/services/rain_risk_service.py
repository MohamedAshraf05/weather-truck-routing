"""Rain-risk classification service (PDF rain thresholds).

Bands (in/hr): low < 0.10; moderate [0.10, 0.25); high [0.25, 0.50);
severe [0.50, 1.00] (1.00 inclusive); no_travel > 1.00.
"""

from __future__ import annotations

from decimal import Decimal

from apps.risk_engine.bands import RiskBand, classify_value
from apps.risk_engine.levels import RiskLevel

RAIN_LOW_MAX_IN_PER_HR = Decimal("0.10")
RAIN_MODERATE_MAX_IN_PER_HR = Decimal("0.25")
RAIN_HIGH_MAX_IN_PER_HR = Decimal("0.50")
RAIN_SEVERE_MAX_IN_PER_HR = Decimal("1.00")

RAIN_BANDS: tuple[RiskBand, ...] = (
    RiskBand(RiskLevel.LOW, None, False, RAIN_LOW_MAX_IN_PER_HR, False),
    RiskBand(RiskLevel.MODERATE, RAIN_LOW_MAX_IN_PER_HR, True, RAIN_MODERATE_MAX_IN_PER_HR, False),
    RiskBand(RiskLevel.HIGH, RAIN_MODERATE_MAX_IN_PER_HR, True, RAIN_HIGH_MAX_IN_PER_HR, False),
    RiskBand(RiskLevel.SEVERE, RAIN_HIGH_MAX_IN_PER_HR, True, RAIN_SEVERE_MAX_IN_PER_HR, True),
    RiskBand(RiskLevel.NO_TRAVEL, RAIN_SEVERE_MAX_IN_PER_HR, False, None, False),
)


def classify_rain_inches_per_hour(rain_inches_per_hour) -> RiskLevel:
    """Classify rain intensity in inches/hour using the exact PDF bands."""
    return classify_value(rain_inches_per_hour, RAIN_BANDS, "rain_inches_per_hour")


class RainRiskService:
    """Pure service exposing rain classification."""

    @staticmethod
    def classify(rain_inches_per_hour) -> RiskLevel:
        return classify_rain_inches_per_hour(rain_inches_per_hour)
