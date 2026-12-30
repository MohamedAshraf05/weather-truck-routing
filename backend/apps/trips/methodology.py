"""Explicitly documented methodology decisions and assumptions.

These are surfaced through the API (``assumptions`` in trip detail) and
reproduced in the README so they are never silent inventions.
"""

from __future__ import annotations

METHODOLOGY_VERSION = "1.0"

ASSUMPTIONS: list[dict[str, str]] = [
    {
        "id": "A1",
        "title": "Combining weather conditions at a checkpoint",
        "decision": (
            "A checkpoint's overall risk is the most severe classification among its "
            "conditions: wind after load adjustment, rain and snow. No averaging or "
            "weighting between conditions is applied. The load-unaware wind result and "
            "the base overall risk are preserved alongside the final risk."
        ),
    },
    {
        "id": "A2",
        "title": "Numerical average risk score",
        "decision": (
            "Risk levels are scored low=0, moderate=1, high=2, severe=3, no_travel=4. "
            "The route average risk score is the distance-weighted mean of checkpoint "
            "scores, where each checkpoint's weight is its midpoint/Voronoi cell length "
            "along the route. Risk miles are sums of those weights grouped by final risk."
        ),
    },
    {
        "id": "A3",
        "title": "Missing or incomplete weather",
        "decision": (
            "Missing weather is never treated as safe. If no usable forecast can be "
            "matched for a checkpoint (provider returned no slot, or wind/rain/snow has "
            "a missing value), the checkpoint is classified as no_travel with "
            "weather_status='unavailable' and risk_basis=['missing_weather']. Heatmap "
            "cells likewise classify missing hours as no_travel and never fabricate data "
            "beyond the provider horizon."
        ),
    },
    {
        "id": "A4",
        "title": "Routes containing No-Travel conditions",
        "decision": (
            "Routes with any No-Travel miles are flagged has_no_travel_conditions=true "
            "and are never recommended while a route without No-Travel conditions exists. "
            "If every available route contains No-Travel conditions, no route is "
            "recommended (recommendation.status='no_safe_route', recommended_route=null); "
            "all routes are still returned and ranked for information."
        ),
    },
    {
        "id": "A5",
        "title": "Forecast time matching and heatmap base time",
        "decision": (
            "Each checkpoint's ETA (and each heatmap hour offset) is matched to the "
            "closest hourly provider forecast slot; equidistant slots resolve to the "
            "later slot. A slot more than one hour away is not a usable forecast for "
            "that time, so the time is treated as missing weather (never clamped or "
            "extrapolated). Heatmap offsets 0-48 are relative to the trip's departure "
            "time (offset 0 = departure_time)."
        ),
    },
    {
        "id": "A6",
        "title": "Deterministic tie-break",
        "decision": (
            "Recommendation compares the four criteria lexicographically (severe miles, "
            "high miles, average risk score, duration) using the values as reported "
            "(miles 2 dp, average score 4 dp, minutes 2 dp). If all four are equal, the "
            "route returned earlier by the provider (lower alternative_index) wins."
        ),
    },
]
