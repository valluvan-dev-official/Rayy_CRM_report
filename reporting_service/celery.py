import os

from celery import Celery

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE", "reporting_service.settings.development"
)

app = Celery("reporting_service")
app.config_from_object("django.conf:settings", namespace="CELERY")

# `tasks/` is a plain package of task modules (not a Django app with a
# `tasks.py` submodule), so Celery's directory-convention autodiscovery
# won't find them — import explicitly instead.
app.conf.imports = (
    "tasks.token_tasks",
    "tasks.sync_tasks",
    "tasks.cache_tasks",
    "tasks.warehouse_sync_tasks",
    "tasks.data_quality_tasks",
    "monitoring.tasks",
)
