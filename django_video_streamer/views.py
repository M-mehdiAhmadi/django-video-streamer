import re

from django.http import FileResponse, Http404, HttpResponse, HttpResponseForbidden, JsonResponse
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic.detail import SingleObjectMixin
from django.views.generic.edit import FormView

from .forms import VideoUploadForm
from .models import Video
from .processing import process_video_async
from .settings import get_setting

_RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")


class _LimitedStream:
    """Wraps a file-like object so at most ``remaining`` bytes are ever read.

    Used to serve HTTP Range requests (206 Partial Content) without loading
    the whole file into memory.
    """

    def __init__(self, file_obj, remaining):
        self._file = file_obj
        self._remaining = remaining

    def read(self, size=-1):
        if self._remaining <= 0:
            return b""
        if size is None or size < 0 or size > self._remaining:
            size = self._remaining
        data = self._file.read(size)
        self._remaining -= len(data)
        return data

    def close(self):
        self._file.close()


class BaseVideoUploadView(FormView):
    """
    Accepts a video upload and kicks off processing.

    This view handles:
    - Validating the uploaded file (size, extension) via ``form_class``.
    - Creating the video row with status=PENDING.
    - Triggering metadata/thumbnail processing (sync by default, or Celery
      if VIDEOSTREAMER_USE_CELERY is enabled).
    - Responding with JSON: {"id": ..., "status": ...}.

    Override hooks for customization:
    - model                      → point at your own AbstractVideo subclass.
    - form_class                 → swap in your own upload validation.
    - has_upload_permission(request)  → gate who may upload (default: must be authenticated).
    - before_save(video)         → mutate the unsaved instance — attach an
                                    owner or a FK to your own model here.
    - on_upload_complete(video)  → runs right after save(), before processing starts.

    Expected behavior:
    - POST only, multipart/form-data with a ``file`` field (and optional ``title``).
    - 403 if has_upload_permission() is False.
    - 400 with {"errors": {...}} on validation failure.
    - 201 with {"id": ..., "status": "pending"} on success.
    """

    model = Video
    form_class = VideoUploadForm
    http_method_names = ["post"]

    def has_upload_permission(self, request):
        return request.user.is_authenticated

    def post(self, request, *args, **kwargs):
        if not self.has_upload_permission(request):
            return HttpResponseForbidden(_("You do not have permission to upload videos."))
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        video = self.model(
            file=form.cleaned_data["file"],
            title=form.cleaned_data.get("title", ""),
        )
        self.before_save(video)
        video.save()
        self.on_upload_complete(video)
        process_video_async(video.pk, video._meta.label)
        return JsonResponse({"id": str(video.pk), "status": video.status}, status=201)

    def form_invalid(self, form):
        return JsonResponse({"errors": form.errors}, status=400)

    def before_save(self, video):
        """Hook: mutate the unsaved Video instance before the first save
        (e.g. ``video.owner = self.request.user``, or attach a FK to your
        own model if you subclassed AbstractVideo)."""

    def on_upload_complete(self, video):
        """Hook: runs right after save(), before processing is triggered."""


class BaseVideoStreamView(SingleObjectMixin, View):
    """
    Serves a ready video's file, with HTTP Range support for seeking, or
    delegates byte-serving to the reverse proxy via X-Accel-Redirect.

    This view handles:
    - Looking up the video by pk (SingleObjectMixin — override
      model/queryset to point at your own subclass).
    - Granting access via has_access() OR a valid signed token (see
      ``Video.get_streaming_url(signed=True)``).
    - 404 while the video isn't READY yet; 403 if access is denied.
    - 206 Partial Content for Range requests (so browser seeking works) or
      an X-Accel-Redirect header when VIDEOSTREAMER_USE_X_ACCEL_REDIRECT is
      set (recommended for real production traffic — see README
      "Production streaming").

    Override hooks for customization:
    - model / queryset            → point at your own AbstractVideo subclass.
    - has_access(request, video)  → your own permission check (default:
                                     must be authenticated).

    Expected behavior:
    - GET only.
    - 403 if neither has_access() nor a valid ?token= grants access.
    - 404 if the video doesn't exist or isn't READY.
    - 200 (or 206 for a Range request) streaming the video bytes.
    """

    model = Video
    http_method_names = ["get"]

    def has_access(self, request, video):
        return request.user.is_authenticated

    def get(self, request, *args, **kwargs):
        video = self.get_object()

        token = request.GET.get("token", "")
        token_valid = bool(token) and video.verify_stream_token(token)
        if not token_valid and not self.has_access(request, video):
            return HttpResponseForbidden(_("You do not have permission to view this video."))

        if video.status != video.Status.READY:
            raise Http404("Video is not ready for streaming.")

        return self._serve(request, video)

    def _serve(self, request, video):
        if get_setting("USE_X_ACCEL_REDIRECT"):
            response = HttpResponse(content_type=video.mime_type or "video/mp4")
            location = get_setting("X_ACCEL_LOCATION").rstrip("/")
            response["X-Accel-Redirect"] = f"{location}/{video.file.name}"
            response["Content-Disposition"] = "inline"
            return response

        file_size = video.file_size or video.file.size
        match = _RANGE_RE.match(request.headers.get("Range", ""))

        if match:
            start = int(match.group(1)) if match.group(1) else 0
            end = int(match.group(2)) if match.group(2) else file_size - 1
            end = min(end, file_size - 1)
            start = min(start, end)
            length = end - start + 1

            handle = video.file.open("rb")
            handle.seek(start)
            response = FileResponse(
                _LimitedStream(handle, length),
                status=206,
                content_type=video.mime_type or "video/mp4",
            )
            response["Content-Range"] = f"bytes {start}-{end}/{file_size}"
            response["Content-Length"] = str(length)
        else:
            response = FileResponse(video.file.open("rb"), content_type=video.mime_type or "video/mp4")
            response["Content-Length"] = str(file_size)

        response["Accept-Ranges"] = "bytes"
        return response


class BaseVideoStatusView(SingleObjectMixin, View):
    """
    Small JSON polling endpoint for upload/processing progress.

    Override hooks: model / queryset, has_access(request, video).
    GET only. 403 if has_access() is False, otherwise 200 with a status payload.
    """

    model = Video
    http_method_names = ["get"]

    def has_access(self, request, video):
        return request.user.is_authenticated

    def get(self, request, *args, **kwargs):
        video = self.get_object()
        if not self.has_access(request, video):
            return HttpResponseForbidden(_("You do not have permission to view this video."))
        return JsonResponse(
            {
                "id": str(video.pk),
                "status": video.status,
                "duration_seconds": video.duration_seconds,
                "width": video.width,
                "height": video.height,
                "error_message": video.error_message if video.status == video.Status.FAILED else "",
            }
        )


class BaseVideoThumbnailView(SingleObjectMixin, View):
    """
    Serves the generated poster/thumbnail image.

    Thumbnails default to low-sensitivity (has_access() returns True) since
    it's usually fine to show a preview image even to users who can't yet
    watch the full video — override has_access() to restrict this.
    """

    model = Video
    http_method_names = ["get"]

    def has_access(self, request, video):
        return True

    def get(self, request, *args, **kwargs):
        video = self.get_object()
        if not video.thumbnail:
            raise Http404("This video has no thumbnail.")
        if not self.has_access(request, video):
            return HttpResponseForbidden(_("You do not have permission to view this thumbnail."))
        return FileResponse(video.thumbnail.open("rb"), content_type="image/jpeg")
