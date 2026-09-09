"""
Optional default routes. Wiring these in gets you working endpoints
immediately:

    # host project's urls.py
    path("videos/", include("django_video_streamer.urls")),

If you subclassed any view to customize behavior, skip this file and wire
your own urls.py pointing at your subclasses instead — this is a
convenience default, not a requirement.
"""
from django.urls import path

from .views import (
    BaseVideoStatusView,
    BaseVideoStreamView,
    BaseVideoThumbnailView,
    BaseVideoUploadView,
)

app_name = "video_streamer"

urlpatterns = [
    path("upload/", BaseVideoUploadView.as_view(), name="upload"),
    path("<uuid:pk>/stream/", BaseVideoStreamView.as_view(), name="stream"),
    path("<uuid:pk>/thumbnail/", BaseVideoThumbnailView.as_view(), name="thumbnail"),
    path("<uuid:pk>/status/", BaseVideoStatusView.as_view(), name="status"),
]
