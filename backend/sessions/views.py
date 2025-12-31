from __future__ import annotations

from typing import Any

from django.db.models import Avg
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

# from services.analytics import compute_session_radar, get_energy_vs_sentiment_series

from .models import AcousticMetric, Session, Utterance, VisualMetric
from .serializers import (
    AcousticMetricSerializer,
    SessionSerializer,
    UtteranceSerializer,
    VisualMetricSerializer,
)


class SessionViewSet(viewsets.ModelViewSet):
    queryset = Session.objects.all().order_by("-created_at")
    serializer_class = SessionSerializer

    @action(detail=True, methods=["get"])
    def analytics(self, request: Request, pk: str | None = None) -> Response:
        # TODO: re-enable after librosa install
        # radar = compute_session_radar(session_id=session.id)
        # series = get_energy_vs_sentiment_series(session_id=session.id)
        # payload: dict[str, Any] = {"radar": radar, "energy_sentiment_series": series}
        payload: dict[str, Any] = {"radar": {}, "energy_sentiment_series": []}
        return Response(payload, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"])
    def summary(self, request: Request, pk: str | None = None) -> Response:
        session = self.get_object()
        overall_energy = (
            AcousticMetric.objects.filter(utterance__session=session).aggregate(avg=Avg("energy_db")).get("avg")
        )
        payload: dict[str, Any] = {"overall_energy_db": overall_energy}
        return Response(payload, status=status.HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="metrics_at")
    def metrics_at(self, request: Request, pk: str | None = None) -> Response:
        session = self.get_object()
        try:
            ts = int(request.query_params.get("timestamp_ms", "0"))
        except (TypeError, ValueError):
            ts = 0

        acoustic = (
            AcousticMetric.objects.filter(utterance__session=session)
            .order_by("timestamp_ms")
            .filter(timestamp_ms__gte=ts)
            .first()
            or AcousticMetric.objects.filter(utterance__session=session)
            .order_by("-timestamp_ms")
            .filter(timestamp_ms__lte=ts)
            .first()
        )

        visual = (
            VisualMetric.objects.filter(session=session)
            .order_by("timestamp_ms")
            .filter(timestamp_ms__gte=ts)
            .first()
            or VisualMetric.objects.filter(session=session)
            .order_by("-timestamp_ms")
            .filter(timestamp_ms__lte=ts)
            .first()
        )

        payload: dict[str, Any] = {
            "timestamp_ms": ts,
            "acoustic_metric": AcousticMetricSerializer(acoustic).data if acoustic else None,
            "visual_metric": VisualMetricSerializer(visual).data if visual else None,
        }
        return Response(payload, status=status.HTTP_200_OK)


class UtteranceViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Utterance.objects.all().order_by("start_time")
    serializer_class = UtteranceSerializer


class AcousticMetricViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AcousticMetric.objects.all().order_by("timestamp_ms")
    serializer_class = AcousticMetricSerializer


class VisualMetricViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = VisualMetric.objects.all().order_by("timestamp_ms")
    serializer_class = VisualMetricSerializer
