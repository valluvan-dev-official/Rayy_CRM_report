import pytest
import respx
from httpx import Response

from integrations.zoho import config
from sync_engine.models import SyncCheckpoint, SyncExecution
from sync_engine.services.sync_service import SyncService
from warehouse.models import CrmDeal, CrmLead, CrmModule

pytestmark = pytest.mark.django_db

TOKEN_URL = f"{config.get_accounts_base_url('IN')}{config.ZOHO_TOKEN_ENDPOINT_PATH}"
API_BASE = config.get_api_base_url("IN")


@pytest.fixture(autouse=True)
def _seed_module_metadata():
    """
    ZohoCRMClient._resolve_field_names() requires field metadata for every
    module it fetches (Zoho's List/Search Records APIs mandate a `fields`
    param) — seeded here via CrmModule so the sync tests below don't also
    need to mock the /settings/fields endpoint.
    """
    for module_name, field_names in [
        ("Leads", ["id", "First_Name", "Last_Name", "Email", "Company", "Owner", "Lead_Status", "Created_Time", "Modified_Time"]),
        ("Deals", ["id", "Deal_Name", "Amount", "Stage", "Owner", "Created_Time", "Modified_Time"]),
    ]:
        CrmModule.objects.create(
            module_name=module_name, api_name=module_name,
            fields=[{"api_name": name} for name in field_names],
        )


def _mock_token(respx_mock):
    respx_mock.post(TOKEN_URL).mock(return_value=Response(200, json={"access_token": "tok", "expires_in": 3600}))


@respx.mock
def test_full_sync_inserts_records_and_updates_checkpoint(oauth_credential, zoho_leads_response):
    _mock_token(respx.mock)
    respx.get(f"{API_BASE}/Leads").mock(
        return_value=Response(200, json={**zoho_leads_response, "info": {"more_records": False}})
    )

    execution = SyncService().run_full_sync("leads", triggered_by="manual")

    assert execution.status == "success"
    assert execution.records_inserted == 2
    assert CrmLead.objects.count() == 2

    checkpoint = SyncCheckpoint.objects.get(module_name="leads")
    assert checkpoint.status == "completed"
    assert checkpoint.last_page_processed == 0
    assert checkpoint.last_record_timestamp is not None


@respx.mock
def test_full_sync_is_idempotent_on_replay(oauth_credential, zoho_leads_response):
    _mock_token(respx.mock)
    respx.get(f"{API_BASE}/Leads").mock(
        return_value=Response(200, json={**zoho_leads_response, "info": {"more_records": False}})
    )

    service = SyncService()
    service.run_full_sync("leads", triggered_by="manual")
    second_execution = service.run_full_sync("leads", triggered_by="manual")

    assert second_execution.records_inserted == 0
    assert second_execution.records_updated == 0
    assert second_execution.records_skipped == 2
    assert CrmLead.objects.count() == 2


@respx.mock
def test_incremental_sync_updates_existing_and_inserts_new(oauth_credential, zoho_leads_response):
    _mock_token(respx.mock)
    respx.get(f"{API_BASE}/Leads").mock(
        return_value=Response(200, json={**zoho_leads_response, "info": {"more_records": False}})
    )
    service = SyncService()
    service.run_full_sync("leads", triggered_by="manual")

    updated_lead = dict(zoho_leads_response["data"][0])
    updated_lead["Lead_Status"] = "Converted"
    updated_lead["Change_Log_Time__s"] = "2026-06-20T09:00:00+05:30"
    new_lead = {
        "id": "9999", "First_Name": "New", "Last_Name": "Person", "Email": "new@example.com",
        "Lead_Status": "New", "Time": "2026-06-19T09:00:00+05:30", "Change_Log_Time__s": "2026-06-19T09:00:00+05:30",
    }
    respx.get(f"{API_BASE}/Leads/search").mock(
        return_value=Response(200, json={"data": [updated_lead, new_lead], "info": {"more_records": False}})
    )

    execution = service.run_incremental_sync("leads", triggered_by="manual")

    assert execution.status == "success"
    assert execution.records_updated == 1
    assert execution.records_inserted == 1
    assert CrmLead.objects.count() == 3
    updated_row = CrmLead.objects.get(zoho_id=zoho_leads_response["data"][0]["id"])
    assert updated_row.status == "Converted"
    assert updated_row.version == 2


@respx.mock
def test_incremental_sync_skips_stale_out_of_order_update(oauth_credential, zoho_leads_response):
    _mock_token(respx.mock)
    respx.get(f"{API_BASE}/Leads").mock(
        return_value=Response(200, json={**zoho_leads_response, "info": {"more_records": False}})
    )
    service = SyncService()
    service.run_full_sync("leads", triggered_by="manual")

    stale_lead = dict(zoho_leads_response["data"][0])
    stale_lead["Lead_Status"] = "ShouldNotApply"
    # Change_Log_Time__s intentionally NOT advanced past what's already stored.
    respx.get(f"{API_BASE}/Leads/search").mock(
        return_value=Response(200, json={"data": [stale_lead], "info": {"more_records": False}})
    )

    execution = service.run_incremental_sync("leads", triggered_by="manual")

    assert execution.records_skipped == 1
    assert execution.records_updated == 0
    lead = CrmLead.objects.get(zoho_id=zoho_leads_response["data"][0]["id"])
    assert lead.status != "ShouldNotApply"


@respx.mock
def test_full_sync_failure_checkpoints_partial_progress_and_resumes(oauth_credential):
    _mock_token(respx.mock)
    respx.get(f"{API_BASE}/Deals").mock(
        side_effect=[
            Response(200, json={
                "data": [{"id": "d1", "Deal_Name": "Deal One", "Amount": 100, "Stage": "Open",
                          "Created_Time": "2026-06-01T00:00:00+05:30", "Modified_Time": "2026-06-01T00:00:00+05:30"}],
                "info": {"more_records": True},
            }),
        ] + [Response(500, json={"code": "INTERNAL_ERROR"})] * 6
    )

    service = SyncService()
    with pytest.raises(Exception):  # noqa: B017 - ZohoAPIError, re-raised after retries exhausted
        service.run_full_sync("deals", triggered_by="manual")

    checkpoint = SyncCheckpoint.objects.get(module_name="deals")
    assert checkpoint.status == "failed"
    assert checkpoint.last_page_processed == 1
    assert checkpoint.retry_count == 1
    assert CrmDeal.objects.count() == 1

    failed_execution = SyncExecution.objects.get(module_name="deals", status="failed")
    assert failed_execution.records_inserted == 1  # partial progress recorded, not lost

    # Resume: page 2 now succeeds, must NOT re-fetch/duplicate page 1's deal.
    respx.get(f"{API_BASE}/Deals").mock(
        return_value=Response(200, json={
            "data": [{"id": "d2", "Deal_Name": "Deal Two", "Amount": 200, "Stage": "Closed Won",
                      "Created_Time": "2026-06-02T00:00:00+05:30", "Modified_Time": "2026-06-02T00:00:00+05:30"}],
            "info": {"more_records": False},
        })
    )
    resumed = service.run_full_sync("deals", triggered_by="retry")

    assert resumed.status == "success"
    assert CrmDeal.objects.count() == 2
    checkpoint.refresh_from_db()
    assert checkpoint.status == "completed"
    assert checkpoint.last_page_processed == 0
    assert checkpoint.retry_count == 0


@respx.mock
def test_deletion_sync_soft_deletes_matching_rows(oauth_credential):
    _mock_token(respx.mock)
    CrmDeal.objects.create(zoho_id="d1", name="Deal One")
    respx.get(f"{API_BASE}/Deals/deleted").mock(
        return_value=Response(200, json={
            "data": [{"id": "d1", "display_name": "Deal One", "type": "deleted", "deleted_time": "2026-06-25T00:00:00+05:30"}],
            "info": {"more_records": False},
        })
    )

    execution = SyncService().run_deletion_sync("deals", triggered_by="manual")

    assert execution.status == "success"
    assert execution.records_deleted == 1
    deal = CrmDeal.objects.get(zoho_id="d1")
    assert deal.is_deleted is True
    assert deal.deleted_at is not None
    assert CrmDeal.objects.count() == 1  # soft delete: row retained


def test_retry_failed_raises_when_no_failed_execution_exists(db):
    with pytest.raises(ValueError, match="No failed sync execution"):
        SyncService().retry_failed("leads")


def test_pause_prevents_sync_from_running(oauth_credential):
    SyncService().pause("leads")
    result = SyncService().run_incremental_sync("leads", triggered_by="manual")
    assert result is None
    assert SyncExecution.objects.filter(module_name="leads").count() == 0


def test_incremental_sync_raises_for_unsupported_module(db):
    with pytest.raises(ValueError, match="does not support incremental sync"):
        SyncService().run_incremental_sync("users")
