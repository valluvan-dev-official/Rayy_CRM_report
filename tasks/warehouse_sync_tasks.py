import logging

from celery import shared_task

from integrations.zoho.exceptions import ZohoAPIError
from sync_engine.services.sync_service import SyncService

logger = logging.getLogger("reporting_service")


@shared_task(
    name="tasks.warehouse_sync_tasks.run_incremental_sync",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def run_incremental_sync(self, module_key: str):
    try:
        execution = SyncService().run_incremental_sync(module_key, triggered_by="scheduled")
        if execution:
            logger.info(
                "incremental_sync_task_completed",
                extra={"module_name": module_key, "status": execution.status},
            )
    except ZohoAPIError as exc:
        logger.error("incremental_sync_task_failed", extra={"module_name": module_key, "detail": str(exc)})
        raise self.retry(exc=exc)


@shared_task(
    name="tasks.warehouse_sync_tasks.run_full_sync",
    bind=True,
    max_retries=3,
    default_retry_delay=120,
)
def run_full_sync(self, module_key: str, triggered_by: str = "scheduled"):
    try:
        execution = SyncService().run_full_sync(module_key, triggered_by=triggered_by)
        if execution:
            logger.info("full_sync_task_completed", extra={"module_name": module_key, "status": execution.status})
    except ZohoAPIError as exc:
        logger.error("full_sync_task_failed", extra={"module_name": module_key, "detail": str(exc)})
        raise self.retry(exc=exc)


@shared_task(
    name="tasks.warehouse_sync_tasks.retry_failed_sync",
    bind=True,
    max_retries=1,
    default_retry_delay=60,
)
def retry_failed_sync(self, module_key: str):
    try:
        SyncService().retry_failed(module_key, triggered_by="retry")
    except ValueError:
        # No failed execution to retry, or the module is paused — a
        # permanent condition, not worth a Celery-level retry.
        logger.warning("retry_sync_task_skipped", extra={"module_name": module_key})
    except ZohoAPIError as exc:
        logger.error("retry_sync_task_failed", extra={"module_name": module_key, "detail": str(exc)})
        raise self.retry(exc=exc)


@shared_task(
    name="tasks.warehouse_sync_tasks.run_metadata_sync",
    bind=True,
    max_retries=3,
    default_retry_delay=120,
)
def run_metadata_sync(self):
    """
    Persists Zoho module + field metadata into the warehouse's `CrmModule`
    table (in addition to the existing Redis-only cache warmed by
    tasks/sync_tasks.py:sync_metadata/sync_fields) so data-quality schema-drift
    checks don't depend on cache freshness.
    """
    from integrations.zoho.client import ZohoCRMClient
    from warehouse.models import CrmModule

    client = ZohoCRMClient()
    try:
        modules = client.get_modules()
        for module in modules:
            api_name = module.get("api_name")
            if not api_name:
                continue
            fields = client.get_fields(api_name)
            CrmModule.objects.update_or_create(
                module_name=api_name,
                defaults={
                    "api_name": api_name,
                    "label": module.get("module_name", api_name),
                    "fields": fields,
                },
            )
    except ZohoAPIError as exc:
        logger.error("metadata_sync_task_failed", extra={"detail": str(exc)})
        raise self.retry(exc=exc)
    finally:
        client.close()
