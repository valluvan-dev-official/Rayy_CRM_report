from datetime import timedelta

import pytest
import respx
from django.utils import timezone
from httpx import Response

from integrations.zoho import config
from sync_engine.models import SyncCheckpoint, SyncExecution
from tasks.data_quality_tasks import run_daily_validation, run_monthly_cleanup, run_weekly_integrity_check
from tasks.warehouse_sync_tasks import run_incremental_sync, run_metadata_sync
from warehouse.models import CrmLead, CrmModule

pytestmark = pytest.mark.django_db

TOKEN_URL = f"{config.get_accounts_base_url('IN')}{config.ZOHO_TOKEN_ENDPOINT_PATH}"
API_BASE = config.get_api_base_url("IN")


def _mock_token(respx_mock):
    respx_mock.post(TOKEN_URL).mock(return_value=Response(200, json={"access_token": "tok", "expires_in": 3600}))


@respx.mock
def test_run_incremental_sync_task_creates_execution(oauth_credential):
    CrmModule.objects.create(module_name="Leads", api_name="Leads", fields=[{"api_name": "Email"}])
    _mock_token(respx.mock)
    respx.get(f"{API_BASE}/Leads/search").mock(return_value=Response(204))

    run_incremental_sync.run("leads")

    assert SyncExecution.objects.filter(module_name="leads", status="success").exists()


@respx.mock
def test_run_metadata_sync_persists_crm_module(oauth_credential):
    _mock_token(respx.mock)
    respx.get(f"{API_BASE}/settings/modules").mock(
        return_value=Response(200, json={"modules": [{"api_name": "Leads", "module_name": "Leads"}]})
    )
    respx.get(f"{API_BASE}/settings/fields").mock(
        return_value=Response(200, json={"fields": [{"api_name": "Email"}]})
    )

    run_metadata_sync.run()

    module = CrmModule.objects.get(module_name="Leads")
    assert module.fields == [{"api_name": "Email"}]


def test_run_daily_validation_returns_report_for_every_module():
    CrmLead.objects.create(zoho_id="L1", name="", email=None)

    report = run_daily_validation.run()

    assert "leads" in report
    assert report["leads"]["has_issues"] is True


@respx.mock
def test_run_weekly_integrity_check_runs_deletion_sync_for_all_applicable_modules(oauth_credential):
    _mock_token(respx.mock)
    for module_path in ["Leads", "Contacts", "Deals", "Accounts", "Products", "Tasks", "Invoices", "Activities"]:
        respx.get(f"{API_BASE}/{module_path}/deleted").mock(return_value=Response(204))

    run_weekly_integrity_check.run()

    # "users" doesn't support deletion sync, so exactly 8 deletion executions.
    assert SyncExecution.objects.filter(sync_type="deletion").count() == 8


def test_run_monthly_cleanup_purges_old_executions_only():
    old_execution = SyncExecution.objects.create(
        module_name="leads", sync_type="incremental",
        started_at=timezone.now() - timedelta(days=120), status="success",
    )
    recent_execution = SyncExecution.objects.create(
        module_name="leads", sync_type="incremental",
        started_at=timezone.now(), status="success",
    )

    deleted_count = run_monthly_cleanup.run()

    assert deleted_count == 1
    assert not SyncExecution.objects.filter(pk=old_execution.pk).exists()
    assert SyncExecution.objects.filter(pk=recent_execution.pk).exists()


def test_checkpoint_paused_status_persists_across_get_or_create(db):
    SyncCheckpoint.objects.create(module_name="leads", status="paused")
    checkpoint, created = SyncCheckpoint.objects.get_or_create(module_name="leads")
    assert created is False
    assert checkpoint.status == "paused"
