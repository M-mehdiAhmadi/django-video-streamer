"""
Tests for django_video_streamer.

Run with: python -m pytest  (see pyproject.toml / conftest.py for settings)

Note on ffmpeg: ProcessingTests generates a tiny real video with ffmpeg and
runs the actual probe/thumbnail pipeline against it (no mocking) — CI
installs ffmpeg explicitly for this reason (see .github/workflows/ci.yml).
"""
import shutil
import subprocess
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .forms import VideoUploadForm
from .models import Video
from .processing import process_video

User = get_user_model()


def _make_test_video_bytes(seconds=1):
    """Generate a tiny real MP4 with ffmpeg so processing tests exercise
    the actual binary rather than a mocked one."""
    with tempfile.TemporaryDirectory() as tmp:
        path = f"{tmp}/sample.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", f"testsrc=duration={seconds}:size=64x48:rate=10",
                "-pix_fmt", "yuv420p", path,
            ],
            capture_output=True, check=True,
        )
        with open(path, "rb") as f:
            return f.read()


class VideoModelTests(TestCase):
    def test_default_status_is_pending(self):
        video = Video.objects.create(file=SimpleUploadedFile("a.mp4", b"x"))
        self.assertEqual(video.status, Video.Status.PENDING)
        self.assertFalse(video.is_ready)

    def test_mark_ready_updates_only_given_fields(self):
        video = Video.objects.create(file=SimpleUploadedFile("a.mp4", b"x"))
        video.mark_ready(duration_seconds=12.5, width=640, height=480)
        video.refresh_from_db()
        self.assertEqual(video.status, Video.Status.READY)
        self.assertEqual(video.duration_seconds, 12.5)
        self.assertEqual(video.width, 640)
        self.assertIsNone(video.file_size)  # not passed, so untouched
        self.assertTrue(video.is_ready)

    def test_mark_failed(self):
        video = Video.objects.create(file=SimpleUploadedFile("a.mp4", b"x"))
        video.mark_failed("ffprobe exploded")
        video.refresh_from_db()
        self.assertEqual(video.status, Video.Status.FAILED)
        self.assertEqual(video.error_message, "ffprobe exploded")

    def test_str_falls_back_to_id(self):
        video = Video.objects.create(file=SimpleUploadedFile("a.mp4", b"x"))
        self.assertEqual(str(video), str(video.id))
        video.title = "My clip"
        self.assertEqual(str(video), "My clip")

    def test_signed_url_round_trip(self):
        video = Video.objects.create(file=SimpleUploadedFile("a.mp4", b"x"))
        url = video.get_streaming_url(signed=True)
        token = url.split("token=")[1]
        self.assertTrue(video.verify_stream_token(token))

    def test_signed_url_rejects_tampered_token(self):
        video = Video.objects.create(file=SimpleUploadedFile("a.mp4", b"x"))
        self.assertFalse(video.verify_stream_token("not-a-real-token"))

    def test_signed_url_rejects_token_for_another_video(self):
        video_a = Video.objects.create(file=SimpleUploadedFile("a.mp4", b"x"))
        video_b = Video.objects.create(file=SimpleUploadedFile("b.mp4", b"y"))
        url = video_a.get_streaming_url(signed=True)
        token = url.split("token=")[1]
        self.assertFalse(video_b.verify_stream_token(token))

    def test_expired_token_rejected(self):
        video = Video.objects.create(file=SimpleUploadedFile("a.mp4", b"x"))
        url = video.get_streaming_url(signed=True)
        token = url.split("token=")[1]
        self.assertFalse(video.verify_stream_token(token, max_age=-1))

    def test_jalali_display_handles_missing_datetime(self):
        self.assertIsNone(Video.to_jalali(None))


class VideoUploadFormTests(TestCase):
    def test_rejects_oversized_file(self):
        with override_settings(VIDEOSTREAMER_MAX_UPLOAD_SIZE=10):
            form = VideoUploadForm(
                data={}, files={"file": SimpleUploadedFile("a.mp4", b"x" * 100)}
            )
            self.assertFalse(form.is_valid())
            self.assertIn("file", form.errors)

    def test_rejects_disallowed_extension(self):
        form = VideoUploadForm(data={}, files={"file": SimpleUploadedFile("a.exe", b"x")})
        self.assertFalse(form.is_valid())
        self.assertIn("file", form.errors)

    def test_accepts_valid_file(self):
        form = VideoUploadForm(data={"title": "Hi"}, files={"file": SimpleUploadedFile("a.mp4", b"x")})
        self.assertTrue(form.is_valid())


class VideoUploadViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username="alice", password="pw")

    def test_requires_authentication_by_default(self):
        resp = self.client.post(
            reverse("video_streamer:upload"),
            {"file": SimpleUploadedFile("a.mp4", b"x")},
        )
        self.assertEqual(resp.status_code, 403)

    def test_authenticated_upload_creates_pending_video(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse("video_streamer:upload"),
            {"file": SimpleUploadedFile("a.mp4", b"x"), "title": "Demo"},
        )
        self.assertEqual(resp.status_code, 201)
        video = Video.objects.get(pk=resp.json()["id"])
        self.assertEqual(video.title, "Demo")
        # Synchronous processing (no Celery in tests) has already run by the
        # time the response is returned — ffprobe fails fast on this 1-byte
        # fake file, so the outcome is "failed", not "pending".
        self.assertEqual(video.status, Video.Status.FAILED)

    def test_invalid_upload_returns_400(self):
        self.client.force_login(self.user)
        resp = self.client.post(reverse("video_streamer:upload"), {"file": SimpleUploadedFile("a.exe", b"x")})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("errors", resp.json())


class VideoStreamViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username="bob", password="pw")
        self.video = Video.objects.create(
            file=SimpleUploadedFile("a.mp4", _make_test_video_bytes()),
            status=Video.Status.READY,
            mime_type="video/mp4",
        )

    def test_denies_anonymous_without_token(self):
        resp = self.client.get(reverse("video_streamer:stream", args=[self.video.pk]))
        self.assertEqual(resp.status_code, 403)

    def test_allows_authenticated_user(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse("video_streamer:stream", args=[self.video.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Accept-Ranges"], "bytes")

    def test_signed_link_bypasses_login(self):
        url = self.video.get_streaming_url(signed=True)
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)

    def test_range_request_returns_206(self):
        self.client.force_login(self.user)
        resp = self.client.get(
            reverse("video_streamer:stream", args=[self.video.pk]), HTTP_RANGE="bytes=0-99"
        )
        self.assertEqual(resp.status_code, 206)
        self.assertTrue(resp["Content-Range"].startswith("bytes 0-99/"))
        self.assertEqual(int(resp["Content-Length"]), 100)

    def test_not_ready_video_is_404(self):
        self.client.force_login(self.user)
        pending = Video.objects.create(file=SimpleUploadedFile("b.mp4", b"x"))
        resp = self.client.get(reverse("video_streamer:stream", args=[pending.pk]))
        self.assertEqual(resp.status_code, 404)

    def test_x_accel_redirect_mode(self):
        self.client.force_login(self.user)
        with override_settings(VIDEOSTREAMER_USE_X_ACCEL_REDIRECT=True, VIDEOSTREAMER_X_ACCEL_LOCATION="/protected"):
            resp = self.client.get(reverse("video_streamer:stream", args=[self.video.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp["X-Accel-Redirect"].startswith("/protected/"))


class VideoStatusAndThumbnailViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username="carol", password="pw")
        self.video = Video.objects.create(file=SimpleUploadedFile("a.mp4", b"x"), status=Video.Status.PROCESSING)

    def test_status_endpoint_requires_auth(self):
        resp = self.client.get(reverse("video_streamer:status", args=[self.video.pk]))
        self.assertEqual(resp.status_code, 403)

    def test_status_endpoint_returns_payload(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse("video_streamer:status", args=[self.video.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "processing")

    def test_thumbnail_404_when_absent(self):
        resp = self.client.get(reverse("video_streamer:thumbnail", args=[self.video.pk]))
        self.assertEqual(resp.status_code, 404)


class ProcessingTests(TestCase):
    """Exercises the real ffmpeg/ffprobe pipeline against a tiny generated clip."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.has_ffmpeg = shutil.which("ffmpeg") is not None

    def setUp(self):
        if not self.has_ffmpeg:
            self.skipTest("ffmpeg is not installed in this environment")

    def test_process_video_extracts_metadata_and_thumbnail(self):
        video = Video.objects.create(file=SimpleUploadedFile("clip.mp4", _make_test_video_bytes(seconds=2)))
        process_video(video.pk, "django_video_streamer.Video")
        video.refresh_from_db()

        self.assertEqual(video.status, Video.Status.READY)
        self.assertAlmostEqual(video.duration_seconds, 2.0, delta=0.5)
        self.assertEqual(video.width, 64)
        self.assertEqual(video.height, 48)
        self.assertTrue(video.thumbnail)
        self.assertEqual(video.mime_type, "video/mp4")

    def test_process_video_marks_failed_for_corrupt_file(self):
        video = Video.objects.create(file=SimpleUploadedFile("bad.mp4", b"not a real video"))
        process_video(video.pk, "django_video_streamer.Video")
        video.refresh_from_db()
        self.assertEqual(video.status, Video.Status.FAILED)
        self.assertTrue(video.error_message)
