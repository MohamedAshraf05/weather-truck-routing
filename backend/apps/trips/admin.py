"""Django admin registrations for trip data (read-only operational view)."""

from django.contrib import admin

from apps.trips.models import Checkpoint, CorridorCell, Route, RouteRiskSummary, Trip


class RouteInline(admin.TabularInline):
    model = Route
    extra = 0
    readonly_fields = ("public_id", "label", "distance_miles", "duration_seconds", "is_recommended", "rank")


@admin.register(Trip)
class TripAdmin(admin.ModelAdmin):
    list_display = (
        "public_id",
        "origin_label",
        "destination_label",
        "departure_time",
        "load_weight_lbs",
        "checkpoint_interval_miles",
        "status",
        "recommendation_status",
        "created_at",
    )
    list_filter = ("status", "recommendation_status", "checkpoint_interval_miles")
    search_fields = ("public_id", "origin_label", "destination_label")
    readonly_fields = ("public_id", "created_at", "updated_at")
    inlines = [RouteInline]


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ("public_id", "trip", "label", "rank", "is_recommended", "distance_miles", "duration_seconds")
    list_filter = ("is_recommended", "has_no_travel_conditions")
    readonly_fields = ("public_id", "created_at", "updated_at")


@admin.register(Checkpoint)
class CheckpointAdmin(admin.ModelAdmin):
    list_display = ("route", "sequence", "distance_from_origin_miles", "risk_level", "weather_status", "estimated_arrival_time")
    list_filter = ("risk_level", "weather_status")
    readonly_fields = ("created_at", "updated_at")


@admin.register(RouteRiskSummary)
class RouteRiskSummaryAdmin(admin.ModelAdmin):
    list_display = ("route", "total_distance_miles", "average_risk_score", "max_risk_level", "weather_data_complete")
    readonly_fields = ("created_at", "updated_at")


@admin.register(CorridorCell)
class CorridorCellAdmin(admin.ModelAdmin):
    list_display = ("trip", "cell_index", "cell_key", "latitude", "longitude")
    readonly_fields = ("public_id", "created_at", "updated_at")
