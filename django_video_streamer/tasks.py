"""
Optional Celery integration.

This module is only imported when ``VIDEOSTREAMER_USE_CELERY`` is enabled
(see ``processing.process_video_async``), so a host project that never
turns that setting on never needs Celery installed at all (Rule 5 — no
heavy mandatory dependencies). Install the ``celery`` extra to use it:

    pip install "django-video-streamer[celery]"
"""
try:
    from celery import shared_task
except ImportError:  # pragma: no cover - exercised only when celery is absent
    shared_task = None


if shared_task is not None:

    @shared_task(bind=True, max_retries=3, default_retry_delay=30)
    def process_video_task(self, video_pk, model_label="django_video_streamer.Video"):
        from .processing import process_video

        process_video(video_pk, model_label)
