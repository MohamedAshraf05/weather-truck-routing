"""Weather provider factory driven by Django settings."""

from __future__ import annotations

from django.conf import settings

from apps.core.exceptions import ProviderConfigurationError
from apps.weather.services.open_meteo import OpenMeteoWeatherProvider
from apps.weather.services.weather_provider import WeatherProvider


def get_weather_provider() -> WeatherProvider:
    name = getattr(settings, "WEATHER_PROVIDER", "open_meteo")
    if name == OpenMeteoWeatherProvider.name:
        return OpenMeteoWeatherProvider(
            base_url=settings.OPEN_METEO_BASE_URL,
            api_key=settings.OPEN_METEO_API_KEY,
            batch_size=settings.OPEN_METEO_REQUEST_BATCH_SIZE,
        )
    raise ProviderConfigurationError(name, f"Unsupported weather provider '{name}'.")
