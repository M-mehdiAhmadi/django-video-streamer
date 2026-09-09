# django-video-streamer

Reusable Django app providing core infrastructure for video upload, processing, and access-controlled streaming — drop it into any Django project that needs to host and serve its own videos.

## Table of contents

- [Requirements](#requirements)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Usage](#usage)
  - [Models](#models)
  - [Views](#views)
  - [Template tag](#template-tag)
- [Production streaming](#production-streaming)
- [Background processing with Celery](#background-processing-with-celery)
- [Customization reference](#customization-reference)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)

## Requirements

- Python >= 3.11
- Django >= 5.2
- **ffmpeg / ffprobe installed on the machine that processes uploads.** These are system binaries, not pip packages — install them via your OS package manager (`apt install ffmpeg` on Debian/Ubuntu). Processing (duration/resolution probing and thumbnail extraction) is the only feature that needs them; upload and streaming work without them.

## Installation

```bash
pip install git+https://github.com/M-mehdiAhmadi/django-video-streamer.git
```

Add the app:

```python
# settings.py
INSTALLED_APPS = [
    ...
    "django_video_streamer",
]
```

Run migrations:

```bash
python manage.py migrate
```

## Quick start

The fastest path uses the package's ready-to-use `Video` model and default views as-is.

```python
# urls.py
from django.urls import include, path

urlpatterns = [
    ...
    path("videos/", include("django_video_streamer.urls")),
]
```

This gives you, out of the box:

| Method | URL | Name | Does |
|---|---|---|---|
| POST | `/videos/upload/` | `video_streamer:upload` | Upload a file, returns `{"id": ..., "status": ...}` |
| GET | `/videos/<uuid>/stream/` | `video_streamer:stream` | Stream the video (Range-request aware) |
| GET | `/videos/<uuid>/status/` | `video_streamer:status` | Poll processing status as JSON |
| GET | `/videos/<uuid>/thumbnail/` | `video_streamer:thumbnail` | The generated poster image |

By default, `upload` and `stream` require `request.user.is_authenticated`. Override the relevant hook (see [Customization reference](#customization-reference)) to change that — the package makes no other assumption about your permission model.

## Configuration

Every setting is optional; all have sane defaults. Define only the ones you want to change, in your project's `settings.py`, prefixed `VIDEOSTREAMER_`:

| Setting | Default | Purpose |
|---|---|---|
| `VIDEOSTREAMER_MAX_UPLOAD_SIZE` | `500 * 1024 * 1024` (500 MB) | Rejects larger uploads at the form level |
| `VIDEOSTREAMER_ALLOWED_EXTENSIONS` | `["mp4", "mov", "m4v", "webm", "mkv", "avi"]` | Rejects other extensions at the form level |
| `VIDEOSTREAMER_GENERATE_THUMBNAIL` | `True` | Extract a poster frame during processing |
| `VIDEOSTREAMER_THUMBNAIL_AT_SECOND` | `1` | Which second to grab the poster frame from |
| `VIDEOSTREAMER_FFMPEG_BINARY` / `_FFPROBE_BINARY` | `"ffmpeg"` / `"ffprobe"` | Path to the binaries, if not on `PATH` |
| `VIDEOSTREAMER_PROCESSING_TIMEOUT` | `120` | Seconds before an ffmpeg/ffprobe call is killed |
| `VIDEOSTREAMER_USE_CELERY` | `False` | Route processing through Celery instead of running inline |
| `VIDEOSTREAMER_STREAM_URL_NAME` | `"video_streamer:stream"` | URL name used by `Video.get_streaming_url()` |
| `VIDEOSTREAMER_SIGNED_URL_MAX_AGE` | `3600` | Validity window (seconds) for signed streaming links |
| `VIDEOSTREAMER_USE_X_ACCEL_REDIRECT` | `False` | Let Nginx serve bytes directly — see [Production streaming](#production-streaming) |
| `VIDEOSTREAMER_X_ACCEL_LOCATION` | `"/protected-media"` | The Nginx `internal` location prefix |

## Usage

### Models

Use the ready-to-use `Video` model directly — no configuration needed, it's what `django_video_streamer.urls` and the default views already point at.

```python
from django_video_streamer.models import Video

Video.objects.create(file=my_uploaded_file, title="Product demo")
```

If you need extra fields (e.g. attaching a video to something in your own project), subclass `AbstractVideo` in one of your own apps instead:

```python
# yourapp/models.py
from django.conf import settings
from django.db import models
from django_video_streamer.models import AbstractVideo


class LessonVideo(AbstractVideo):
    course = models.ForeignKey("courses.Course", on_delete=models.CASCADE, related_name="videos")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
```

`AbstractVideo` never imports anything from your project — you're always the one adding the link back to your own models, never the other way around.

Then point your own views at it (see below) rather than including `django_video_streamer.urls` as-is.

### Views

Every view is a small, subclassable class with one or two hook methods — override only what you need:

```python
# yourapp/views.py
from django_video_streamer.views import BaseVideoUploadView, BaseVideoStreamView

from .models import LessonVideo


class LessonVideoUploadView(BaseVideoUploadView):
    model = LessonVideo

    def has_upload_permission(self, request):
        return request.user.is_authenticated and request.user.is_instructor

    def before_save(self, video):
        video.course_id = self.request.POST["course_id"]


class LessonVideoStreamView(BaseVideoStreamView):
    model = LessonVideo

    def has_access(self, request, video):
        return request.user.is_authenticated and video.course.is_enrolled(request.user)
```

```python
# yourapp/urls.py
from django.urls import path
from .views import LessonVideoUploadView, LessonVideoStreamView

urlpatterns = [
    path("lessons/videos/upload/", LessonVideoUploadView.as_view(), name="lesson-video-upload"),
    path("lessons/videos/<uuid:pk>/stream/", LessonVideoStreamView.as_view(), name="lesson-video-stream"),
]
```

See [Customization reference](#customization-reference) for the full hook list.

### Template tag

```django
{% load video_streamer_tags %}
{% video_player video %}
```

Renders a plain, unstyled `<video>` element pointed at the streaming URL (or a "processing…" / "failed" placeholder). This is a convenience default, not a design system — override `django_video_streamer/player.html` in your own templates directory (standard Django template-override lookup) to match your site.

## Production streaming

The built-in Range-request fallback (`FileResponse` + manual `Range` handling) works everywhere with zero configuration, but it pipes every byte of every video through the Python process — fine for development or light traffic, wasteful at scale.

For real production traffic, let Nginx serve the bytes directly and keep Django out of the data path entirely:

```nginx
# nginx.conf
location /protected-media/ {
    internal;                      # unreachable directly; only via X-Accel-Redirect
    alias /path/to/your/media/;    # matches MEDIA_ROOT
}
```

```python
# settings.py
VIDEOSTREAMER_USE_X_ACCEL_REDIRECT = True
VIDEOSTREAMER_X_ACCEL_LOCATION = "/protected-media"
```

Django still runs `has_access()` / token verification on every request — it just stops being the one pushing gigabytes of video through a WSGI worker. Nginx natively supports `Range` requests (seeking/scrubbing) on the `internal` location for free.

## Background processing with Celery

Processing (probe + thumbnail) runs synchronously by default — no infrastructure required. Once you have a Celery worker:

```bash
pip install "django-video-streamer[celery]"
```

```python
# settings.py
VIDEOSTREAMER_USE_CELERY = True
```

Nothing else changes — `BaseVideoUploadView` already calls `process_video_async()`, which now routes to `django_video_streamer.tasks.process_video_task` instead of running inline.

## Customization reference

| View | Hook | Purpose |
|---|---|---|
| `BaseVideoUploadView` | `model` | Which (subclass of) `AbstractVideo` to create |
| | `form_class` | Swap in your own upload validation |
| | `has_upload_permission(request)` | Gate who may upload (default: authenticated) |
| | `before_save(video)` | Mutate the unsaved instance — attach an owner/FK |
| | `on_upload_complete(video)` | Runs right after save(), before processing starts |
| `BaseVideoStreamView` | `model` / `queryset` | Which model/subset to look up |
| | `has_access(request, video)` | Permission check (default: authenticated) |
| `BaseVideoStatusView` | `model` / `queryset`, `has_access` | Same pattern, for the polling endpoint |
| `BaseVideoThumbnailView` | `model` / `queryset`, `has_access` | Same pattern (default: public) |

Model-level helpers available on any `AbstractVideo` (sub)class: `mark_processing()`, `mark_ready(...)`, `mark_failed(message)`, `is_ready`, `get_streaming_url(request=None, signed=False)`, `verify_stream_token(token)`.

## Roadmap

Deliberately out of scope for v0.1.0, to keep the initial API surface small — tracked here rather than half-built into this release:

- Adaptive multi-quality streaming (HLS/DASH transcoding). The `status` lifecycle and processing pipeline are already structured so a future `VideoRendition` model can hook in without breaking the v0.1 API.
- Chunked / resumable uploads for very large files or unreliable connections.
- Signed, time-limited *segment* URLs for CDN-fronted HLS delivery.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT — see [LICENSE](LICENSE).
