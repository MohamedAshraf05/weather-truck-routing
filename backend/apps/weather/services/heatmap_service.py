"""Heatmap and selected-hour forecast presentation service.

Cells are classified on read with the trip's load weight using the same
:class:`RiskCalculator` as route checkpoints, so heatmap colours and
checkpoint risks always agree.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from apps.core.exceptions import RequestValidationError
from apps.core.time_utils import ensure_utc, to_iso_utc
from apps.risk_engine.rules import RISK_LEVELS, RiskLevel, risk_score
from apps.risk_engine.services import RiskCalculator, WeatherValues
from apps.weather.services.corridor_service import (
    MAX_HEATMAP_HOURS,
    CorridorService,
    WeatherSliceEntry,
)
from apps.weather.services.weather_provider import HourlyWeather

logger = logging.getLogger("apps.weather.heatmap")


class HeatmapService:
    @classmethod
    def parse_hour_offset(cls, raw_value, *, required: bool) -> int | None:
        if raw_value in (None, ""):
            if required:
                raise RequestValidationError(
                    {"hour_offset": ["This query parameter is required (integer from 0 to 48)."]}
                )
            return None
        try:
            value = int(str(raw_value).strip())
        except (TypeError, ValueError):
            raise RequestValidationError(
                {"hour_offset": ["Must be an integer between 0 and 48."]}
            )
        if value < 0 or value > MAX_HEATMAP_HOURS:
            raise RequestValidationError(
                {"hour_offset": [f"Must be between 0 and {MAX_HEATMAP_HOURS}."]}
            )
        return value

    @classmethod
    def ensure_cells(cls, trip):
        """Return existing corridor cells, building them lazily if necessary."""
        cells = list(trip.corridor_cells.order_by("cell_index"))
        if cells:
            return cells
        cells = CorridorService.build_for_trip(trip)
        if cells:
            cls._mark_built_lazily(trip, len(cells))
        return cells

    @staticmethod
    def _mark_built_lazily(trip, cell_count: int) -> None:
        metadata = dict(trip.analysis_metadata or {})
        metadata["heatmap"] = {
            "status": "ready",
            "cell_count": cell_count,
            "built_during": "first_request",
            "forecast_horizon_hours": MAX_HEATMAP_HOURS,
        }
        trip.analysis_metadata = metadata
        try:
            trip.save(update_fields=["analysis_metadata", "updated_at"])
        except Exception:  # pragma: no cover - metadata refresh is best effort
            logger.exception(
                "weather.heatmap_metadata_update_failed",
                extra={"event": "weather_heatmap_metadata_update_failed", "trip_id": str(trip.public_id)},
            )

    @classmethod
    def get_heatmap(cls, trip, hour_offset: int | None = None) -> dict:
        cells = cls.ensure_cells(trip)
        departure_time = ensure_utc(trip.departure_time)
        base = {
            "trip_id": str(trip.public_id),
            "base_time": to_iso_utc(departure_time),
            "forecast_horizon_hours": MAX_HEATMAP_HOURS,
            "hour_offsets": list(range(MAX_HEATMAP_HOURS + 1)),
            "load_weight_lbs": float(trip.load_weight_lbs),
            "cell_count": len(cells),
            "risk_legend": [
                {"risk_level": level.value, "score": risk_score(level)} for level in RISK_LEVELS
            ],
        }
        if hour_offset is not None:
            snapshot = cls._selected_snapshot(trip, cells, hour_offset)
            return {**base, **snapshot}
        base["selection"] = None
        base["cells"] = [cls._full_cell(trip, cell) for cell in cells]
        return base

    @classmethod
    def get_forecast(cls, trip, hour_offset: int) -> dict:
        cells = cls.ensure_cells(trip)
        departure_time = ensure_utc(trip.departure_time)
        snapshot = cls._selected_snapshot(trip, cells, hour_offset)
        return {
            "trip_id": str(trip.public_id),
            "base_time": to_iso_utc(departure_time),
            "load_weight_lbs": float(trip.load_weight_lbs),
            "cell_count": len(cells),
            **snapshot,
        }

    # ------------------------------------------------------------------
    # Snapshot builders
    # ------------------------------------------------------------------

    @classmethod
    def _selected_snapshot(cls, trip, cells, hour_offset: int) -> dict:
        departure_time = ensure_utc(trip.departure_time)
        target_time = departure_time + timedelta(hours=hour_offset)
        classified_cells = []
        counts = {level.value: 0 for level in RISK_LEVELS}
        available_count = 0

        for cell in cells:
            entry = cls._find_hour(cell, hour_offset)
            if entry is None:
                classified = cls._unavailable_payload(
                    hour_offset=hour_offset, target_time=target_time, forecast_time=None
                )
            else:
                classified = cls._classify_entry(trip, entry)
            if classified["weather_status"] == "available":
                available_count += 1
            counts[classified["risk"]["risk_level"]] += 1
            classified_cells.append(
                {
                    "cell_id": str(cell.public_id),
                    "cell_key": cell.cell_key,
                    "latitude": cell.latitude,
                    "longitude": cell.longitude,
                    **classified,
                }
            )

        return {
            "selection": {
                "hour_offset": hour_offset,
                "target_time": to_iso_utc(target_time),
                "available_cells": available_count,
                "unavailable_cells": len(cells) - available_count,
            },
            "risk_summary": {
                "cells_by_risk_level": counts,
                "available_cells": available_count,
                "unavailable_cells": len(cells) - available_count,
            },
            "cells": classified_cells,
        }

    @classmethod
    def _full_cell(cls, trip, cell) -> dict:
        hours = []
        for raw_entry in cell.hours or []:
            entry = cls._normalise_entry(raw_entry)
            if entry is None:
                continue
            classified = cls._classify_entry(trip, entry)
            hours.append(classified)
        return {
            "cell_id": str(cell.public_id),
            "cell_key": cell.cell_key,
            "latitude": cell.latitude,
            "longitude": cell.longitude,
            "hours": hours,
        }

    # ------------------------------------------------------------------
    # Classification helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _find_hour(cell, hour_offset: int) -> WeatherSliceEntry | None:
        for raw_entry in cell.hours or []:
            entry = HeatmapService._normalise_entry(raw_entry)
            if entry is not None and entry.hour_offset == hour_offset:
                return entry
        return None

    @staticmethod
    def _normalise_entry(raw_entry) -> WeatherSliceEntry | None:
        if not isinstance(raw_entry, dict):
            return None
        try:
            hour_offset = int(raw_entry.get("hour_offset"))
        except (TypeError, ValueError):
            return None
        target_time = raw_entry.get("target_time")
        forecast_time_raw = raw_entry.get("forecast_time")
        parse_iso = HeatmapService._parse_iso
        forecast_time = parse_iso(forecast_time_raw)
        status = raw_entry.get("weather_status")
        weather = None
        if status == "available":
            try:
                weather = HourlyWeather(
                    forecast_time=forecast_time or parse_iso(target_time),
                    wind_speed_mph=raw_entry.get("wind_speed_mph"),
                    rain_inches_per_hour=raw_entry.get("rain_inches_per_hour"),
                    snow_inches_per_hour=raw_entry.get("snow_inches_per_hour"),
                    weather_code=raw_entry.get("weather_code"),
                )
            except ValueError:
                weather = None
        return WeatherSliceEntry(
            hour_offset=hour_offset,
            target_time=forecast_time or parse_iso(target_time),
            forecast_time=forecast_time,
            weather=weather,
        )

    @staticmethod
    def _parse_iso(value) -> datetime | None:
        if not isinstance(value, str) or not value:
            return None
        try:
            return ensure_utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
        except ValueError:
            return None

    @classmethod
    def _classify_entry(cls, trip, entry: WeatherSliceEntry) -> dict:
        weather = entry.weather
        if weather is None or not weather.is_complete:
            return {
                "hour_offset": entry.hour_offset,
                "forecast_time": to_iso_utc(entry.forecast_time),
                "weather_status": "unavailable",
                "weather": None,
                "risk": cls._risk_payload(RiskCalculator.missing_weather_assessment()),
            }

        assessment = RiskCalculator.assess(
            WeatherValues(
                wind_speed_mph=weather.wind_speed_mph,
                rain_inches_per_hour=weather.rain_inches_per_hour,
                snow_inches_per_hour=weather.snow_inches_per_hour,
            ),
            trip.load_weight_lbs,
        )
        return {
            "hour_offset": entry.hour_offset,
            "forecast_time": to_iso_utc(weather.forecast_time),
            "weather_status": "available",
            "weather": {
                "wind_speed_mph": weather.wind_speed_mph,
                "rain_inches_per_hour": weather.rain_inches_per_hour,
                "snow_inches_per_hour": weather.snow_inches_per_hour,
                "weather_code": weather.weather_code,
            },
            "risk": cls._risk_payload(assessment),
        }

    @classmethod
    def _unavailable_payload(
        cls, *, hour_offset: int, target_time, forecast_time
    ) -> dict:
        return {
            "hour_offset": hour_offset,
            "forecast_time": to_iso_utc(forecast_time) if forecast_time else None,
            "weather_status": "unavailable",
            "weather": None,
            "risk": cls._risk_payload(RiskCalculator.missing_weather_assessment()),
        }

    @staticmethod
    def _risk_payload(assessment) -> dict:
        return {
            "risk_level": assessment.risk_level.value,
            "risk_score": risk_score(assessment.risk_level),
            "base_risk_level": assessment.base_risk_level.value,
            "wind_risk": assessment.wind_risk.value if assessment.wind_risk else None,
            "wind_risk_with_load": (
                assessment.wind_risk_with_load.value if assessment.wind_risk_with_load else None
            ),
            "rain_risk": assessment.rain_risk.value if assessment.rain_risk else None,
            "snow_risk": assessment.snow_risk.value if assessment.snow_risk else None,
            "load_rule_applied": assessment.load_rule_applied,
            "risk_basis": list(assessment.risk_basis),
        }
