class VideoStreamerError(Exception):
    """Base class for all django_video_streamer errors."""


class VideoProcessingError(VideoStreamerError):
    """Raised when ffmpeg/ffprobe fails to probe or process a video file."""
