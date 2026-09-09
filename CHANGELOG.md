# Changelog

All notable changes to this project are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); this project follows Semantic Versioning.

## [Unreleased]

### Added
- `AbstractVideo` core model (abstract, subclassable) and a ready-to-use concrete `Video` model.
- Upload validation (`VideoUploadForm`) for file size and extension.
- `BaseVideoUploadView`, `BaseVideoStreamView`, `BaseVideoStatusView`, `BaseVideoThumbnailView` — class-based views with override hooks, no signals or deep settings nesting.
- Synchronous metadata probing and thumbnail extraction via ffmpeg/ffprobe, with optional Celery routing (`VIDEOSTREAMER_USE_CELERY`, `celery` extra).
- HTTP Range (206 Partial Content) support for local streaming, plus optional `X-Accel-Redirect` support for Nginx-backed production streaming.
- Signed, time-limited streaming links (`Video.get_streaming_url(signed=True)`) via `django.core.signing` — no extra dependency.
- `{% video_player %}` template tag with a minimal, overridable player template.
- Jalali-date admin display, matching house convention.
- Full test suite (`test.py`), including real ffmpeg-backed processing tests.
- CI (Python/Django test matrix), PyPI publish-on-tag workflow, pre-commit config, PR/issue templates.
