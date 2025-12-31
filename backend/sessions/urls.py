from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import AcousticMetricViewSet, SessionViewSet, UtteranceViewSet, VisualMetricViewSet

router = DefaultRouter()
router.register(r"sessions", SessionViewSet, basename="session")
router.register(r"utterances", UtteranceViewSet, basename="utterance")
router.register(r"acoustic-metrics", AcousticMetricViewSet, basename="acousticmetric")
router.register(r"visual-metrics", VisualMetricViewSet, basename="visualmetric")

urlpatterns = [
    path("", include(router.urls)),
]
