import logging

from celery import shared_task

from reports.repositories.cache_repository import CacheRepository

logger = logging.getLogger("reporting_service")


@shared_task(name="tasks.cache_tasks.clean_expired_cache")
def clean_expired_cache():
    """
    Redis TTLs already expire keys automatically; this task exists as a
    periodic sweep for cache entries that should be proactively invalidated
    (e.g. stale metadata) rather than left to expire naturally.
    """
    CacheRepository().clear_prefix("metadata")
    logger.info("clean_expired_cache_ran")
