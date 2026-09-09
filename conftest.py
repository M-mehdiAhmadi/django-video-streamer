"""
Lets `python -m pytest` run the suite with zero external settings file,
using pytest-django's programmatic-configuration hook (settings.configure()
inside pytest_configure — see pytest-django docs). Not shipped in the
built package (only django_video_streamer/* is — see pyproject.toml).
"""
import django
from django.conf import settings


def pytest_configure():
    settings.configure(
        SECRET_KEY="test-secret-key-not-for-production",
        DEBUG=True,
        USE_TZ=True,
        DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        INSTALLED_APPS=[
            "django.contrib.auth",
            "django.contrib.contenttypes",
            "django.contrib.sessions",
            "django_video_streamer",
        ],
        MIDDLEWARE=[
            "django.contrib.sessions.middleware.SessionMiddleware",
            "django.contrib.auth.middleware.AuthenticationMiddleware",
        ],
        ROOT_URLCONF="conftest_urls",
        MEDIA_ROOT="/tmp/django_video_streamer_test_media",
    )
    django.setup()
