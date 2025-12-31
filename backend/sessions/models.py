from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class TrackType(models.TextChoices):
    INTERVIEW = "INTERVIEW", "Interview"
    PITCH = "PITCH", "Pitch"


class Session(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True)
    track_type = models.CharField(max_length=32, choices=TrackType.choices)
    overall_score = models.FloatField(null=True, blank=True)
    context_metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Session({self.id})"


class Utterance(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="utterances")
    transcript = models.TextField(blank=True, default="")
    start_time = models.DateTimeField(null=True, blank=True)
    end_time = models.DateTimeField(null=True, blank=True)
    sentiment = models.CharField(max_length=32, null=True, blank=True)
    confidence = models.FloatField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    def __str__(self) -> str:
        return f"Utterance({self.id})"


class AcousticMetric(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    utterance = models.ForeignKey(Utterance, on_delete=models.CASCADE, related_name="acoustic_metrics")
    timestamp_ms = models.PositiveIntegerField()
    pitch_hz = models.FloatField(null=True, blank=True)
    jitter = models.FloatField(null=True, blank=True)
    shimmer = models.FloatField(null=True, blank=True)
    energy_db = models.FloatField(null=True, blank=True)
    spectral_centroid_hz = models.FloatField(null=True, blank=True)


class VisualMetric(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="visual_metrics")
    timestamp_ms = models.PositiveIntegerField()
    eye_contact_score = models.FloatField(null=True, blank=True)
    blink_rate = models.FloatField(null=True, blank=True)
    smile_score = models.FloatField(null=True, blank=True)
