"""Root URL configuration for the Weather-Aware Truck Routing backend."""

from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import RedirectView
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from apps.core.views import HealthCheckView, not_found

urlpatterns = [
    path("", RedirectView.as_view(url="/api/docs/", permanent=False), name="root-redirect"),
    path("admin/", admin.site.urls),
    # Business API
    path("api/v1/health/", HealthCheckView.as_view(), name="health"),
    path("api/v1/trips/", include("apps.trips.urls")),
    # OpenAPI schema and documentation
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    # Keep unknown API paths on the JSON error envelope even when DEBUG=True,
    # since Django's debug technical 404 page would otherwise return HTML.
    re_path(r"^api(?:/.*)?$", not_found, name="api-not-found"),
]

# Uniform JSON error envelope for errors raised outside DRF views.
handler404 = "apps.core.views.not_found"
handler500 = "apps.core.views.server_error"
