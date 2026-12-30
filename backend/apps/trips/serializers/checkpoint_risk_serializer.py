"""Checkpoint risk classification serializer."""

from __future__ import annotations

from rest_framework import serializers

from apps.risk_engine.rules import risk_score


class CheckpointRiskSerializer(serializers.Serializer):
    risk_level = serializers.CharField()
    risk_score = serializers.SerializerMethodField()
    base_risk_level = serializers.CharField()
    wind_risk = serializers.CharField(allow_null=True)
    wind_risk_with_load = serializers.CharField(allow_null=True)
    rain_risk = serializers.CharField(allow_null=True)
    snow_risk = serializers.CharField(allow_null=True)
    load_rule_applied = serializers.CharField(allow_blank=True, allow_null=True)
    risk_basis = serializers.ListField(child=serializers.CharField())
    base_risk_basis = serializers.ListField(child=serializers.CharField())

    def get_risk_score(self, obj) -> int:
        return risk_score(obj.risk_level)
