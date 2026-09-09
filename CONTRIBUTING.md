# Contributing to django-video-streamer

## Development setup

```bash
git clone https://github.com/M-mehdiAhmadi/django-video-streamer.git
cd django-video-streamer
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,celery]"
sudo apt install ffmpeg   # or your OS equivalent — required for processing tests
```

## Running tests

```bash
python -m pytest
```

(or `django-admin test django_video_streamer` with `DJANGO_SETTINGS_MODULE` pointed at a minimal settings module — see `test.py` for what the suite expects: `django.contrib.auth`, `django.contrib.contenttypes`, `django.contrib.sessions` in `INSTALLED_APPS`, plus session/auth middleware.)

## Branching & commits

- Branch off `main`: `feat/<short-description>`, `fix/<short-description>`, `chore/…`, `docs/…`, `refactor/…`. Prefix with an issue number when one exists.
- [Conventional Commits](https://www.conventionalcommits.org/): `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, `revert`. Mark breaking changes with `!` after the scope or a `BREAKING CHANGE:` footer.
- Open a PR into `main` (draft is fine for visibility). CI must pass. Squash-merge.

## Pull requests

- Add a line under `[Unreleased]` in `CHANGELOG.md` for any behavior change.
- Add or update a test for the change.
- Update `README.md` if a setting, hook, or URL changed.

## Design rules (see the project's Django App Development & Release Standards for the full rationale)

- The core model stays abstract and subclassable — never add a field that can't be skipped by a consumer who doesn't need it.
- Customize via view hook methods, not signals or deep settings nesting.
- All configuration comes from `settings.py` via `get_setting()` — never hardcode a value that a consumer might reasonably want to change.
- No new hard dependency without a strong reason; heavy ones (Celery, etc.) go in `extras_require`.
- Keep the API surface small — if a feature doesn't fit "upload, process, stream, control access," it probably belongs in a separate package.
