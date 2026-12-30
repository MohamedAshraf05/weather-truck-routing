"""Shared serializers used for OpenAPI documentation."""

from .error_envelope_serializer import ErrorEnvelopeSerializer
from .health_check_serializer import HealthCheckSerializer

__all__ = ["ErrorEnvelopeSerializer", "HealthCheckSerializer"]
