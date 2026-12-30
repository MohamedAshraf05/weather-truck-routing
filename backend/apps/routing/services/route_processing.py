"""Route geometry validation, measurement and interpolation helpers.

All functions are pure and can be tested without Django models or network access.
"""

from __future__ import annotations

import math
from typing import Any, Sequence

from apps.core.exceptions import InvalidRouteGeometryError
from apps.core.geo import haversine_miles, is_valid_coordinate

Coordinate = tuple[float, float]  # (longitude, latitude)


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def validate_route_geometry(geometry: Any, provider: str) -> list[list[float]]:
    """Validate a GeoJSON LineString and return normalised ``[[lon, lat], ...]``.

    Accepts either ``{"type": "LineString", "coordinates": [...]}`` or the raw
    coordinate list.  Any invalid vertex invalidates the whole geometry.
    """
    if isinstance(geometry, dict):
        if geometry.get("type") != "LineString":
            raise InvalidRouteGeometryError(provider, "A route geometry is not a LineString.")
        coordinates = geometry.get("coordinates")
    else:
        coordinates = geometry

    if not isinstance(coordinates, (list, tuple)):
        raise InvalidRouteGeometryError(provider, "A route geometry has no coordinate list.")

    normalised: list[list[float]] = []
    for position, coordinate in enumerate(coordinates):
        if not isinstance(coordinate, (list, tuple)) or len(coordinate) < 2:
            raise InvalidRouteGeometryError(
                provider, f"Route geometry coordinate {position} is malformed."
            )
        longitude, latitude = coordinate[0], coordinate[1]
        if not _is_number(longitude) or not _is_number(latitude):
            raise InvalidRouteGeometryError(
                provider, f"Route geometry coordinate {position} is not numeric."
            )
        longitude, latitude = float(longitude), float(latitude)
        if not is_valid_coordinate(latitude, longitude):
            raise InvalidRouteGeometryError(
                provider,
                f"Route geometry coordinate {position} is outside valid longitude/latitude ranges.",
            )
        normalised.append([longitude, latitude])

    if len(normalised) < 2:
        raise InvalidRouteGeometryError(
            provider, "A route geometry needs at least two coordinates."
        )
    return normalised


def cumulative_distances_miles(coordinates: Sequence[Sequence[float]]) -> list[float]:
    """Cumulative haversine length along ``[[lon, lat], ...]`` coordinates in miles."""
    if len(coordinates) < 2:
        return [0.0 for _ in coordinates]
    cumulative = [0.0]
    for index in range(1, len(coordinates)):
        lon1, lat1 = coordinates[index - 1][0], coordinates[index - 1][1]
        lon2, lat2 = coordinates[index][0], coordinates[index][1]
        cumulative.append(cumulative[-1] + haversine_miles(lat1, lon1, lat2, lon2))
    return cumulative


def interpolate_along_geometry(
    coordinates: Sequence[Sequence[float]],
    cumulative: Sequence[float],
    target_distance_miles: float,
) -> tuple[float, float]:
    """Return ``(latitude, longitude)`` at ``target_distance_miles`` along a geometry.

    ``cumulative`` must be the cumulative mileages of ``coordinates`` in the
    same units as ``target_distance_miles``.  Interpolation is linear within
    the segment containing the target distance.
    """
    if len(coordinates) < 2 or len(cumulative) != len(coordinates):
        raise ValueError("At least two coordinates and matching cumulative distances are required.")

    total = cumulative[-1]
    if target_distance_miles <= 0 or total <= 0:
        return float(coordinates[0][1]), float(coordinates[0][0])
    if target_distance_miles >= total:
        return float(coordinates[-1][1]), float(coordinates[-1][0])

    # Locate the segment [i, i+1] containing the target distance.
    segment_end = len(cumulative) - 1
    for index in range(1, len(cumulative)):
        if cumulative[index] >= target_distance_miles:
            segment_end = index
            break

    start_cumulative = cumulative[segment_end - 1]
    end_cumulative = cumulative[segment_end]
    segment_length = end_cumulative - start_cumulative
    fraction = (
        0.0 if segment_length <= 0 else (target_distance_miles - start_cumulative) / segment_length
    )
    fraction = min(1.0, max(0.0, fraction))

    lon1, lat1 = float(coordinates[segment_end - 1][0]), float(coordinates[segment_end - 1][1])
    lon2, lat2 = float(coordinates[segment_end][0]), float(coordinates[segment_end][1])
    latitude = lat1 + (lat2 - lat1) * fraction
    longitude = lon1 + (lon2 - lon1) * fraction
    return latitude, longitude


def bounds_from_geometry(coordinates: Sequence[Sequence[float]]) -> dict[str, float]:
    longitudes = [float(point[0]) for point in coordinates]
    latitudes = [float(point[1]) for point in coordinates]
    return {
        "min_latitude": min(latitudes),
        "min_longitude": min(longitudes),
        "max_latitude": max(latitudes),
        "max_longitude": max(longitudes),
    }
