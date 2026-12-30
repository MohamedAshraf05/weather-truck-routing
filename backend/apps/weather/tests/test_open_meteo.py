"""Open-Meteo provider tests: request shape, unit conversion, missing data."""

from __future__ import annotations

import copy
from datetime import datetime, timezone

from django.test import SimpleTestCase

from apps.core.exceptions import ProviderResponseError
from apps.weather.services.open_meteo import OpenMeteoWeatherProvider
from apps.weather.services.weather_provider import WeatherPoint

UTC = timezone.utc
START = datetime(2026, 12, 29, 10, 30, tzinfo=UTC)
END = datetime(2026, 12, 29, 11, 10, tzinfo=UTC)


class StubClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request_json(self, method, url, *, params=None, json_body=None, headers=None, timeout=None):
        self.calls.append(
            {"method": method, "url": url, "params": copy.deepcopy(params), "json_body": json_body}
        )
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def payload(
    *,
    times=("2026-12-29T10:00", "2026-12-29T11:00"),
    wind=(10.0, 12.0),
    rain=(0.0, 0.0),
    showers=(0.0, 0.0),
    snowfall=(0.0, 0.0),
    weather_code=(0, 1),
    units=None,
):
    hourly = {"time": list(times)}
    series = {
        "wind_speed_10m": wind,
        "rain": rain,
        "showers": showers,
        "snowfall": snowfall,
        "weather_code": weather_code,
    }
    for name, values in series.items():
        if values is not None:
            hourly[name] = list(values)
    item = {
        "latitude": 32.78,
        "longitude": -96.8,
        "hourly_units": units
        or {
            "time": "iso8601",
            "wind_speed_10m": "mp/h",
            "rain": "mm",
            "showers": "mm",
            "snowfall": "cm",
            "weather_code": "wmo code",
        },
        "hourly": hourly,
    }
    return item


POINT_A = WeatherPoint(key="32.777,-96.797", latitude=32.7767, longitude=-96.7970)
POINT_B = WeatherPoint(key="30.267,-97.743", latitude=30.2672, longitude=-97.7431)


def build_provider(client, *, batch_size=50, api_key=""):
    return OpenMeteoWeatherProvider(
        base_url="https://api.open-meteo.com/v1",
        api_key=api_key,
        batch_size=batch_size,
        client=client,
    )


class OpenMeteoRequestTests(SimpleTestCase):
    def test_single_coordinate_request_and_units(self):
        client = StubClient([payload()])
        provider = build_provider(client)
        result = provider.fetch_hourly([POINT_A], START, END)

        call = client.calls[0]
        self.assertEqual(call["method"], "GET")
        self.assertEqual(call["url"], "https://api.open-meteo.com/v1/forecast")
        self.assertEqual(
            call["params"],
            {
                "latitude": "32.776700",
                "longitude": "-96.797000",
                "hourly": "wind_speed_10m,rain,showers,snowfall,weather_code",
                "wind_speed_unit": "mph",
                "timezone": "UTC",
                "start_hour": "2026-12-29T10:00",
                "end_hour": "2026-12-29T12:00",
            },
        )
        # forecast_days is mutually exclusive with start_hour/end_hour and must not be sent.
        self.assertNotIn("forecast_days", call["params"])
        self.assertNotIn("apikey", call["params"])

        series = result[POINT_A.key]
        self.assertEqual(
            sorted(series.keys()),
            [datetime(2026, 12, 29, 10, 0, tzinfo=UTC), datetime(2026, 12, 29, 11, 0, tzinfo=UTC)],
        )
        first = series[datetime(2026, 12, 29, 10, 0, tzinfo=UTC)]
        self.assertEqual(first.wind_speed_mph, 10.0)
        self.assertEqual(first.rain_inches_per_hour, 0.0)
        self.assertEqual(first.snow_inches_per_hour, 0.0)
        self.assertEqual(first.weather_code, 0)
        self.assertTrue(first.is_complete)

    def test_ceil_end_hour_and_api_key(self):
        client = StubClient([payload()])
        provider = build_provider(client, api_key="commercial-key")
        provider.fetch_hourly([POINT_A], datetime(2026, 12, 29, 10, 0, tzinfo=UTC), datetime(2026, 12, 29, 11, 0, tzinfo=UTC))
        params = client.calls[0]["params"]
        self.assertEqual(params["start_hour"], "2026-12-29T10:00")
        self.assertEqual(params["end_hour"], "2026-12-29T11:00")
        self.assertEqual(params["apikey"], "commercial-key")

    def test_multi_coordinate_request_returns_list(self):
        client = StubClient([[payload(wind=(10.0, 11.0)), payload(wind=(20.0, 21.0))]])
        provider = build_provider(client)
        result = provider.fetch_hourly([POINT_A, POINT_B], START, END)
        params = client.calls[0]["params"]
        self.assertEqual(params["latitude"], "32.776700,30.267200")
        self.assertEqual(params["longitude"], "-96.797000,-97.743100")
        ten = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
        self.assertEqual(result[POINT_A.key][ten].wind_speed_mph, 10.0)
        self.assertEqual(result[POINT_B.key][ten].wind_speed_mph, 20.0)
        self.assertEqual(result[POINT_B.key][ten].forecast_time, ten)

    def test_batching_splits_requests_and_merges_results(self):
        client = StubClient([payload(wind=(10.0, 10.0)), payload(wind=(30.0, 30.0))])
        provider = build_provider(client, batch_size=1)
        result = provider.fetch_hourly([POINT_A, POINT_B], START, END)
        self.assertEqual(len(client.calls), 2)
        self.assertEqual(client.calls[0]["params"]["latitude"], "32.776700")
        self.assertEqual(client.calls[1]["params"]["latitude"], "30.267200")
        ten = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
        self.assertEqual(result[POINT_A.key][ten].wind_speed_mph, 10.0)
        self.assertEqual(result[POINT_B.key][ten].wind_speed_mph, 30.0)

    def test_deduplicates_points_by_key(self):
        client = StubClient([payload()])
        provider = build_provider(client)
        provider.fetch_hourly([POINT_A, POINT_A], START, END)
        self.assertEqual(client.calls[0]["params"]["latitude"], "32.776700")

    def test_empty_points_make_no_request(self):
        client = StubClient([])
        provider = build_provider(client)
        self.assertEqual(provider.fetch_hourly([], START, END), {})
        self.assertEqual(client.calls, [])

    def test_window_shorter_than_start_returns_empty(self):
        client = StubClient([])
        provider = build_provider(client)
        end_before_start = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
        self.assertEqual(provider.fetch_hourly([POINT_A], START, end_before_start), {})
        self.assertEqual(client.calls, [])


class OpenMeteoConversionTests(SimpleTestCase):
    ten = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
    eleven = datetime(2026, 12, 29, 11, 0, tzinfo=UTC)

    def fetch_one(self, item):
        client = StubClient([item])
        result = build_provider(client).fetch_hourly([POINT_A], START, END)
        return result[POINT_A.key]

    def test_rain_is_rain_plus_showers_mm_to_inches_and_snow_cm_to_inches(self):
        series = self.fetch_one(
            payload(
                wind=(24.9, 25.0),
                rain=(2.54, 0.0),
                showers=(0.0, 2.54),
                snowfall=(2.54, 0.0),
                weather_code=(61, 0),
            )
        )
        first, second = series[self.ten], series[self.eleven]
        self.assertEqual(first.wind_speed_mph, 24.9)
        self.assertAlmostEqual(first.rain_inches_per_hour, 0.1)
        self.assertAlmostEqual(first.snow_inches_per_hour, 1.0)
        self.assertEqual(first.weather_code, 61)
        self.assertEqual(second.wind_speed_mph, 25.0)
        self.assertAlmostEqual(second.rain_inches_per_hour, 0.1)
        self.assertEqual(second.snow_inches_per_hour, 0.0)
        self.assertAlmostEqual(second.rain_inches_per_hour + first.rain_inches_per_hour, 0.2)

    def test_missing_values_stay_none_and_are_never_zero(self):
        series = self.fetch_one(
            payload(wind=(None, 5.0), rain=(None, 5.0), showers=(0.0, None), snowfall=(2.54, None), weather_code=(None, 3))
        )
        first, second = series[self.ten], series[self.eleven]
        self.assertIsNone(first.wind_speed_mph)
        self.assertIsNone(first.rain_inches_per_hour)
        self.assertEqual(first.snow_inches_per_hour, 1.0)
        self.assertIsNone(first.weather_code)
        self.assertFalse(first.is_complete)
        self.assertEqual(first.missing_fields, ("wind_speed_mph", "rain_inches_per_hour"))

        # A missing showers value makes total rain missing, never just the rain field.
        self.assertIsNone(second.rain_inches_per_hour)
        self.assertIsNone(second.snow_inches_per_hour)
        self.assertEqual(second.wind_speed_mph, 5.0)
        self.assertFalse(second.is_complete)
        self.assertEqual(
            second.missing_fields, ("rain_inches_per_hour", "snow_inches_per_hour")
        )

    def test_missing_variable_arrays_mean_all_missing_for_that_variable(self):
        series = self.fetch_one(payload(wind=None, showers=None, snowfall=None))
        for weather in series.values():
            self.assertIsNone(weather.wind_speed_mph)
            self.assertIsNone(weather.rain_inches_per_hour)
            self.assertIsNone(weather.snow_inches_per_hour)
            self.assertFalse(weather.is_complete)

    def test_alternative_units_are_converted(self):
        units = {
            "time": "iso8601",
            "wind_speed_10m": "km/h",
            "rain": "mm",
            "showers": "mm",
            "snowfall": "inch",
            "weather_code": "wmo code",
        }
        series = self.fetch_one(payload(wind=(16.09344, 32.18688), rain=(25.4, 0.0), snowfall=(1.0, 0.0), units=units))
        self.assertAlmostEqual(series[self.ten].wind_speed_mph, 10.0)
        self.assertAlmostEqual(series[self.eleven].wind_speed_mph, 20.0)
        self.assertAlmostEqual(series[self.ten].rain_inches_per_hour, 1.0)
        self.assertAlmostEqual(series[self.ten].snow_inches_per_hour, 1.0)

        units_ms = {**units, "wind_speed_10m": "m/s"}
        series = self.fetch_one(payload(wind=(10.0, 10.0), units=units_ms))
        self.assertAlmostEqual(series[self.ten].wind_speed_mph, 22.36936, places=4)

        units_in = {
            "wind_speed_10m": "mp/h",
            "rain": "inch",
            "showers": "inch",
            "snowfall": "cm",
        }
        series = self.fetch_one(payload(rain=(0.1, 0.0), showers=(0.05, 0.0), units=units_in))
        self.assertAlmostEqual(series[self.ten].rain_inches_per_hour, 0.15)

    def test_unsupported_units_raise_response_error(self):
        units = {"wind_speed_10m": "furlongs/fortnight", "rain": "mm", "showers": "mm", "snowfall": "cm"}
        with self.assertRaises(ProviderResponseError):
            self.fetch_one(payload(units=units))
        units = {"wind_speed_10m": "mp/h", "rain": "buckets", "showers": "buckets", "snowfall": "cm"}
        with self.assertRaises(ProviderResponseError):
            self.fetch_one(payload(rain=(1.0, 1.0), showers=(0.0, 0.0), units=units))

    def test_unparseable_time_entries_are_skipped(self):
        series = self.fetch_one(payload(times=("not-a-time", "2026-12-29T11:00")))
        self.assertEqual(list(series.keys()), [self.eleven])


class OpenMeteoErrorTests(SimpleTestCase):
    def test_multi_coordinate_response_must_be_list_of_matching_length(self):
        client = StubClient([payload()])
        with self.assertRaises(ProviderResponseError):
            build_provider(client).fetch_hourly([POINT_A, POINT_B], START, END)

        client = StubClient([[payload()]])
        with self.assertRaises(ProviderResponseError):
            build_provider(client).fetch_hourly([POINT_A, POINT_B], START, END)

    def test_single_coordinate_response_must_be_object(self):
        client = StubClient([[payload()]])
        with self.assertRaises(ProviderResponseError):
            build_provider(client).fetch_hourly([POINT_A], START, END)

    def test_malformed_payloads(self):
        for bad in ({}, {"hourly": None}, {"hourly": {"wind_speed_10m": [1]}}, ["not-a-dict"]):
            with self.subTest(bad=bad):
                client = StubClient([bad])
                with self.assertRaises(ProviderResponseError):
                    build_provider(client).fetch_hourly([POINT_A], START, END)

    def test_provider_http_errors_propagate(self):
        from apps.core.exceptions import ProviderTimeoutError

        client = StubClient([ProviderTimeoutError("open_meteo")])
        with self.assertRaises(ProviderTimeoutError):
            build_provider(client).fetch_hourly([POINT_A], START, END)
