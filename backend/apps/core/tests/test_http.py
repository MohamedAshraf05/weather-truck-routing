"""ExternalApiClient tests: retries, timeouts, rate limits, error mapping."""

from __future__ import annotations

from unittest.mock import patch

import requests
from django.test import SimpleTestCase

from apps.core.exceptions import (
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from apps.core.http import ExternalApiClient


class FakeResponse:
    def __init__(self, status_code=200, payload=None, headers=None, json_error=False):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}
        self._json_error = json_error

    def json(self):
        if self._json_error:
            raise ValueError("not json")
        return self._payload


class FakeSession:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []
        self.closed = False

    def request(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def close(self):
        self.closed = True


def build_client(session, *, max_retries=2, backoff=0.5, max_retry_after=3.0):
    return ExternalApiClient(
        "test_provider",
        session=session,
        timeout_seconds=7.0,
        connect_timeout_seconds=2.0,
        max_retries=max_retries,
        backoff_seconds=backoff,
        max_retry_after_seconds=max_retry_after,
    )


class ExternalApiClientSuccessTests(SimpleTestCase):
    def test_success_returns_json_and_sends_expected_request(self):
        session = FakeSession([FakeResponse(200, {"ok": True})])
        client = build_client(session)
        result = client.request_json(
            "POST",
            "https://provider.test/path",
            params={"a": 1},
            json_body={"b": 2},
            headers={"Authorization": "secret-key"},
        )
        self.assertEqual(result, {"ok": True})
        call = session.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["url"], "https://provider.test/path")
        self.assertEqual(call["params"], {"a": 1})
        self.assertEqual(call["json"], {"b": 2})
        self.assertEqual(call["headers"]["Accept"], "application/json")
        self.assertEqual(call["headers"]["Authorization"], "secret-key")
        self.assertIn("User-Agent", call["headers"])
        self.assertEqual(call["timeout"], (2.0, 7.0))

    def test_non_json_success_response_raises_response_error(self):
        session = FakeSession([FakeResponse(200, json_error=True)])
        client = build_client(session)
        with self.assertRaises(ProviderResponseError):
            client.request_json("GET", "https://provider.test/path")

    def test_timeout_override(self):
        session = FakeSession([FakeResponse(200, {"ok": True})])
        client = build_client(session)
        client.request_json("GET", "https://provider.test/path", timeout=15.0)
        self.assertEqual(session.calls[0]["timeout"], (2.0, 15.0))


class ExternalApiClientRetryTests(SimpleTestCase):
    @patch("apps.core.http.time.sleep")
    def test_timeout_is_retried_then_succeeds(self, sleep):
        session = FakeSession([requests.Timeout("slow"), FakeResponse(200, {"ok": True})])
        client = build_client(session)
        result = client.request_json("GET", "https://provider.test/path")
        self.assertEqual(result, {"ok": True})
        self.assertEqual(len(session.calls), 2)
        sleep.assert_called_once()
        self.assertEqual(sleep.call_args[0][0], 0.5)

    @patch("apps.core.http.time.sleep")
    def test_timeouts_exhausted_raise_provider_timeout(self, sleep):
        session = FakeSession([requests.Timeout("slow")] * 3)
        client = build_client(session, max_retries=2)
        with self.assertRaises(ProviderTimeoutError) as context:
            client.request_json("GET", "https://provider.test/path")
        self.assertEqual(context.exception.code, "provider_timeout")
        self.assertEqual(context.exception.http_status, 504)
        self.assertEqual(len(session.calls), 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [0.5, 1.0])

    @patch("apps.core.http.time.sleep")
    def test_connection_errors_exhausted_raise_provider_unavailable(self, sleep):
        session = FakeSession([requests.ConnectionError("refused")] * 3)
        client = build_client(session, max_retries=2)
        with self.assertRaises(ProviderUnavailableError) as context:
            client.request_json("GET", "https://provider.test/path")
        self.assertEqual(context.exception.http_status, 503)
        self.assertEqual(len(session.calls), 3)

    @patch("apps.core.http.time.sleep")
    def test_500_is_retried_then_succeeds(self, sleep):
        session = FakeSession([FakeResponse(500, {"error": "oops"}), FakeResponse(200, {"ok": True})])
        client = build_client(session)
        self.assertEqual(client.request_json("GET", "https://provider.test/path"), {"ok": True})
        self.assertEqual(len(session.calls), 2)

    @patch("apps.core.http.time.sleep")
    def test_503_exhausted_raises_provider_unavailable(self, sleep):
        session = FakeSession([FakeResponse(503, {"error": "down"})] * 3)
        client = build_client(session)
        with self.assertRaises(ProviderUnavailableError) as context:
            client.request_json("GET", "https://provider.test/path")
        self.assertEqual(context.exception.details["http_status"], 503)

    @patch("apps.core.http.time.sleep")
    def test_429_honours_retry_after_capped_by_configuration(self, sleep):
        session = FakeSession(
            [
                FakeResponse(429, {"error": "rate limited"}, headers={"Retry-After": "6"}),
                FakeResponse(200, {"ok": True}),
            ]
        )
        client = build_client(session, max_retries=1, max_retry_after=3.0)
        self.assertEqual(client.request_json("GET", "https://provider.test/path"), {"ok": True})
        sleep.assert_called_once_with(3.0)
        self.assertEqual(len(session.calls), 2)

    @patch("apps.core.http.time.sleep")
    def test_429_exhausted_raises_rate_limit_with_retry_after(self, sleep):
        session = FakeSession(
            [
                FakeResponse(429, {"error": "rate limited"}, headers={"Retry-After": "6"}),
                FakeResponse(429, {"error": "rate limited"}, headers={"Retry-After": "6"}),
            ]
        )
        client = build_client(session, max_retries=1)
        with self.assertRaises(ProviderRateLimitError) as context:
            client.request_json("GET", "https://provider.test/path")
        self.assertEqual(context.exception.code, "provider_rate_limit")
        self.assertEqual(context.exception.http_status, 503)
        self.assertEqual(context.exception.retry_after, 6.0)
        self.assertEqual(len(session.calls), 2)

    @patch("apps.core.http.time.sleep")
    def test_429_without_retry_after_uses_backoff(self, sleep):
        session = FakeSession([FakeResponse(429, {"error": "slow down"})])
        client = build_client(session, max_retries=0)
        with self.assertRaises(ProviderRateLimitError) as context:
            client.request_json("GET", "https://provider.test/path")
        self.assertIsNone(context.exception.retry_after)
        self.assertEqual(len(session.calls), 1)
        sleep.assert_not_called()


class ExternalApiClientClientErrorTests(SimpleTestCase):
    @patch("apps.core.http.time.sleep")
    def test_400_is_not_retried_and_reports_provider_message_and_code(self, sleep):
        payload = {"error": {"code": 2004, "message": "Approximated route distance too large"}}
        session = FakeSession([FakeResponse(400, payload)])
        client = build_client(session)
        with self.assertRaises(ProviderResponseError) as context:
            client.request_json("GET", "https://provider.test/path")
        self.assertEqual(len(session.calls), 1)
        self.assertEqual(context.exception.details["http_status"], 400)
        self.assertIn("Approximated route distance too large", context.exception.message)
        self.assertIn("(code 2004)", context.exception.message)
        sleep.assert_not_called()

    def test_string_error_payload(self):
        payload = {"error": "Authorization field missing"}
        session = FakeSession([FakeResponse(401, payload)])
        client = build_client(session)
        with self.assertRaises(ProviderResponseError) as context:
            client.request_json("GET", "https://provider.test/path")
        self.assertIn("Authorization field missing", context.exception.message)
        self.assertIn("401", context.exception.message)

    def test_non_json_error_body_and_detail_key(self):
        session = FakeSession([FakeResponse(404, json_error=True)])
        client = build_client(session)
        with self.assertRaises(ProviderResponseError) as context:
            client.request_json("GET", "https://provider.test/path")
        self.assertIn("returned HTTP 404", context.exception.message)

        session = FakeSession([FakeResponse(403, {"detail": "Forbidden for this key"})])
        with self.assertRaises(ProviderResponseError) as context:
            build_client(session).request_json("GET", "https://provider.test/path")
        self.assertIn("Forbidden for this key", context.exception.message)

    def test_exception_messages_never_include_credentials(self):
        session = FakeSession([FakeResponse(401, {"error": "Authorization failed"})])
        client = build_client(session)
        with self.assertRaises(ProviderResponseError) as context:
            client.request_json(
                "GET", "https://provider.test/path", headers={"Authorization": "super-secret-key"}
            )
        self.assertNotIn("super-secret-key", str(context.exception))
        self.assertNotIn("super-secret-key", str(context.exception.details))
