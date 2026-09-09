from django import template

register = template.Library()


@register.inclusion_tag("django_video_streamer/player.html", takes_context=True)
def video_player(context, video, signed=False, **attrs):
    """Render a minimal, overridable <video> player for the given instance.

    Usage in a template:

        {% load video_streamer_tags %}
        {% video_player my_video %}

    This is a thin convenience default — for anything beyond a plain
    HTML5 player (custom controls, adaptive playback, branding), override
    ``django_video_streamer/player.html`` in your own project's templates
    directory (standard Django template-override lookup, no extra code
    needed) or build your own markup around ``video.get_streaming_url()``.
    """
    request = context.get("request")
    return {
        "video": video,
        "stream_url": video.get_streaming_url(request=request, signed=signed) if video.is_ready else None,
        "attrs": attrs,
    }
