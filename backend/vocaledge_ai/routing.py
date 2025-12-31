from django.urls import path

from realtime.consumers import LiveSessionConsumer

websocket_urlpatterns = [
    path("ws/live/<uuid:session_id>/", LiveSessionConsumer.as_asgi()),
]
