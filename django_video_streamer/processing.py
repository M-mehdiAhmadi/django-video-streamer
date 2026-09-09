"""
Video processing: metadata probing and thumbnail extraction via ffmpeg/ffprobe.

These are plain functions, not Celery tasks — ``process_video_async`` below
routes to Celery only if the host project opts in via
``VIDEOSTREAMER_USE_CELERY``. Everything here works with zero extra
dependencies beyond the ``ffmpeg``/``ffprobe`` binaries themselves being
installed on the machine that runs it (they are *not* pip packages; see
README "Requirements").
"""
import json
import mimetypes
import os
import shutil
import subprocess
import tempfile
from contextlib import contextmanager

from django.apps import apps
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage

from .exceptions import VideoProcessingError
from .settings import get_setting


def _run(cmd, timeout):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=True)
    except FileNotFoundError as exc:
        raise VideoProcessingError(
            f"'{cmd[0]}' was not found. Install ffmpeg on this machine "
            "(e.g. `apt install ffmpeg`) or point VIDEOSTREAMER_FFMPEG_BINARY / "
            "VIDEOSTREAMER_FFPROBE_BINARY at its location."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise VideoProcessingError(f"'{cmd[0]}' timed out after {timeout}s.") from exc
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "").strip()[:500]
        raise VideoProcessingError(f"'{cmd[0]}' failed: {stderr}") from exc


@contextmanager
def _local_copy(field_file):
    """Yield a local filesystem path for ``field_file``.

    ffmpeg/ffprobe need a real path on disk. When storage already is the
    local filesystem (the common case for self-hosted deployments) this
    yields the existing path with no copy. For remote storage (S3-compatible,
    etc.) it downloads to a temporary file first and cleans up afterwards.
    """
    storage = field_file.storage
    if isinstance(storage, FileSystemStorage):
        yield field_file.path
        return

    suffix = "." + field_file.name.rsplit(".", 1)[-1] if "." in field_file.name else ""
    fd, tmp_path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as tmp, field_file.open("rb") as source:
            shutil.copyfileobj(source, tmp)
        yield tmp_path
    finally:
        os.unlink(tmp_path)


def probe_video(local_path):
    """Return ``(duration_seconds, width, height)`` for the file at ``local_path``."""
    cmd = [
        get_setting("FFPROBE_BINARY"), "-v", "error",
        "-print_format", "json", "-show_format", "-show_streams",
        local_path,
    ]
    result = _run(cmd, get_setting("PROCESSING_TIMEOUT"))
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise VideoProcessingError("ffprobe returned output that could not be parsed as JSON.") from exc

    duration = None
    fmt_duration = data.get("format", {}).get("duration")
    if fmt_duration:
        duration = float(fmt_duration)

    width = height = None
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video":
            width = stream.get("width")
            height = stream.get("height")
            if duration is None and stream.get("duration"):
                duration = float(stream["duration"])
            break

    return duration, width, height


def generate_thumbnail_bytes(local_path, at_second=None):
    """Return JPEG bytes for a frame extracted at ``at_second`` (default: setting)."""
    at_second = get_setting("THUMBNAIL_AT_SECOND") if at_second is None else at_second
    fd, out_path = tempfile.mkstemp(suffix=".jpg")
    os.close(fd)
    try:
        cmd = [
            get_setting("FFMPEG_BINARY"), "-y",
            "-ss", str(at_second), "-i", local_path,
            "-frames:v", "1", "-q:v", "3",
            out_path,
        ]
        _run(cmd, get_setting("PROCESSING_TIMEOUT"))
        with open(out_path, "rb") as f:
            return f.read()
    finally:
        os.unlink(out_path)


def process_video(video_pk, model_label="django_video_streamer.Video"):
    """Synchronous processing entry point.

    Probes duration/resolution/mime type, optionally extracts a thumbnail,
    and marks the video ready or failed. ``model_label`` is an
    ``"app_label.ModelName"`` string (see ``Model._meta.label``) so this
    works unmodified against a subclass of ``AbstractVideo`` too — no
    swappable-model configuration needed, the caller just tells it which
    concrete model owns this row.

    Safe to call directly, or wrap in a Celery task (see ``tasks.py``).
    """
    model = apps.get_model(model_label)
    video = model.objects.get(pk=video_pk)
    video.mark_processing()

    try:
        with _local_copy(video.file) as local_path:
            duration, width, height = probe_video(local_path)
            mime_type = mimetypes.guess_type(video.file.name)[0] or ""

            update_fields = [
                "status", "updated_at", "duration_seconds", "width",
                "height", "file_size", "mime_type",
            ]
            video.status = video.Status.READY
            video.duration_seconds = duration
            video.width = width
            video.height = height
            video.file_size = video.file.size
            video.mime_type = mime_type

            if get_setting("GENERATE_THUMBNAIL"):
                try:
                    thumb_bytes = generate_thumbnail_bytes(local_path)
                    video.thumbnail.save("thumbnail.jpg", ContentFile(thumb_bytes), save=False)
                    update_fields.append("thumbnail")
                except VideoProcessingError:
                    # A missing poster image shouldn't fail the whole video —
                    # it's still perfectly streamable without one.
                    pass

        video.save(update_fields=update_fields)
    except VideoProcessingError as exc:
        video.mark_failed(str(exc))


def process_video_async(video_pk, model_label="django_video_streamer.Video"):
    """Route processing through Celery if configured, otherwise run inline.

    Called by ``BaseVideoUploadView.trigger_processing`` after a successful
    upload. Runs synchronously by default (zero extra infrastructure
    required); set ``VIDEOSTREAMER_USE_CELERY = True`` once you have a
    Celery worker to move this off the request/response cycle.
    """
    if get_setting("USE_CELERY"):
        from .tasks import process_video_task
        process_video_task.delay(video_pk, model_label)
    else:
        process_video(video_pk, model_label)
