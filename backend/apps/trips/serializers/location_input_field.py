"""Input field accepting either an address string or explicit coordinates."""

from __future__ import annotations

import math

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.geo import is_valid_coordinate

MAX_ADDRESS_LENGTH = 300
MAX_LABEL_LENGTH = 255


@extend_schema_field(
    {
        "oneOf": [
            {"type": "string", "description": "Address or place name to geocode."},
            {
                "type": "object",
                "required": ["latitude", "longitude"],
                "properties": {
                    "latitude": {"type": "number", "minimum": -90, "maximum": 90},
                    "longitude": {"type": "number", "minimum": -180, "maximum": 180},
                    "label": {"type": "string", "maxLength": 255},
                },
            },
        ]
    }
)
class LocationInputField(serializers.Field):
    """Normalise an origin/destination input into a plain dict.

    Accepted forms::

        "Dallas, TX"
        {"latitude": 32.7767, "longitude": -96.7970, "label": "Dallas, TX"}
    """

    default_error_messages = {
        "blank": "This field may not be blank.",
        "too_long": "Address must be at most {max_length} characters long.",
        "invalid_type": (
            "Provide an address string or an object with numeric 'latitude' and 'longitude'."
        ),
        "invalid_coordinate": "Provide valid WGS84 coordinates (-90..90 latitude, -180..180 longitude).",
        "invalid_label": "Label must be a string of at most {max_length} characters.",
    }

    def to_internal_value(self, data):
        if isinstance(data, str):
            query = " ".join(data.split())
            if not query:
                self.fail("blank")
            if len(query) > MAX_ADDRESS_LENGTH:
                self.fail("too_long", max_length=MAX_ADDRESS_LENGTH)
            return {"query": query, "label": None, "latitude": None, "longitude": None}

        if isinstance(data, dict):
            if "query" in data and data.get("query") is not None:
                query = str(data.get("query")).strip()
                if query:
                    return self.to_internal_value(query)
            latitude = data.get("latitude")
            longitude = data.get("longitude")
            if latitude is None or longitude is None:
                self.fail("invalid_type")
            if (
                isinstance(latitude, bool)
                or isinstance(longitude, bool)
                or not isinstance(latitude, (int, float))
                or not isinstance(longitude, (int, float))
            ):
                self.fail("invalid_type")
            latitude, longitude = float(latitude), float(longitude)
            if not (math.isfinite(latitude) and math.isfinite(longitude)) or not is_valid_coordinate(
                latitude, longitude
            ):
                self.fail("invalid_coordinate")
            label = data.get("label")
            if label is not None:
                if not isinstance(label, str):
                    self.fail("invalid_label", max_length=MAX_LABEL_LENGTH)
                label = " ".join(label.split()) or None
                if label is not None and len(label) > MAX_LABEL_LENGTH:
                    self.fail("invalid_label", max_length=MAX_LABEL_LENGTH)
            return {"query": None, "label": label, "latitude": latitude, "longitude": longitude}

        self.fail("invalid_type")

    def to_representation(self, value):
        return value
