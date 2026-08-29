"""
Default configuration values for django_video_streamer.

Per the project's Rule 4 (config always comes from the host project's
settings.py, never hardcoded), every value below can be overridden by
defining the matching ``VIDEOSTREAMER_*`` key in the host's settings.py.
Nothing here is read directly — call ``get_setting(name)`` (or read the
``DEFAULTS`` dict for the fallback) from anywhere in this app instead of
hardcoding a value.

Example override in the host project::

    VIDEOSTREAMER_MAX_UPLOAD_SIZE = 1024 * 1024 * 1024  # 1 GB
    VIDEOSTREAMER_USE_CELERY = True
"""
from django.conf import settings

PREFIX = "VIDEOSTREAMER_"

DEFAULTS = {
    # --- Upload validation ---
    "MAX_UPLOAD_SIZE": 500 * 1024 * 1024,  # 500 MB
    "ALLOWED_EXTENSIONS": ["mp4", "mov", "m4v", "webm", "mkv", "avi"],

    # --- Processing (metadata probe + thumbnail extraction) ---
    "GENERATE_THUMBNAIL": True,
    "THUMBNAIL_AT_SECOND": 1,
    "FFMPEG_BINARY": "ffmpeg",
    "FFPROBE_BINARY": "ffprobe",
    "PROCESSING_TIMEOUT": 120,  # seconds, per ffmpeg/ffprobe subprocess call
    "USE_CELERY": False,

    # --- Streaming / access control ---
    "STREAM_URL_NAME": "video_streamer:stream",
    "SIGNED_URL_MAX_AGE": 3600,  # seconds
    "USE_X_ACCEL_REDIRECT": False,
    "X_ACCEL_LOCATION": "/protected-media",
    "STREAM_CHUNK_SIZE": 8192,
}


def get_setting(name):
    """Return the effective value of VIDEOSTREAMER_<name>.

    Reads ``settings.VIDEOSTREAMER_<name>`` from the host project if it is
    defined, otherwise falls back to ``DEFAULTS[name]``. Raises
    ``AttributeError`` for unknown setting names so typos fail loudly
    instead of silently returning ``None``.
    """
    if name not in DEFAULTS:
        raise AttributeError(f"Unknown django_video_streamer setting: {name!r}")
    return getattr(settings, PREFIX + name, DEFAULTS[name])
