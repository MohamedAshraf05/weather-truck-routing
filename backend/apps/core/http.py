"""Small, reusable JSON HTTP client for external providers.

Responsibilities:
- consistent connect/read timeouts;
- bounded retries with exponential backoff for transient failures
  (timeouts, connection errors, HTTP 429 and 5xx);
- honouring ``Retry-After`` up to a configured ceiling;
- mapping failures to the domain provider exception hierarchy;
- structured logs that never contain credentials, URLs or request bodies.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import requests
from django.conf import settings

from apps.core.exceptions import (
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

logger = logging.getLogger("apps.core.http")

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def _parse_retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return None


def _extract_error_message(response: requests.Response) -> str:
    """Extract a short, safe error message from a provider response body."""
    try:
        payload = response.json()
    except ValueError:
        return f"returned HTTP {response.status_code}"

    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            parts = []
            if error.get("message"):
                parts.append(str(error["message"]))
            elif error.get("type"):
                parts.append(str(error["type"]))
            if error.get("code") is not None:
                parts.append(f"(code {error['code']})")
            if parts:
                return " ".join(parts)[:300]
        if isinstance(error, str) and error.strip():
            return f"{error.strip()[:300]} (HTTP {response.status_code})"
        for key in ("reason", "message", "detail"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return f"{value.strip()[:300]} (HTTP {response.status_code})"
    return f"returned HTTP {response.status_code}"


class ExternalApiClient:
    """Thin wrapper around :class:`requests.Session` used by all providers."""

    def __init__(
        self,
        provider: str,
        *,
        session: requests.Session | None = None,
        timeout_seconds: float | None = None,
        connect_timeout_seconds: float | None = None,
        max_retries: int | None = None,
        backoff_seconds: float | None = None,
        max_retry_after_seconds: float | None = None,
    ) -> None:
        self.provider = provider
        self._session = session or requests.Session()
        self._timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else float(getattr(settings, "EXTERNAL_HTTP_TIMEOUT_SECONDS", 20.0))
        )
        self._connect_timeout_seconds = (
            connect_timeout_seconds
            if connect_timeout_seconds is not None
            else float(getattr(settings, "EXTERNAL_HTTP_CONNECT_TIMEOUT_SECONDS", 5.0))
        )
        self._max_retries = (
            max_retries
            if max_retries is not None
            else int(getattr(settings, "EXTERNAL_HTTP_MAX_RETRIES", 2))
        )
        self._backoff_seconds = (
            backoff_seconds
            if backoff_seconds is not None
            else float(getattr(settings, "EXTERNAL_HTTP_BACKOFF_SECONDS", 0.5))
        )
        self._max_retry_after_seconds = (
            max_retry_after_seconds
            if max_retry_after_seconds is not None
            else float(getattr(settings, "EXTERNAL_HTTP_MAX_RETRY_AFTER_SECONDS", 3.0))
        )

    def close(self) -> None:
        self._session.close()

    def _timeout(self, override: float | None) -> tuple[float, float]:
        read_timeout = override if override is not None else self._timeout_seconds
        return (self._connect_timeout_seconds, read_timeout)

    def _sleep_before_retry(self, attempt: int, retry_after: float | None) -> None:
        delay = retry_after if retry_after is not None else self._backoff_seconds * (2**attempt)
        delay = min(delay, max(self._max_retry_after_seconds, 0.0))
        if delay > 0:
            time.sleep(delay)

    def request_json(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any | None = None,
        headers: dict[str, str] | None = None,
        timeout: float | None = None,
    ) -> Any:
        """Execute an HTTP request and return the decoded JSON body.

        Raises one of the ``Provider*Error`` exceptions on failure.
        """
        merged_headers = {
            "Accept": "application/json",
            "User-Agent": getattr(settings, "GEOCODING_USER_AGENT", "weather-truck-routing/1.0"),
        }
        if headers:
            merged_headers.update(headers)

        last_error: Exception | None = None

        for attempt in range(self._max_retries + 1):
            try:
                response = self._session.request(
                    method,
                    url,
                    params=params,
                    json=json_body,
                    headers=merged_headers,
                    timeout=self._timeout(timeout),
                )
            except requests.Timeout as exc:
                last_error = ProviderTimeoutError(self.provider)
                if attempt < self._max_retries:
                    self._log_retry(attempt, "timeout")
                    self._sleep_before_retry(attempt, None)
                    continue
                raise last_error from exc
            except requests.RequestException as exc:
                last_error = ProviderUnavailableError(self.provider)
                if attempt < self._max_retries:
                    self._log_retry(attempt, "connection_error")
                    self._sleep_before_retry(attempt, None)
                    continue
                raise last_error from exc

            status_code = response.status_code

            if 200 <= status_code < 300:
                try:
                    return response.json()
                except ValueError as exc:
                    raise ProviderResponseError(
                        self.provider,
                        f"The {self.provider} provider returned a non-JSON response.",
                        details={"http_status": status_code},
                    ) from exc

            retry_after = _parse_retry_after(response.headers.get("Retry-After"))

            if status_code in _RETRYABLE_STATUS_CODES and attempt < self._max_retries:
                self._log_retry(attempt, f"http_{status_code}")
                self._sleep_before_retry(attempt, retry_after)
                continue

            if status_code == 429:
                raise ProviderRateLimitError(
                    self.provider,
                    retry_after=retry_after,
                    details={"http_status": status_code},
                )

            if status_code >= 500:
                raise ProviderUnavailableError(
                    self.provider,
                    f"The {self.provider} provider returned a server error (HTTP {status_code}).",
                    details={"http_status": status_code},
                )

            message = _extract_error_message(response)
            raise ProviderResponseError(
                self.provider,
                f"The {self.provider} provider rejected the request: {message}",
                details={"http_status": status_code},
            )

        # Defensive fallback; the loop always returns or raises.
        raise last_error or ProviderUnavailableError(self.provider)

    def _log_retry(self, attempt: int, reason: str) -> None:
        logger.warning(
            "external_http_retry",
            extra={
                "event": "external_http_retry",
                "provider": self.provider,
                "attempt": attempt + 1,
                "reason": reason,
            },
        )
