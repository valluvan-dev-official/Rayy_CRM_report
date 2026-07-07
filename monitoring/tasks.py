import logging

from celery import shared_task
from django.core.cache import cache

logger = logging.getLogger("reporting_service")


@shared_task(name="monitoring.tasks.health_check_task")
def health_check_task():
    """
    Periodic self-check. Writes a heartbeat timestamp to Redis so external
    monitoring can alert if Celery beat itself stops firing (a silent-failure
    mode that a pure HTTP health check can't catch).
    """
    from django.utils import timezone

    cache.set("monitoring:last_heartbeat", timezone.now().isoformat(), timeout=None)
    logger.info("health_check_task_ran")
