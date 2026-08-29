from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class DjangoVideoStreamerConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "django_video_streamer"
    verbose_name = _("Video Streamer")
