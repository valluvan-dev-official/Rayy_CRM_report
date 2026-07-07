import pytest

from warehouse.models import CrmAccount, CrmContact, CrmDeal, CrmLead

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _seed_warehouse():
    CrmLead.objects.create(zoho_id="lead-1", name="Asha Rao", status="Contacted")
    CrmLead.objects.create(zoho_id="lead-2", name="Karthik Iyer", status="Qualified")
    CrmContact.objects.create(zoho_id="contact-1", name="Meera Pillai", account_name="Rayy Edutech")
    CrmDeal.objects.create(zoho_id="deal-1", name="Rayy Edutech - Annual License", amount="450000.00", stage="Closed Won")
    CrmDeal.objects.create(zoho_id="deal-2", name="BeLyv Technologies - Pilot", amount="120000.00", stage="Negotiation")
    CrmAccount.objects.create(zoho_id="account-1", name="Rayy Edutech")


def test_sales_dashboard_aggregates_deal_amounts(api_client):
    response = api_client.get("/api/reports/dashboard/sales")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total_deals"] == 2
    assert data["total_amount"] == 570000.0
    assert data["won_deals"] == 1
    assert data["open_deals"] == 1
    assert data["amount_by_stage"]["Closed Won"] == 450000


def test_crm_dashboard_aggregates_lead_status_counts(api_client):
    response = api_client.get("/api/reports/dashboard/crm")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total_leads"] == 2
    assert data["total_contacts"] == 1
    assert data["total_accounts"] == 1
    assert data["leads_by_status"] == {"Contacted": 1, "Qualified": 1}
