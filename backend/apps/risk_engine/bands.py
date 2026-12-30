"""Exact decimal classification bands shared by the condition risk services."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from apps.risk_engine.levels import RiskLevel


def to_decimal(value, field_name: str = "value") -> Decimal:
    """Convert a numeric input to ``Decimal``; reject booleans, NaN and infinity."""
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a finite number.")
    try:
        if isinstance(value, Decimal):
            result = value
        elif isinstance(value, (int, float)):
            result = Decimal(str(value))
        elif isinstance(value, str):
            result = Decimal(value.strip())
        else:
            raise ValueError(f"{field_name} must be a finite number.")
    except (InvalidOperation, ValueError, AttributeError) as exc:
        raise ValueError(f"{field_name} must be a finite number.") from exc
    if not result.is_finite():
        raise ValueError(f"{field_name} must be a finite number.")
    return result


@dataclass(frozen=True)
class RiskBand:
    """A single classification interval (bounds are optional and exact)."""

    level: RiskLevel
    lower: Decimal | None
    lower_inclusive: bool
    upper: Decimal | None
    upper_inclusive: bool

    def contains(self, value: Decimal) -> bool:
        if self.lower is not None:
            if value < self.lower:
                return False
            if value == self.lower and not self.lower_inclusive:
                return False
        if self.upper is not None:
            if value > self.upper:
                return False
            if value == self.upper and not self.upper_inclusive:
                return False
        return True


def classify_value(value, bands: tuple[RiskBand, ...], field_name: str = "value") -> RiskLevel:
    """Classify a numeric weather value into exactly one risk band."""
    numeric = to_decimal(value, field_name)
    for band in bands:
        if band.contains(numeric):
            return band.level
    # Bands cover the full non-negative number line; this is defensive only.
    raise ValueError(f"Unable to classify {field_name}={numeric}.")
