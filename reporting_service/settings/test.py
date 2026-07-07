"""
Settings used only by the automated test suite (pytest.ini points here). Runs
against an in-memory SQLite database instead of PostgreSQL so `pytest` needs
no external database server — production and development still use Postgres
(see base.py / development.py).
"""
from .base import *  # noqa: F401,F403

DEBUG = False

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

# Admin sync-control endpoints enqueue Celery tasks (.delay()); running them
# eagerly (synchronously, in-process) means tests don't need a real broker.
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
