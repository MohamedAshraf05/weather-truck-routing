"""Corridor sampling and 0-48h forecast data for trip heatmaps.

The heatmap corridor is built by sampling points along every route of the
trip (at ``HEATMAP_SAMPLE_SPACING_MILES``) and at perpendicular lateral
offsets of ``0`` and ``+/- HEATMAP_LATERAL_OFFSET_MILES``.  All sampled
coordinates are deduplicated and fetched in batched provider calls.

Each cell stores its raw forecast slice for offsets ``0..48`` hours relative
to the trip's departure time (``departure_time + hour_offset``).  Slots that
the provider does not cover are stored as ``unavailable`` (no values are
fabricated beyond the provider horizon).  Risk classification is applied on
read using the trip's load weight.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction

from apps.core.geo import (
    bearing_radians,
    destination_point,
    haversine_miles,
)
from apps.core.time_utils import ensure_utc, to_iso_utc
from apps.routing.services.route_processing import (
    cumulative_distances_miles,
    interpolate_along_geometry,
    validate_route_geometry,
)
from apps.trips.models import CorridorCell
from apps.weather.services.weather_service import WeatherService
from apps.weather.services.weather_provider import HourlyWeather

logger = logging.getLogger("apps.weather.corridor")

MAX_HEATMAP_HOURS = 48
DEFAULT_MAX_CORRIDOR_CELLS = 400


@dataclass(frozen=True)
class CorridorCellPlan:
    cell_key: str
    latitude: float
    longitude: float


@dataclass(frozen=True)
class WeatherSliceEntry:
    hour_offset: int
    target_time: datetime
    forecast_time: datetime | None
    weather: HourlyWeather | None

    @property
    def is_available(self) -> bool:
        return self.weather is not None and self.weather.is_complete


class CorridorService:
    """Build and persist corridor forecast cells for a trip."""

    @classmethod
    def build_for_trip(cls, trip, *, force: bool = False) -> list[CorridorCell]:
        existing = list(trip.corridor_cells.order_by("cell_index"))
        if existing and not force:
            return existing

        routes = list(trip.routes.order_by("alternative_index"))
        plans = cls.sample_corridor(routes)
        if not plans:
            return []

        coordinates = [(plan.latitude, plan.longitude) for plan in plans]
        departure_time = ensure_utc(trip.departure_time)
        target_times = [
            departure_time + timedelta(hours=offset) for offset in range(MAX_HEATMAP_HOURS + 1)
        ]
        series_by_key = WeatherService.get_hourly_weather(
            coordinates,
            target_times[0],
            target_times[-1],
        )

        cells_to_create: list[CorridorCell] = []
        for index, plan in enumerate(plans):
            series = series_by_key.get(plan.cell_key, {})
            hours_payload: list[dict] = []
            for offset, target_time in enumerate(target_times):
                matched = WeatherService.select_forecast(series, target_time)
                entry = cls._serialise_hour(offset, target_time, matched)
                hours_payload.append(entry)
            cells_to_create.append(
                CorridorCell(
                    trip=trip,
                    cell_index=index,
                    cell_key=plan.cell_key,
                    latitude=round(plan.latitude, 6),
                    longitude=round(plan.longitude, 6),
                    hours=hours_payload,
                )
            )

        with transaction.atomic():
            trip.corridor_cells.all().delete()
            CorridorCell.objects.bulk_create(cells_to_create, batch_size=200)

        logger.info(
            "weather.corridor_built",
            extra={
                "event": "weather_corridor_built",
                "trip_id": str(trip.public_id),
                "cells": len(cells_to_create),
                "hours": MAX_HEATMAP_HOURS + 1,
            },
        )
        return list(trip.corridor_cells.order_by("cell_index"))

    # ------------------------------------------------------------------
    # Sampling
    # ------------------------------------------------------------------

    @classmethod
    def sample_corridor(cls, routes) -> list[CorridorCellPlan]:
        """Sample deduplicated corridor points across all routes."""
        spacing = float(getattr(settings, "HEATMAP_SAMPLE_SPACING_MILES", 25.0))
        lateral = float(getattr(settings, "HEATMAP_LATERAL_OFFSET_MILES", 25.0))
        max_cells = int(getattr(settings, "HEATMAP_MAX_CORRIDOR_CELLS", DEFAULT_MAX_CORRIDOR_CELLS))
        spacing = max(1.0, spacing)
        lateral = max(0.0, lateral)

        plans: list[CorridorCellPlan] = []
        seen: set[str] = set()

        def _add(latitude: float, longitude: float) -> bool:
            key = WeatherService.coordinate_key(latitude, longitude)
            if key in seen:
                return False
            if len(plans) >= max_cells:
                return False
            seen.add(key)
            plans.append(CorridorCellPlan(cell_key=key, latitude=latitude, longitude=longitude))
            return True

        for route in routes:
            try:
                coordinates = validate_route_geometry(route.geometry, "corridor")
            except Exception:
                continue
            geometry_cumulative = cumulative_distances_miles(coordinates)
            geometry_length = geometry_cumulative[-1]
            route_distance = float(route.distance_miles)
            if geometry_length <= 0 or route_distance <= 0:
                continue
            scale = route_distance / geometry_length
            scaled_cumulative = [value * scale for value in geometry_cumulative]

            sample_distances: list[float] = []
            cursor = 0.0
            while cursor < route_distance - 1e-6:
                sample_distances.append(cursor)
                cursor += spacing
            sample_distances.append(route_distance)

            for distance in sample_distances:
                latitude, longitude = interpolate_along_geometry(
                    coordinates, scaled_cumulative, distance
                )
                if lateral <= 0:
                    if not _add(latitude, longitude):
                        continue
                    continue

                # Estimate local bearing from neighbouring points ~1 mile apart.
                delta = min(1.0, route_distance / 4.0)
                before_lat, before_lon = interpolate_along_geometry(
                    coordinates, scaled_cumulative, max(0.0, distance - delta)
                )
                after_lat, after_lon = interpolate_along_geometry(
                    coordinates, scaled_cumulative, min(route_distance, distance + delta)
                )
                if haversine_miles(before_lat, before_lon, after_lat, after_lon) < 1e-6:
                    if _add(latitude, longitude):
                        pass
                    continue
                bearing = bearing_radians(before_lat, before_lon, after_lat, after_lon)
                if not _add(latitude, longitude):
                    # Center already sampled; still add the lateral offsets.
                    pass
                for side in (-1.0, 1.0):
                    offset_lat, offset_lon = destination_point(
                        latitude, longitude, bearing + side * math.pi / 2.0, lateral
                    )
                    _add(offset_lat, offset_lon)

        return plans

    # ------------------------------------------------------------------
    # Hour serialisation
    # ------------------------------------------------------------------

    @staticmethod
    def _serialise_hour(
        hour_offset: int, target_time: datetime, matched: HourlyWeather | None
    ) -> dict:
        if matched is not None and matched.is_complete:
            return {
                "hour_offset": hour_offset,
                "forecast_time": to_iso_utc(matched.forecast_time),
                "weather_status": "available",
                "wind_speed_mph": matched.wind_speed_mph,
                "rain_inches_per_hour": matched.rain_inches_per_hour,
                "snow_inches_per_hour": matched.snow_inches_per_hour,
                "weather_code": matched.weather_code,
            }
        return {
            "hour_offset": hour_offset,
            "forecast_time": to_iso_utc(matched.forecast_time) if matched is not None else None,
            "weather_status": "unavailable",
            "wind_speed_mph": None,
            "rain_inches_per_hour": None,
            "snow_inches_per_hour": None,
            "weather_code": matched.weather_code if matched is not None else None,
        }
