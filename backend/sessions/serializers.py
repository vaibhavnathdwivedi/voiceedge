from __future__ import annotations

from rest_framework import serializers

from .models import AcousticMetric, Session, Utterance, VisualMetric


class SessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Session
        fields = ["id", "track_type", "overall_score", "context_metadata", "created_at"]


class UtteranceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Utterance
        fields = [
            "id",
            "session",
            "transcript",
            "start_time",
            "end_time",
            "sentiment",
            "confidence",
            "metadata",
        ]


class AcousticMetricSerializer(serializers.ModelSerializer):
    class Meta:
        model = AcousticMetric
        fields = [
            "id",
            "utterance",
            "timestamp_ms",
            "pitch_hz",
            "jitter",
            "shimmer",
            "energy_db",
            "spectral_centroid_hz",
        ]


class VisualMetricSerializer(serializers.ModelSerializer):
    class Meta:
        model = VisualMetric
        fields = ["id", "session", "timestamp_ms", "eye_contact_score", "blink_rate", "smile_score"]
