import logging
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from sync_engine.services.data_quality import run_data_quality_checks
from sync_engine.services.module_registry import MODULE_REGISTRY
from sync_engine.services.sync_service import SyncService

logger = logging.getLogger("reporting_service")


@shared_task(name="tasks.data_quality_tasks.run_daily_validation")
def run_daily_validation():
    report = run_data_quality_checks()
    logger.info("daily_validation_completed", extra={"modules_checked": list(report.keys())})
    return report


@shared_task(name="tasks.data_quality_tasks.run_weekly_integrity_check")
def run_weekly_integrity_check():
    """
    Reconciles soft-deletes across every module that supports Zoho's Deleted
    Records API (all except "users"), then runs the full data-quality suite
    to catch broken relationships/schema drift that accumulated over the week.
    """
    service = SyncService()
    for module_key, spec in MODULE_REGISTRY.items():
        if not spec.supports_incremental:
            continue
        try:
            service.run_deletion_sync(module_key, triggered_by="scheduled")
        except Exception:  # noqa: BLE001 - one module's failure shouldn't block the rest
            logger.exception("weekly_integrity_deletion_sync_failed", extra={"module_name": module_key})

    report = run_data_quality_checks()
    logger.info("weekly_integrity_check_completed", extra={"modules_checked": list(report.keys())})
    return report


@shared_task(name="tasks.data_quality_tasks.run_monthly_cleanup")
def run_monthly_cleanup():
    """Purges SyncExecution history older than the retention window (90 days)."""
    from sync_engine.models import SyncExecution

    cutoff = timezone.now() - timedelta(days=90)
    deleted_count, _ = SyncExecution.objects.filter(started_at__lt=cutoff).delete()
    logger.info("monthly_cleanup_completed", extra={"deleted_execution_rows": deleted_count})
    return deleted_count
