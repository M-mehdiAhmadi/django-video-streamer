import uuid

import jdatetime
from django.core import signing
from django.db import models
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from .settings import get_setting


def video_upload_path(instance, filename):
    """Store the original upload under a UUID-namespaced path.

    Using ``instance.id`` (already assigned when the field is populated,
    see ``AbstractVideo.id``) instead of the original filename keeps
    storage paths unguessable and collision-free.
    """
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    return f"videos/{instance.id}/original.{ext}"


def thumbnail_upload_path(instance, filename):
    return f"videos/{instance.id}/thumbnail.jpg"


class AbstractVideo(models.Model):
    """
    Core abstract model for an uploaded video.

    Every ``django_video_streamer`` consumer is expected to either use
    this as-is (via the ready-to-use ``Video`` concrete model shipped
    alongside it) or subclass it to add project-specific fields, e.g.:

        from django_video_streamer.models import AbstractVideo

        class LessonVideo(AbstractVideo):
            course = models.ForeignKey("courses.Course", on_delete=models.CASCADE, related_name="videos")

    If you subclass, point your own views at your subclass by overriding
    the ``model``/``queryset`` attribute (see README "Customization").
    ``AbstractVideo`` itself never references any host-project model
    (Rule 1) — it has no idea what a "Course" or "Ticket" is.
    """

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        PROCESSING = "processing", _("Processing")
        READY = "ready", _("Ready")
        FAILED = "failed", _("Failed")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(_("Title"), max_length=255, blank=True)
    file = models.FileField(_("File"), upload_to=video_upload_path, max_length=500)
    thumbnail = models.FileField(
        _("Thumbnail"), upload_to=thumbnail_upload_path, max_length=500, blank=True, null=True
    )
    status = models.CharField(
        _("Status"), max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    error_message = models.TextField(_("Error message"), blank=True)
    duration_seconds = models.FloatField(_("Duration (seconds)"), null=True, blank=True)
    width = models.PositiveIntegerField(_("Width"), null=True, blank=True)
    height = models.PositiveIntegerField(_("Height"), null=True, blank=True)
    file_size = models.PositiveBigIntegerField(_("File size (bytes)"), null=True, blank=True)
    mime_type = models.CharField(_("MIME type"), max_length=100, blank=True)
    metadata = models.JSONField(_("Extra metadata"), default=dict, blank=True)
    created_at = models.DateTimeField(_("Created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("Updated at"), auto_now=True)

    class Meta:
        abstract = True
        verbose_name = _("Video")
        verbose_name_plural = _("Videos")
        ordering = ["-created_at"]

    def __str__(self):
        return self.title or str(self.id)

    # ------------------------------------------------------------------
    # Lifecycle helpers — call these from processing.py or your own hooks
    # ------------------------------------------------------------------
    def mark_processing(self):
        self.status = self.Status.PROCESSING
        self.save(update_fields=["status", "updated_at"])

    def mark_ready(self, *, duration_seconds=None, width=None, height=None, file_size=None, mime_type=None):
        update_fields = ["status", "updated_at"]
        self.status = self.Status.READY
        for field, value in (
            ("duration_seconds", duration_seconds),
            ("width", width),
            ("height", height),
            ("file_size", file_size),
            ("mime_type", mime_type),
        ):
            if value is not None:
                setattr(self, field, value)
                update_fields.append(field)
        self.save(update_fields=update_fields)

    def mark_failed(self, error_message=""):
        self.status = self.Status.FAILED
        self.error_message = error_message
        self.save(update_fields=["status", "error_message", "updated_at"])

    @property
    def is_ready(self):
        return self.status == self.Status.READY

    # ------------------------------------------------------------------
    # Streaming URL (plain or signed — e.g. for links shared without login)
    # ------------------------------------------------------------------
    def get_streaming_url(self, request=None, signed=False):
        """Build the URL for this video's stream view.

        Requires ``django_video_streamer.urls`` (or an equivalent URL
        registered under the name in ``VIDEOSTREAMER_STREAM_URL_NAME``) to
        be wired into the host project. Pass ``signed=True`` to append a
        time-limited token that ``BaseVideoStreamView`` accepts in place
        of ``has_access()`` — useful for emailed links or embeds outside a
        logged-in session. The token's validity window is controlled
        server-side by ``VIDEOSTREAMER_SIGNED_URL_MAX_AGE``; it cannot be
        widened by editing the URL, since the window is never read from
        request data.
        """
        path = reverse(get_setting("STREAM_URL_NAME"), args=[self.pk])
        if signed:
            token = signing.dumps({"video_id": str(self.pk)}, salt="django_video_streamer.stream")
            path = f"{path}?token={token}"
        if request is not None:
            return request.build_absolute_uri(path)
        return path

    def verify_stream_token(self, token, max_age=None):
        """Validate a token produced by ``get_streaming_url(signed=True)``.

        ``max_age`` defaults to ``VIDEOSTREAMER_SIGNED_URL_MAX_AGE``. Only
        pass an explicit value from trusted server-side code — never from
        request data, or the expiry window becomes attacker-controlled.
        """
        if max_age is None:
            max_age = get_setting("SIGNED_URL_MAX_AGE")
        try:
            data = signing.loads(token, max_age=max_age, salt="django_video_streamer.stream")
        except signing.BadSignature:
            return False
        return str(data.get("video_id")) == str(self.pk)

    # ------------------------------------------------------------------
    # Jalali display helpers (house convention — see django_zarinpal_gateway)
    # ------------------------------------------------------------------
    @staticmethod
    def to_jalali(dt):
        return jdatetime.datetime.fromgregorian(datetime=dt) if dt else None

    @property
    def created_at_jalali(self):
        return self.to_jalali(self.created_at)

    def get_created_at_jalali_display(self):
        return self.created_at_jalali.strftime("%Y/%m/%d %H:%M:%S") if self.created_at_jalali else "-"


class Video(AbstractVideo):
    """Ready-to-use concrete model for consumers who don't need custom fields."""

    class Meta(AbstractVideo.Meta):
        pass
