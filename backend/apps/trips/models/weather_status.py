"""Shared weather availability choices for checkpoints."""

from __future__ import annotations

from django.db import models


class WeatherStatus(models.TextChoices):
    AVAILABLE = "available", "Available"
    UNAVAILABLE = "unavailable", "Unavailable"
