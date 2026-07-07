import pytest

from warehouse.models import CrmDeal, CrmLead

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _seed_warehouse():
    """
    /api/reports/* now reads exclusively from the local Postgres warehouse
    (ReportService no longer touches Zoho at request time), so these tests
    seed warehouse rows directly instead of stubbing ZohoCRMClient.
    """
    CrmLead.objects.create(
        zoho_id="3652397000000123001", name="Asha Rao", email="asha.rao@example.com",
        phone="+91-9876543210", company="Acme Learning Pvt Ltd", owner_name="Priya Sharma",
        status="Contacted",
    )
    CrmLead.objects.create(
        zoho_id="3652397000000123002", name="Karthik Iyer", email="karthik.iyer@example.com",
        phone="+91-9123456780", company="BeLyv Technologies", owner_name="Rahul Nair",
        status="Qualified",
    )
    CrmDeal.objects.create(
        zoho_id="3652397000000423001", name="Rayy Edutech - Annual License", amount="450000.00",
        stage="Closed Won", account_name="Rayy Edutech", owner_name="Rahul Nair",
    )
    CrmDeal.objects.create(
        zoho_id="3652397000000423002", name="BeLyv Technologies - Pilot", amount="120000.00",
        stage="Negotiation", account_name="BeLyv Technologies", owner_name="Priya Sharma",
    )
    # A soft-deleted lead must never appear in /api/reports/leads output.
    CrmLead.objects.create(
        zoho_id="deleted-lead-1", name="Deleted Lead", email="gone@example.com",
        is_deleted=True,
    )


def test_leads_endpoint_requires_api_key(unauthenticated_client):
    response = unauthenticated_client.get("/api/reports/leads")
    assert response.status_code == 401


def test_leads_endpoint_returns_normalized_data(api_client):
    response = api_client.get("/api/reports/leads")

    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["cached"] is False
    assert body["meta"]["count"] == 2
    assert body["data"][0]["email"] == "asha.rao@example.com"
    assert body["data"][0]["name"] == "Asha Rao"


def test_leads_endpoint_excludes_soft_deleted_rows(api_client):
    response = api_client.get("/api/reports/leads")

    emails = {row["email"] for row in response.json()["data"]}
    assert "gone@example.com" not in emails


def test_leads_endpoint_serves_second_call_from_cache(api_client):
    first = api_client.get("/api/reports/leads")
    second = api_client.get("/api/reports/leads")

    assert first.json()["meta"]["cached"] is False
    assert second.json()["meta"]["cached"] is True
    assert second.json()["data"] == first.json()["data"]


def test_deals_endpoint_returns_normalized_data(api_client):
    response = api_client.get("/api/reports/deals")

    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["count"] == 2
    stages = {d["stage"] for d in body["data"]}
    assert stages == {"Closed Won", "Negotiation"}


def test_invalid_api_key_is_rejected(unauthenticated_client):
    unauthenticated_client.credentials(HTTP_X_API_KEY="not-a-real-key")
    response = unauthenticated_client.get("/api/reports/contacts")
    assert response.status_code == 401
