from setuptools import find_packages, setup

with open("README.md", encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="django-video-streamer",
    version="0.1.0",
    description="Reusable Django app providing core infrastructure for video upload, processing, and access-controlled streaming.",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/M-mehdiAhmadi/django-video-streamer",
    author="Mehdi Ahmadi",
    author_email="ahmadi.mehd2@gmail.com",
    license="MIT",
    install_requires=[
        "Django>=5.2",
        "jdatetime>=5.0",
    ],
    extras_require={
        "celery": ["celery>=5.3"],
        "dev": ["pytest", "pytest-django", "ruff", "build", "twine"],
    },
    packages=find_packages(include=["django_video_streamer", "django_video_streamer.*"]),
    include_package_data=True,
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Framework :: Django",
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.11",
)
