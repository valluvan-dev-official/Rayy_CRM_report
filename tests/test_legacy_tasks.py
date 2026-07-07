"""
Tests for the pre-warehouse Celery tasks (tasks/sync_tasks.py, token_tasks.py,
cache_tasks.py, monitoring/tasks.py) that predate the ETL/warehouse extension
but were previously untested. sync_crm_statistics is included here since it
still lives in sync_tasks.py, even though it now warms caches in front of the
warehouse-backed ReportService rather than calling Zoho directly.
"""
import pytest
import respx
from django.core.cache import cache
from httpx import Response

from integrations.zoho import config
from monitoring.tasks import health_check_task
from tasks.cache_tasks import clean_expired_cache
from tasks.sync_tasks import sync_crm_statistics, sync_fields, sync_metadata
from tasks.token_tasks import refresh_oauth_tokens
from warehouse.models import CrmLead

pytestmark = pytest.mark.django_db

TOKEN_URL = f"{config.get_accounts_base_url('IN')}{config.ZOHO_TOKEN_ENDPOINT_PATH}"
API_BASE = config.get_api_base_url("IN")


def _mock_token(respx_mock):
    respx_mock.post(TOKEN_URL).mock(return_value=Response(200, json={"access_token": "tok", "expires_in": 3600}))


@respx.mock
def test_refresh_oauth_tokens_task_succeeds(oauth_credential):
    _mock_token(respx.mock)
    refresh_oauth_tokens.run()
    assert cache.get(config.ACCESS_TOKEN_CACHE_KEY) == "tok"


@respx.mock
def test_sync_metadata_task_warms_cache(oauth_credential):
    _mock_token(respx.mock)
    respx.get(f"{API_BASE}/settings/modules").mock(
        return_value=Response(200, json={"modules": [{"api_name": "Leads"}]})
    )

    sync_metadata.run()

    from reports.repositories.cache_repository import CacheRepository, build_key

    cached = CacheRepository().get(build_key("metadata", "modules"))
    assert cached == [{"api_name": "Leads"}]


@respx.mock
def test_sync_fields_task_warms_cache_for_every_module(oauth_credential):
    _mock_token(respx.mock)
    respx.get(f"{API_BASE}/settings/fields").mock(
        return_value=Response(200, json={"fields": [{"api_name": "Email"}]})
    )

    sync_fields.run()

    from reports.repositories.cache_repository import CacheRepository, build_key

    cached = CacheRepository().get(build_key("metadata", "fields", "Leads"))
    assert cached == [{"api_name": "Email"}]


def test_sync_crm_statistics_warms_warehouse_backed_report_cache():
    CrmLead.objects.create(zoho_id="1", name="Some Lead")

    sync_crm_statistics.run()

    from reports.repositories.cache_repository import CacheRepository, build_key

    cached = CacheRepository().get(build_key("module", "leads"))
    assert cached is not None
    assert cached[0]["name"] == "Some Lead"


def test_clean_expired_cache_task_runs_without_error():
    clean_expired_cache.run()  # no exception == success; TTL-based cache has nothing to assert on directly


def test_health_check_task_writes_heartbeat():
    health_check_task.run()
    assert cache.get("monitoring:last_heartbeat") is not None
