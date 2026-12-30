"""UTC time helpers.  All datetimes crossing module boundaries are timezone-aware UTC."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

UTC = timezone.utc


def utcnow() -> datetime:
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    """Attach UTC to naive datetimes and convert aware ones to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def floor_to_hour(value: datetime) -> datetime:
    utc_value = ensure_utc(value)
    return utc_value.replace(minute=0, second=0, microsecond=0)


def ceil_to_hour(value: datetime) -> datetime:
    utc_value = ensure_utc(value)
    floored = floor_to_hour(utc_value)
    return floored if floored == utc_value else floored + timedelta(hours=1)


def to_iso_utc(value: datetime | None) -> str | None:
    if value is None:
        return None
    return ensure_utc(value).isoformat().replace("+00:00", "Z")
