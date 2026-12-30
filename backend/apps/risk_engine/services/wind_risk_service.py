"""Wind-risk classification service (PDF wind thresholds).

Bands: low < 25 mph; moderate [25, 35); high [35, 45); severe [45, 55);
no_travel >= 55 mph.  Load adjustment is handled separately by
:class:`LoadRiskService` so base and adjusted wind risk remain distinct.
"""

from __future__ import annotations

from decimal import Decimal

from apps.risk_engine.bands import RiskBand, classify_value
from apps.risk_engine.levels import RiskLevel

WIND_LOW_MAX_MPH = Decimal("25")
WIND_MODERATE_MAX_MPH = Decimal("35")
WIND_HIGH_MAX_MPH = Decimal("45")
WIND_SEVERE_MAX_MPH = Decimal("55")

WIND_BANDS: tuple[RiskBand, ...] = (
    RiskBand(RiskLevel.LOW, None, False, WIND_LOW_MAX_MPH, False),
    RiskBand(RiskLevel.MODERATE, WIND_LOW_MAX_MPH, True, WIND_MODERATE_MAX_MPH, False),
    RiskBand(RiskLevel.HIGH, WIND_MODERATE_MAX_MPH, True, WIND_HIGH_MAX_MPH, False),
    RiskBand(RiskLevel.SEVERE, WIND_HIGH_MAX_MPH, True, WIND_SEVERE_MAX_MPH, False),
    RiskBand(RiskLevel.NO_TRAVEL, WIND_SEVERE_MAX_MPH, True, None, False),
)


def classify_wind_mph(wind_speed_mph) -> RiskLevel:
    """Classify a wind speed in mph using the exact PDF bands."""
    return classify_value(wind_speed_mph, WIND_BANDS, "wind_speed_mph")


class WindRiskService:
    """Pure service exposing wind classification."""

    @staticmethod
    def classify(wind_speed_mph) -> RiskLevel:
        return classify_wind_mph(wind_speed_mph)
