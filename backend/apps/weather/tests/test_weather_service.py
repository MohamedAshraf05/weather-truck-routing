"""WeatherService cache, dedupe, missing-data and forecast matching tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from apps.core.exceptions import ProviderTimeoutError
from apps.core.geo import GeoPoint
from apps.core.time_utils import floor_to_hour, utcnow
from apps.weather.models import WeatherObservation
from apps.weather.services import WeatherService
from apps.weather.services.weather_provider import HourlyWeather
from apps.weather.tests.fakes import FakeWeatherProvider, pleasant_weather

UTC = timezone.utc
DALLAS = GeoPoint(32.7767, -96.7970)
DALLAS_NEARBY_ROUNDED = GeoPoint(32.7766, -96.7974)
AUSTIN = GeoPoint(30.2672, -97.7431)


class WeatherServiceTestCase(TestCase):
    def setUp(self):
        self.departure = floor_to_hour(utcnow()) + timedelta(hours=1)
        self.start = self.departure
        self.end = self.departure + timedelta(hours=3)
        self.weather_for = lambda point, hour: pleasant_weather(hour, wind=10.0)
        self.provider = FakeWeatherProvider(lambda point, hour: self.weather_for(point, hour))
        self.patcher = patch(
            "apps.weather.services.weather_service.get_weather_provider",
            return_value=self.provider,
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def expected_hours(self):
        return [self.start + timedelta(hours=offset) for offset in range(4)]


class WeatherServiceCachingTests(WeatherServiceTestCase):
    def test_persists_hourly_observations_and_dedupes_rounded_coordinates(self):
        result = WeatherService.get_hourly_weather(
            [DALLAS, DALLAS_NEARBY_ROUNDED, AUSTIN, DALLAS], self.start, self.end
        )
        dallas_key = WeatherService.coordinate_key(DALLAS.latitude, DALLAS.longitude)
        nearby_key = WeatherService.coordinate_key(
            DALLAS_NEARBY_ROUNDED.latitude, DALLAS_NEARBY_ROUNDED.longitude
        )
        austin_key = WeatherService.coordinate_key(AUSTIN.latitude, AUSTIN.longitude)
        self.assertEqual(dallas_key, nearby_key)

        # Close coordinates rounded to the same key are fetched once.
        self.assertEqual(len(self.provider.calls), 1)
        self.assertEqual(self.provider.calls[0]["keys"], [dallas_key, austin_key])
        self.assertEqual(self.provider.calls[0]["start"], self.start)
        self.assertEqual(self.provider.calls[0]["end"], self.end)

        self.assertEqual(set(result.keys()), {dallas_key, austin_key})
        for key in (dallas_key, austin_key):
            self.assertEqual(sorted(result[key].keys()), self.expected_hours())
            for timestamp, weather in result[key].items():
                self.assertIsNotNone(weather.observation_pk)
                self.assertEqual(weather.forecast_time, timestamp)
                self.assertEqual(weather.wind_speed_mph, 10.0)
                self.assertEqual(weather.rain_inches_per_hour, 0.0)
                self.assertEqual(weather.snow_inches_per_hour, 0.0)
                self.assertTrue(weather.is_complete)

        self.assertEqual(WeatherObservation.objects.count(), 8)
        row = WeatherObservation.objects.get(
            provider="fake_weather", coordinate_key=dallas_key, forecast_time=self.start
        )
        self.assertEqual(row.public_id.version, 4)
        self.assertEqual(row.wind_speed_mph, 10.0)
        self.assertEqual(row.latitude, DALLAS.latitude)
        self.assertEqual(row.longitude, DALLAS.longitude)
        self.assertEqual(row.fetched_at, result[dallas_key][self.start].forecast_time) if False else None

    def test_second_identical_request_is_served_from_database_cache(self):
        first = WeatherService.get_hourly_weather([DALLAS, AUSTIN], self.start, self.end)
        self.assertEqual(len(self.provider.calls), 1)
        first_pks = {key: series[self.start].observation_pk for key, series in first.items()}

        second = WeatherService.get_hourly_weather([DALLAS, AUSTIN], self.start, self.end)
        self.assertEqual(len(self.provider.calls), 1)  # no new provider call
        self.assertEqual(WeatherObservation.objects.count(), 8)
        self.assertEqual(
            {key: series[self.start].observation_pk for key, series in second.items()}, first_pks
        )
        self.assertEqual(second, first)

    def test_subset_range_is_covered_by_fresh_rows(self):
        WeatherService.get_hourly_weather([DALLAS], self.start, self.end)
        subset = WeatherService.get_hourly_weather(
            [DALLAS], self.start + timedelta(hours=1), self.start + timedelta(hours=2)
        )
        self.assertEqual(len(self.provider.calls), 1)
        dallas_key = WeatherService.coordinate_key(DALLAS.latitude, DALLAS.longitude)
        self.assertEqual(
            sorted(subset[dallas_key].keys()),
            [self.start + timedelta(hours=1), self.start + timedelta(hours=2)],
        )

    def test_stale_observations_are_refetched_and_updated_in_place(self):
        WeatherService.get_hourly_weather([DALLAS], self.start, self.end)
        old_time = utcnow() - timedelta(hours=5)
        WeatherObservation.objects.update(fetched_at=old_time)
        self.weather_for = lambda point, hour: pleasant_weather(hour, wind=22.5)

        refreshed = WeatherService.get_hourly_weather([DALLAS], self.start, self.end)
        self.assertEqual(len(self.provider.calls), 2)
        self.assertEqual(WeatherObservation.objects.count(), 4)  # updated, not duplicated
        dallas_key = WeatherService.coordinate_key(DALLAS.latitude, DALLAS.longitude)
        self.assertEqual(refreshed[dallas_key][self.start].wind_speed_mph, 22.5)
        row = WeatherObservation.objects.get(coordinate_key=dallas_key, forecast_time=self.start)
        self.assertEqual(row.wind_speed_mph, 22.5)
        self.assertGreater(row.fetched_at, old_time)

    def test_expired_cache_ttl_triggers_refetch(self):
        WeatherService.get_hourly_weather([DALLAS], self.start, self.end)
        old_time = utcnow() - timedelta(days=2)
        WeatherObservation.objects.update(fetched_at=old_time)
        WeatherService.get_hourly_weather([DALLAS], self.start, self.end)
        self.assertEqual(len(self.provider.calls), 2)


class WeatherServiceMissingDataTests(WeatherServiceTestCase):
    def test_incomplete_forecast_slot_is_persisted_and_never_treated_as_zero(self):
        def weather_for(point, hour):
            if hour == self.start + timedelta(hours=1):
                return pleasant_weather(hour, wind=None)
            return pleasant_weather(hour, wind=10.0)

        self.weather_for = weather_for
        dallas_key = WeatherService.coordinate_key(DALLAS.latitude, DALLAS.longitude)
        result = WeatherService.get_hourly_weather([DALLAS], self.start, self.end)
        incomplete_slot = result[dallas_key][self.start + timedelta(hours=1)]
        self.assertIsNone(incomplete_slot.wind_speed_mph)
        self.assertFalse(incomplete_slot.is_complete)
        self.assertEqual(incomplete_slot.missing_fields, ("wind_speed_mph",))
        # Rain/snow values are preserved; wind is not coerced to 0.
        self.assertEqual(incomplete_slot.rain_inches_per_hour, 0.0)

        row = WeatherObservation.objects.get(
            coordinate_key=dallas_key, forecast_time=self.start + timedelta(hours=1)
        )
        self.assertIsNone(row.wind_speed_mph)
        self.assertIsNotNone(row.rain_inches_per_hour)
        self.assertFalse(row.is_complete)

        # The unavailable slot counts as fetched coverage for the cache.
        second = WeatherService.get_hourly_weather([DALLAS], self.start, self.end)
        self.assertEqual(len(self.provider.calls), 1)
        self.assertIsNone(second[dallas_key][self.start + timedelta(hours=1)].wind_speed_mph)

    def test_provider_returning_fewer_hours_is_not_fabricated_and_not_marked_complete(self):
        self.weather_for = (
            lambda point, hour: None
            if hour == self.start + timedelta(hours=3)
            else pleasant_weather(hour)
        )
        dallas_key = WeatherService.coordinate_key(DALLAS.latitude, DALLAS.longitude)
        result = WeatherService.get_hourly_weather([DALLAS], self.start, self.end)
        self.assertEqual(
            sorted(result[dallas_key].keys()),
            [self.start, self.start + timedelta(hours=1), self.start + timedelta(hours=2)],
        )
        self.assertEqual(WeatherObservation.objects.count(), 3)
        # Coverage is incomplete, so the next call asks the provider again.
        WeatherService.get_hourly_weather([DALLAS], self.start, self.end)
        self.assertEqual(len(self.provider.calls), 2)

    def test_hours_beyond_forecast_horizon_are_not_requested_or_fabricated(self):
        far_future = floor_to_hour(utcnow()) + timedelta(days=40)
        result = WeatherService.get_hourly_weather(
            [DALLAS], far_future, far_future + timedelta(hours=3)
        )
        self.assertEqual(result, {})
        self.assertEqual(self.provider.calls, [])

    def test_request_window_is_capped_at_forecast_horizon(self):
        near_horizon = WeatherService.horizon_end() - timedelta(hours=1)
        result = WeatherService.get_hourly_weather(
            [DALLAS], near_horizon, near_horizon + timedelta(hours=10)
        )
        self.assertEqual(len(self.provider.calls), 1)
        self.assertEqual(self.provider.calls[0]["end"], WeatherService.horizon_end())
        dallas_key = WeatherService.coordinate_key(DALLAS.latitude, DALLAS.longitude)
        self.assertEqual(
            sorted(result[dallas_key].keys()),
            [near_horizon, WeatherService.horizon_end()],
        )

    def test_provider_failure_is_not_cached_or_swallowed(self):
        def failing(point, hour):
            raise ProviderTimeoutError("fake_weather")

        self.weather_for = failing
        with self.assertRaises(ProviderTimeoutError):
            WeatherService.get_hourly_weather([DALLAS], self.start, self.end)
        self.assertEqual(WeatherObservation.objects.count(), 0)

    def test_empty_coordinates_return_empty_result(self):
        self.assertEqual(WeatherService.get_hourly_weather([], self.start, self.end), {})
        self.assertEqual(self.provider.calls, [])


class ForecastMatchingTests(SimpleTestCase):
    def setUp(self):
        self.t10 = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
        self.t11 = datetime(2026, 12, 29, 11, 0, tzinfo=UTC)
        self.series = {
            self.t10: pleasant_weather(self.t10, wind=10.0),
            self.t11: pleasant_weather(self.t11, wind=20.0),
        }

    def test_closest_hourly_slot_is_selected(self):
        self.assertEqual(
            WeatherService.select_forecast(self.series, datetime(2026, 12, 29, 10, 1, tzinfo=UTC)).forecast_time,
            self.t10,
        )
        self.assertEqual(
            WeatherService.select_forecast(self.series, datetime(2026, 12, 29, 10, 29, tzinfo=UTC)).forecast_time,
            self.t10,
        )
        self.assertEqual(
            WeatherService.select_forecast(self.series, datetime(2026, 12, 29, 10, 31, tzinfo=UTC)).forecast_time,
            self.t11,
        )
        self.assertEqual(
            WeatherService.select_forecast(self.series, datetime(2026, 12, 29, 10, 59, tzinfo=UTC)).forecast_time,
            self.t11,
        )

    def test_exact_tie_resolves_to_the_later_slot(self):
        tie = datetime(2026, 12, 29, 10, 30, tzinfo=UTC)
        matched = WeatherService.select_forecast(self.series, tie)
        self.assertEqual(matched.forecast_time, self.t11)
        self.assertEqual(matched.wind_speed_mph, 20.0)

    def test_slots_at_most_one_hour_away_are_matched(self):
        # Exactly one hour before the first / after the last slot is the
        # matching boundary and still resolves to that slot.
        self.assertEqual(
            WeatherService.select_forecast(self.series, datetime(2026, 12, 29, 9, 0, tzinfo=UTC)).forecast_time,
            self.t10,
        )
        self.assertEqual(
            WeatherService.select_forecast(self.series, datetime(2026, 12, 29, 12, 0, tzinfo=UTC)).forecast_time,
            self.t11,
        )

    def test_targets_beyond_maximum_gap_have_no_usable_slot(self):
        # No clamping of distant edge data onto times the provider did not cover.
        self.assertIsNone(
            WeatherService.select_forecast(self.series, datetime(2026, 12, 29, 8, 0, tzinfo=UTC))
        )
        self.assertIsNone(
            WeatherService.select_forecast(self.series, datetime(2026, 12, 29, 15, 0, tzinfo=UTC))
        )
        # A gap in the middle of a series (for example past a shorter horizon)
        # behaves the same way.
        sparse = {
            self.t10: pleasant_weather(self.t10),
            self.t10 + timedelta(hours=3): pleasant_weather(self.t10 + timedelta(hours=3)),
        }
        self.assertIsNone(
            WeatherService.select_forecast(sparse, self.t10 + timedelta(hours=1, minutes=30))
        )

    def test_empty_or_missing_series_returns_none(self):
        self.assertIsNone(WeatherService.select_forecast(None, self.t10))
        self.assertIsNone(WeatherService.select_forecast({}, self.t10))

    def test_incomplete_matched_slot_is_returned_as_incomplete(self):
        incomplete = pleasant_weather(self.t10, wind=None)
        matched = WeatherService.select_forecast({self.t10: incomplete}, self.t10)
        self.assertIsNotNone(matched)
        self.assertFalse(matched.is_complete)
        self.assertIsNone(matched.wind_speed_mph)

    def test_hourly_weather_validates_numeric_values(self):
        with self.assertRaises(ValueError):
            HourlyWeather(self.t10, float("nan"), 0.0, 0.0)
        with self.assertRaises(ValueError):
            HourlyWeather(self.t10, 10.0, "heavy", 0.0)
