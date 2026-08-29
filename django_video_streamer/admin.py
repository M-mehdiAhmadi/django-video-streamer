from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import Video


class VideoAdmin(admin.ModelAdmin):
    list_display = ["title_or_id", "status", "duration_display", "file_size_display", "created_at_jalali_display"]
    list_filter = ["status"]
    search_fields = ["id", "title"]
    list_per_page = 100
    readonly_fields = [
        "id", "status", "error_message", "duration_seconds", "width", "height",
        "file_size", "mime_type", "created_at", "updated_at", "created_at_jalali_display",
    ]
    fieldsets = (
        (None, {"fields": ("id", "title", "file", "thumbnail")}),
        (_("Processing"), {"fields": ("status", "error_message")}),
        (_("Probed metadata"), {"fields": ("duration_seconds", "width", "height", "file_size", "mime_type")}),
        (_("Extra"), {"fields": ("metadata",)}),
        (_("Timestamps"), {"fields": ("created_at", "updated_at", "created_at_jalali_display")}),
    )

    @admin.display(description=_("Title"))
    def title_or_id(self, obj):
        return obj.title or str(obj.id)

    @admin.display(description=_("Duration"))
    def duration_display(self, obj):
        if obj.duration_seconds is None:
            return "-"
        minutes, seconds = divmod(int(obj.duration_seconds), 60)
        return f"{minutes:d}:{seconds:02d}"

    @admin.display(description=_("File size"))
    def file_size_display(self, obj):
        if not obj.file_size:
            return "-"
        return f"{obj.file_size / (1024 * 1024):.1f} MB"

    @admin.display(description=_("Created at (Jalali)"))
    def created_at_jalali_display(self, obj):
        return obj.get_created_at_jalali_display()


# Only register the package's own concrete Video model. If you subclassed
# AbstractVideo into your own model instead, register that model with your
# own ModelAdmin (VideoAdmin above is a reasonable base to subclass).
admin.site.register(Video, VideoAdmin)
