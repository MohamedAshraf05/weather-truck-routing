"""Schema serializer for the uniform API error envelope."""

from __future__ import annotations

from rest_framework import serializers


class ErrorEnvelopeSerializer(serializers.Serializer):
    error = serializers.DictField(
        help_text="{'code': str, 'message': str, 'details': object}",
    )
