from django import forms
from django.utils.translation import gettext_lazy as _

from .settings import get_setting


class VideoUploadForm(forms.Form):
    """Validates an uploaded file against configured size/extension limits.

    Deliberately a plain Form, not a ModelForm: it has no dependency on
    which concrete model a consumer is using. ``BaseVideoUploadView``
    builds the model instance itself after validation, using whatever
    ``self.model`` it's configured with (see views.py).
    """

    file = forms.FileField(label=_("Video file"))
    title = forms.CharField(label=_("Title"), max_length=255, required=False)

    def clean_file(self):
        f = self.cleaned_data["file"]

        max_size = get_setting("MAX_UPLOAD_SIZE")
        if max_size and f.size > max_size:
            raise forms.ValidationError(
                _("File is too large (%(size)s MB). Maximum allowed size is %(max)s MB.")
                % {"size": f.size // (1024 * 1024), "max": max_size // (1024 * 1024)}
            )

        allowed = get_setting("ALLOWED_EXTENSIONS")
        ext = f.name.rsplit(".", 1)[-1].lower() if "." in f.name else ""
        if allowed and ext not in allowed:
            raise forms.ValidationError(
                _("Unsupported file type '.%(ext)s'. Allowed types: %(allowed)s.")
                % {"ext": ext, "allowed": ", ".join(allowed)}
            )

        return f
