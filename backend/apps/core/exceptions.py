"""Domain exceptions and the DRF exception handler.

Every error leaving the API uses one envelope::

    {"error": {"code": "...", "message": "...", "details": {...}}}

Provider credentials are never included in exception messages or logs.
"""

from __future__ import annotations

import logging
from typing import Any

from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger("apps.core.exceptions")


# ---------------------------------------------------------------------------
# Domain errors
# ---------------------------------------------------------------------------


class DomainError(Exception):
    """Base class for expected business/domain failures."""

    http_status = status.HTTP_400_BAD_REQUEST
    default_code = "domain_error"
    default_message = "Request could not be processed."
    retry_after: float | None = None

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.code = code or self.default_code
        self.details = details or {}
        super().__init__(self.message)


class RequestValidationError(DomainError):
    """Validation failure with field-level details collected in a service."""

    http_status = status.HTTP_400_BAD_REQUEST
    default_code = "validation_error"
    default_message = "Request validation failed."

    def __init__(self, field_errors: dict[str, list[str]]) -> None:
        super().__init__(details=field_errors)


class LocationNotFoundError(DomainError):
    http_status = status.HTTP_400_BAD_REQUEST
    default_code = "location_not_found"
    default_message = "The location could not be found."

    def __init__(self, query: str, field: str | None = None) -> None:
        self.query = query
        self.field = field
        super().__init__(
            f"Could not find a location matching '{query}'. Try a more specific place name or provide coordinates.",
            details={"query": query},
        )


class ExternalProviderError(DomainError):
    """Base class for failures of external APIs (routing, geocoding, weather)."""

    http_status = status.HTTP_502_BAD_GATEWAY
    default_code = "provider_error"
    default_template = "The {provider} provider returned an error."

    def __init__(
        self,
        provider: str,
        message: str | None = None,
        *,
        code: str | None = None,
        details: dict[str, Any] | None = None,
        retry_after: float | None = None,
    ) -> None:
        self.provider = provider
        self.retry_after = retry_after
        resolved_code = code or self.default_code
        resolved_message = message or self.default_template.format(provider=provider)
        merged_details = {"provider": provider}
        if details:
            merged_details.update(details)
        super().__init__(resolved_message, code=resolved_code, details=merged_details)


class ProviderTimeoutError(ExternalProviderError):
    http_status = status.HTTP_504_GATEWAY_TIMEOUT
    default_code = "provider_timeout"
    default_template = "The {provider} provider did not respond in time."


class ProviderRateLimitError(ExternalProviderError):
    http_status = status.HTTP_503_SERVICE_UNAVAILABLE
    default_code = "provider_rate_limit"
    default_template = "The {provider} provider rate limit was reached. Please retry later."


class ProviderUnavailableError(ExternalProviderError):
    http_status = status.HTTP_503_SERVICE_UNAVAILABLE
    default_code = "provider_unavailable"
    default_template = "The {provider} provider is temporarily unavailable."


class ProviderResponseError(ExternalProviderError):
    http_status = status.HTTP_502_BAD_GATEWAY
    default_code = "provider_error"
    default_template = "The {provider} provider returned an unexpected response."


class InvalidRouteGeometryError(ExternalProviderError):
    http_status = status.HTTP_502_BAD_GATEWAY
    default_code = "invalid_route_geometry"
    default_template = "The {provider} provider returned invalid route geometry."


class ProviderConfigurationError(ExternalProviderError):
    http_status = status.HTTP_503_SERVICE_UNAVAILABLE
    default_code = "provider_not_configured"
    default_template = "The {provider} provider is not configured on the server."


# ---------------------------------------------------------------------------
# DRF exception handler
# ---------------------------------------------------------------------------


def _response(message: str, code: str, details: Any, http_status: int, headers: dict | None = None) -> Response:
    return Response(
        {"error": {"code": code, "message": message, "details": details}},
        status=http_status,
        headers=headers or {},
    )


def _detail_to_message(detail: Any) -> str:
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list):
        return "; ".join(str(item) for item in detail) or "Request failed."
    if isinstance(detail, dict):
        parts = []
        for key, value in detail.items():
            text = _detail_to_message(value)
            parts.append(text if key == "non_field_errors" else f"{key}: {text}")
        return " ".join(parts) or "Request failed."
    return str(detail)


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """Return every API error in the documented error envelope."""

    # 1. Domain errors raised by services.
    if isinstance(exc, DomainError):
        if isinstance(exc, LocationNotFoundError) and exc.field:
            return _response(
                "Request validation failed.",
                "validation_error",
                {exc.field: [exc.message]},
                status.HTTP_400_BAD_REQUEST,
            )
        headers: dict[str, str] = {}
        if exc.retry_after is not None:
            headers["Retry-After"] = str(max(1, int(exc.retry_after)))
        return _response(exc.message, exc.code, exc.details, exc.http_status, headers)

    # 2. Errors already converted to responses by DRF.
    response = drf_exception_handler(exc, context)
    if response is not None:
        if isinstance(exc, ValidationError):
            details = response.data
            if not isinstance(details, dict):
                details = {"non_field_errors": details}
            response.data = {
                "error": {
                    "code": "validation_error",
                    "message": "Request validation failed.",
                    "details": details,
                }
            }
            return response

        if isinstance(exc, Http404):
            code, message = "not_found", "Resource not found."
        else:
            code = getattr(exc, "default_code", None) or "error"
            message = _detail_to_message(response.data.get("detail") if isinstance(response.data, dict) else response.data)
        response.data = {"error": {"code": code, "message": message, "details": {}}}
        return response

    # 3. Unexpected exceptions: log with traceback, never leak internals.
    logger.exception("unhandled_exception", extra={"event": "unhandled_exception"})
    return _response(
        "An unexpected error occurred while processing the request.",
        "internal_error",
        {},
        status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
