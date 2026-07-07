import pytest
import respx
from httpx import Response
from rest_framework.test import APIClient

from integrations.zoho import config
from sync_engine.models import SyncCheckpoint, SyncExecution
from warehouse.models import CrmModule

pytestmark = pytest.mark.django_db

TOKEN_URL = f"{config.get_accounts_base_url('IN')}{config.ZOHO_TOKEN_ENDPOINT_PATH}"
API_BASE = config.get_api_base_url("IN")


@pytest.fixture(autouse=True)
def _seed_module_metadata():
    """ZohoCRMClient._resolve_field_names() needs field metadata to build the `fields=` param Zoho requires."""
    CrmModule.objects.create(module_name="Leads", api_name="Leads", fields=[{"api_name": "Email"}])


@pytest.fixture
def admin_client(settings):
    settings.ADMIN_API_KEYS = ["test-admin-key"]
    client = APIClient()
    client.credentials(HTTP_X_ADMIN_API_KEY="test-admin-key")
    return client


def test_admin_endpoints_reject_missing_auth(unauthenticated_client):
    assert unauthenticated_client.get("/api/admin/sync/status").status_code == 401


def test_reporting_key_is_rejected_on_admin_endpoints(api_client, settings):
    settings.ADMIN_API_KEYS = ["test-admin-key"]
    # api_client fixture sends X-API-Key (reporting), not X-Admin-API-Key.
    response = api_client.get("/api/admin/sync/status")
    assert response.status_code == 401


def test_admin_key_is_rejected_on_reports_endpoints(admin_client):
    response = admin_client.get("/api/reports/leads")
    assert response.status_code == 401


def test_sync_status_returns_all_checkpoints(admin_client):
    SyncCheckpoint.objects.create(module_name="leads", status="idle")
    response = admin_client.get("/api/admin/sync/status")
    assert response.status_code == 200
    assert response.json()["data"][0]["module_name"] == "leads"


def test_trigger_incremental_sync_rejects_unknown_module(admin_client):
    response = admin_client.post("/api/admin/sync/incremental/not-a-module", format="json")
    assert response.status_code == 400


def test_trigger_incremental_sync_rejects_unsupported_module(admin_client):
    response = admin_client.post("/api/admin/sync/incremental/users", format="json")
    assert response.status_code == 400


@respx.mock
def test_trigger_incremental_sync_queues_and_executes(admin_client, oauth_credential):
    respx.post(TOKEN_URL).mock(return_value=Response(200, json={"access_token": "tok", "expires_in": 3600}))
    respx.get(f"{API_BASE}/Leads/search").mock(return_value=Response(204))

    response = admin_client.post("/api/admin/sync/incremental/leads", format="json")

    assert response.status_code == 202
    assert SyncExecution.objects.filter(module_name="leads", status="success").exists()


def test_pause_and_resume_sync(admin_client):
    response = admin_client.post("/api/admin/sync/pause", {"module": "leads"}, format="json")
    assert response.status_code == 200
    assert SyncCheckpoint.objects.get(module_name="leads").status == "paused"

    response = admin_client.post("/api/admin/sync/resume", {"module": "leads"}, format="json")
    assert response.status_code == 200
    assert SyncCheckpoint.objects.get(module_name="leads").status == "idle"


def test_retry_rejects_when_no_failed_execution(admin_client):
    response = admin_client.post("/api/admin/sync/retry/leads", format="json")
    assert response.status_code == 400


@respx.mock
def test_retry_queues_when_failed_execution_exists(admin_client, oauth_credential):
    respx.post(TOKEN_URL).mock(return_value=Response(200, json={"access_token": "tok", "expires_in": 3600}))
    respx.get(f"{API_BASE}/Leads/search").mock(return_value=Response(204))
    SyncExecution.objects.create(module_name="leads", sync_type="incremental", started_at="2026-01-01T00:00:00Z", status="failed")

    response = admin_client.post("/api/admin/sync/retry/leads", format="json")

    assert response.status_code == 202


def test_sync_history_is_paginated(admin_client):
    for i in range(3):
        SyncExecution.objects.create(module_name="leads", sync_type="incremental", started_at="2026-01-01T00:00:00Z", status="success")

    response = admin_client.get("/api/admin/sync/history")

    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["count"] == 3
    assert len(body["data"]) == 3


def test_sync_dashboard_requires_admin_auth(unauthenticated_client):
    assert unauthenticated_client.get("/api/sync-dashboard").status_code == 401


def test_sync_dashboard_returns_expected_shape(admin_client):
    SyncCheckpoint.objects.create(module_name="leads", status="idle")
    response = admin_client.get("/api/sync-dashboard")
    assert response.status_code == 200
    body = response.json()
    assert "modules" in body
    assert "queue" in body
    assert "avg_processing_seconds" in body
    assert "failed_sync_count_24h" in body
