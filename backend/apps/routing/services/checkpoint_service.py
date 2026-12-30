"""Checkpoint planning along actual route geometry.

Checkpoints are placed every ``interval_miles`` of the route's *driving
distance* measured along the real polyline (not a straight line), starting at
the origin and always ending at the destination.  Their estimated arrival time
is linearly interpolated from the route's departure time and driving duration::

    eta(checkpoint) = departure_time + (distance / route_distance) * route_duration

Each checkpoint also receives a ``represented_miles`` weight implementing the
midpoint / Voronoi cell split used for distance-based risk aggregation:

* the origin owns the first half segment (0 .. d1/2);
* the destination owns the last half segment ((d_{n-1} + D)/2 .. D);
* every interior checkpoint owns the half of each adjacent segment facing it.

The weights always sum exactly to the route distance.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Sequence

from apps.core.geo import haversine_miles
from apps.routing.services.route_processing import (
    bounds_from_geometry,
    cumulative_distances_miles,
    interpolate_along_geometry,
    validate_route_geometry,
)


@dataclass(frozen=True)
class CheckpointPlan:
    sequence: int
    distance_from_origin_miles: float
    represented_miles: float
    latitude: float
    longitude: float
    estimated_arrival_time: datetime
    is_destination: bool
    geometry_fraction: float


@dataclass(frozen=True)
class CheckpointPlanResult:
    checkpoints: list[CheckpointPlan]
    route_distance_miles: float
    geometry_length_miles: float
    distance_scale_factor: float


class CheckpointService:
    @classmethod
    def build_plan(
        cls,
        geometry: Sequence[Sequence[float]],
        route_distance_miles: float,
        duration_seconds: float,
        departure_time: datetime,
        *,
        interval_miles: float,
        min_separation_miles: float = 0.5,
        provider: str = "routing",
    ) -> CheckpointPlanResult:
        coordinates = validate_route_geometry(geometry, provider)
        if route_distance_miles <= 0:
            raise ValueError("route_distance_miles must be positive.")
        if duration_seconds <= 0:
            raise ValueError("duration_seconds must be positive.")
        if interval_miles <= 0:
            raise ValueError("interval_miles must be positive.")

        total_distance = float(route_distance_miles)
        geometry_cumulative = cumulative_distances_miles(coordinates)
        geometry_length = geometry_cumulative[-1]
        if geometry_length <= 0:
            raise ValueError("Route geometry has zero length.")

        # Scale geometry distance to the provider's driving distance so that
        # checkpoint distances are true route distances.
        scale = total_distance / geometry_length
        scaled_cumulative = [distance * scale for distance in geometry_cumulative]

        target_distances: list[tuple[float, bool]] = [(0.0, False)]
        step_index = 1
        while True:
            distance = step_index * float(interval_miles)
            # A regular checkpoint too close to the destination is replaced by
            # the destination checkpoint to avoid duplicates / near duplicates.
            if distance >= total_distance - float(min_separation_miles):
                break
            if distance > 0:
                target_distances.append((distance, False))
            step_index += 1
        target_distances.append((total_distance, True))

        distance_values = [item[0] for item in target_distances]
        weights = cls._voronoi_weights(distance_values, total_distance)

        checkpoints: list[CheckpointPlan] = []
        for sequence, ((distance, is_destination), weight) in enumerate(zip(target_distances, weights)):
            latitude, longitude = interpolate_along_geometry(
                coordinates, scaled_cumulative, distance
            )
            fraction = min(1.0, max(0.0, distance / total_distance))
            eta = departure_time + timedelta(seconds=fraction * float(duration_seconds))
            checkpoints.append(
                CheckpointPlan(
                    sequence=sequence,
                    distance_from_origin_miles=round(distance, 6),
                    represented_miles=round(weight, 6),
                    latitude=round(latitude, 6),
                    longitude=round(longitude, 6),
                    estimated_arrival_time=eta,
                    is_destination=is_destination,
                    geometry_fraction=round(fraction, 8),
                )
            )

        return CheckpointPlanResult(
            checkpoints=checkpoints,
            route_distance_miles=total_distance,
            geometry_length_miles=geometry_length,
            distance_scale_factor=scale,
        )

    @staticmethod
    def _voronoi_weights(distances: list[float], total_distance: float) -> list[float]:
        count = len(distances)
        if count == 1:
            return [total_distance]
        weights: list[float] = []
        for index in range(count):
            if index == 0:
                upper = (distances[0] + distances[1]) / 2.0
                lower = 0.0
            elif index == count - 1:
                lower = (distances[index - 1] + distances[index]) / 2.0
                upper = total_distance
            else:
                lower = (distances[index - 1] + distances[index]) / 2.0
                upper = (distances[index] + distances[index + 1]) / 2.0
            weights.append(max(0.0, upper - lower))
        return weights

    @staticmethod
    def straight_line_distance_miles(
        latitude_1: float, longitude_1: float, latitude_2: float, longitude_2: float
    ) -> float:
        return haversine_miles(latitude_1, longitude_1, latitude_2, longitude_2)

    @staticmethod
    def geometry_bounds(geometry: Sequence[Sequence[float]]) -> dict[str, float]:
        return bounds_from_geometry(geometry)
