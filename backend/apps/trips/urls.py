"""URL routing for the trips API, mounted at /api/v1/trips/."""

from django.urls import path

from apps.trips.views import (
    RouteCheckpointsView,
    RouteDetailView,
    RouteRiskView,
    TripDetailView,
    TripForecastView,
    TripHeatmapView,
    TripListCreateView,
    TripRecommendationView,
    TripRoutesView,
)

urlpatterns = [
    path("", TripListCreateView.as_view(), name="trip-list-create"),
    path("<str:trip_id>/", TripDetailView.as_view(), name="trip-detail"),
    path("<str:trip_id>/routes/", TripRoutesView.as_view(), name="trip-routes"),
    path("<str:trip_id>/routes/<str:route_id>/", RouteDetailView.as_view(), name="trip-route-detail"),
    path(
        "<str:trip_id>/routes/<str:route_id>/checkpoints/",
        RouteCheckpointsView.as_view(),
        name="trip-route-checkpoints",
    ),
    path(
        "<str:trip_id>/routes/<str:route_id>/risks/",
        RouteRiskView.as_view(),
        name="trip-route-risks",
    ),
    path(
        "<str:trip_id>/recommendation/",
        TripRecommendationView.as_view(),
        name="trip-recommendation",
    ),
    path("<str:trip_id>/heatmap/", TripHeatmapView.as_view(), name="trip-heatmap"),
    path("<str:trip_id>/forecast/", TripForecastView.as_view(), name="trip-forecast"),
]
