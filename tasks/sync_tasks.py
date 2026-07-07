import logging

from celery import shared_task
from django.conf import settings

from integrations.zoho.client import ZohoCRMClient
from integrations.zoho.exceptions import ZohoAPIError
from reports.repositories.cache_repository import CacheRepository, build_key

logger = logging.getLogger("reporting_service")

_METADATA_MODULES = ["Leads", "Contacts", "Deals", "Accounts", "Products", "Tasks", "Invoices"]


@shared_task(name="tasks.sync_tasks.sync_metadata", bind=True, max_retries=3, default_retry_delay=120)
def sync_metadata(self):
    """Warms the cache for the Zoho module list, used by admin/debug tooling."""
    try:
        client = ZohoCRMClient()
        modules = client.get_modules()
        CacheRepository().set(build_key("metadata", "modules"), modules, settings.CACHE_TTL_METADATA)
        logger.info("sync_metadata_succeeded", extra={"module_count": len(modules)})
    except ZohoAPIError as exc:
        logger.error("sync_metadata_failed", extra={"detail": str(exc)})
        raise self.retry(exc=exc)


@shared_task(name="tasks.sync_tasks.sync_fields", bind=True, max_retries=3, default_retry_delay=120)
def sync_fields(self):
    """Warms the field-definition cache for every standard module."""
    try:
        client = ZohoCRMClient()
        cache_repo = CacheRepository()
        for module in _METADATA_MODULES:
            fields = client.get_fields(module)
            cache_repo.set(build_key("metadata", "fields", module), fields, settings.CACHE_TTL_METADATA)
        logger.info("sync_fields_succeeded", extra={"modules": _METADATA_MODULES})
    except ZohoAPIError as exc:
        logger.error("sync_fields_failed", extra={"detail": str(exc)})
        raise self.retry(exc=exc)


@shared_task(name="tasks.sync_tasks.sync_crm_statistics", bind=True, max_retries=3, default_retry_delay=120)
def sync_crm_statistics(self):
    """
    Proactively warms the Redis cache in front of the warehouse-backed
    report/dashboard queries, so the first Power BI refresh after a TTL
    expiry doesn't pay the (small, but nonzero) Postgres query cost. Since
    ReportService reads only from the local warehouse (see
    reports/services/report_service.py), this never touches Zoho.
    """
    from reports.services.dashboard_service import DashboardService
    from reports.services.report_service import ReportService

    try:
        report_service = ReportService()
        for module_key in ("leads", "contacts", "deals", "accounts", "users", "products", "tasks", "invoices"):
            report_service.get_module(module_key)

        dashboard_service = DashboardService(report_service)
        dashboard_service.get_sales_dashboard()
        dashboard_service.get_crm_dashboard()
        logger.info("sync_crm_statistics_succeeded")
    except ZohoAPIError as exc:
        logger.error("sync_crm_statistics_failed", extra={"detail": str(exc)})
        raise self.retry(exc=exc)
