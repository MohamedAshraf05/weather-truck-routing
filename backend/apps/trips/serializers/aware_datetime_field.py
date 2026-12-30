"""Timezone-aware ISO 8601 serializer field."""

from __future__ import annotations

from datetime import datetime, timezone as dt_timezone

from django.utils.dateparse import parse_datetime
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.time_utils import to_iso_utc


@extend_schema_field(OpenApiTypes.DATETIME)
class AwareDateTimeField(serializers.Field):
    """ISO 8601 datetime that must include an explicit timezone (offset or Z)."""

    default_error_messages = {
        "invalid": "Datetime must be a valid ISO 8601 string with a timezone offset or 'Z'.",
        "naive": "Datetime must include a timezone offset or 'Z' (naive datetimes are rejected).",
    }

    def to_internal_value(self, data) -> datetime:
        if isinstance(data, datetime):
            parsed = data
        elif isinstance(data, str):
            parsed = parse_datetime(data.strip())
            if parsed is None:
                self.fail("invalid")
        else:
            self.fail("invalid")
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            self.fail("naive")
        return parsed.astimezone(dt_timezone.utc)

    def to_representation(self, value: datetime) -> str:
        return to_iso_utc(value)
