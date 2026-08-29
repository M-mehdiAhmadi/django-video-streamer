"""Root urlconf for the test suite only — mirrors how a consumer includes
this app (see README "Quick start"). Not shipped in the built package."""
from django.urls import include, path

urlpatterns = [
    path("videos/", include("django_video_streamer.urls")),
]
