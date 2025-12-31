from __future__ import annotations

from django.contrib import admin

from .models import AcousticMetric, Session, Utterance, VisualMetric

admin.site.register(Session)
admin.site.register(Utterance)
admin.site.register(AcousticMetric)
admin.site.register(VisualMetric)
