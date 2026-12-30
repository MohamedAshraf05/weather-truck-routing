"""Geographic helpers shared by routing, weather and trip modules.

Conventions:
- ``GeoPoint`` stores explicit ``latitude`` / ``longitude`` floats.
- GeoJSON geometries use ``[longitude, latitude]`` coordinate pairs.
- Distances are miles, bearings are radians, angles in degrees.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

EARTH_RADIUS_MILES = 3958.7613
KM_PER_MILE = 1.609344
METERS_PER_MILE = 1609.344


@dataclass(frozen=True)
class GeoPoint:
    latitude: float
    longitude: float


def is_valid_latitude(latitude: float) -> bool:
    return math.isfinite(latitude) and -90.0 <= latitude <= 90.0


def is_valid_longitude(longitude: float) -> bool:
    return math.isfinite(longitude) and -180.0 <= longitude <= 180.0


def is_valid_coordinate(latitude: float, longitude: float) -> bool:
    return is_valid_latitude(latitude) and is_valid_longitude(longitude)


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two WGS84 points in miles."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(a)))


def bearing_radians(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Initial bearing from point 1 to point 2 (radians, clockwise from north)."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_lambda = math.radians(lon2 - lon1)
    y = math.sin(d_lambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(d_lambda)
    return math.atan2(y, x)


def destination_point(
    latitude: float, longitude: float, bearing: float, distance_miles: float
) -> tuple[float, float]:
    """Point reached by travelling ``distance_miles`` along ``bearing`` (radians)."""
    angular = distance_miles / EARTH_RADIUS_MILES
    phi1, lambda1 = math.radians(latitude), math.radians(longitude)
    phi2 = math.asin(
        math.sin(phi1) * math.cos(angular)
        + math.cos(phi1) * math.sin(angular) * math.cos(bearing)
    )
    lambda2 = lambda1 + math.atan2(
        math.sin(bearing) * math.sin(angular) * math.cos(phi1),
        math.cos(angular) - math.sin(phi1) * math.sin(phi2),
    )
    lon_deg = ((math.degrees(lambda2) + 540.0) % 360.0) - 180.0
    return math.degrees(phi2), lon_deg


def coordinate_key(latitude: float, longitude: float, precision: int = 3) -> str:
    """Stable key for a coordinate rounded to ``precision`` decimal places."""
    return f"{round(latitude, precision):.{precision}f},{round(longitude, precision):.{precision}f}"


# ---------------------------------------------------------------------------
# Encoded polyline (Google polyline algorithm, precision 5)
# ---------------------------------------------------------------------------


def _encode_signed(value: int) -> str:
    value = ~(value << 1) if value < 0 else (value << 1)
    chunks = []
    while value >= 0x20:
        chunks.append(chr((0x20 | (value & 0x1F)) + 63))
        value >>= 5
    chunks.append(chr(value + 63))
    return "".join(chunks)


def polyline_encode(coordinates: Sequence[tuple[float, float]], precision: int = 5) -> str:
    """Encode ``(latitude, longitude)`` pairs into an ASCII polyline string."""
    factor = 10**precision
    encoded: list[str] = []
    previous_lat = 0
    previous_lng = 0
    for latitude, longitude in coordinates:
        lat_int = round(latitude * factor)
        lng_int = round(longitude * factor)
        encoded.append(_encode_signed(lat_int - previous_lat))
        encoded.append(_encode_signed(lng_int - previous_lng))
        previous_lat, previous_lng = lat_int, lng_int
    return "".join(encoded)


def polyline_decode(encoded: str, precision: int = 5) -> list[tuple[float, float]]:
    """Decode a polyline into ``(latitude, longitude)`` pairs (used by tests)."""
    factor = 10**precision
    coordinates: list[tuple[float, float]] = []
    index = 0
    latitude = 0
    longitude = 0
    length = len(encoded)

    def _next_value() -> int:
        nonlocal index
        result = 0
        shift = 0
        while True:
            byte = ord(encoded[index]) - 63
            index += 1
            result |= (byte & 0x1F) << shift
            shift += 5
            if byte < 0x20:
                break
        return ~(result >> 1) if (result & 1) else (result >> 1)

    while index < length:
        latitude += _next_value()
        longitude += _next_value()
        coordinates.append((latitude / factor, longitude / factor))
    return coordinates
