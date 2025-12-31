import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "vocaledge_ai.settings")

app = Celery("vocaledge_ai")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
