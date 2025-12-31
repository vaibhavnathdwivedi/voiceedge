from __future__ import annotations

from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from sessions.views import SessionViewSet, UtteranceViewSet

router = DefaultRouter()
router.register(r"sessions", SessionViewSet, basename="session")
router.register(r"utterances", UtteranceViewSet, basename="utterance")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include(router.urls)),
]
