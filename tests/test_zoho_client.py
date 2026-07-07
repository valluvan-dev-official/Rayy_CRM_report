import pytest
import respx
from httpx import Response

from integrations.base.oauth_engine import AbstractOAuthEngine
from integrations.zoho import config
from integrations.zoho.client import ZohoCRMClient
from integrations.zoho.exceptions import ZohoAPIError, ZohoInvalidGrantError
from warehouse.models import CrmModule

pytestmark = pytest.mark.django_db

API_BASE = config.get_api_base_url("IN")


class _FakeOAuthEngine(AbstractOAuthEngine):
    provider_name = "zoho"

    def get_valid_access_token(self) -> str:
        return "fake-access-token"

    def force_refresh(self) -> str:
        return "fake-access-token"


@pytest.fixture(autouse=True)
def _seed_module_metadata():
    """
    _resolve_field_names() (integrations/zoho/client.py) prefers CrmModule
    metadata over a live /settings/fields call — seed it here for every
    module these tests exercise so requests build a real `fields=` param
    without needing to also mock the metadata endpoint per test.
    """
    for module_name, field_names in [
        ("Leads", ["id", "First_Name", "Last_Name", "Email", "Company", "Owner", "Lead_Status", "Created_Time", "Modified_Time"]),
        ("Deals", ["id", "Deal_Name", "Amount", "Stage", "Owner", "Created_Time", "Modified_Time"]),
        ("Contacts", ["id", "First_Name", "Last_Name", "Email", "Owner", "Created_Time", "Modified_Time"]),
        ("Accounts", ["id", "Account_Name", "Owner", "Created_Time", "Modified_Time"]),
    ]:
        CrmModule.objects.create(
            module_name=module_name, api_name=module_name,
            fields=[{"api_name": name} for name in field_names],
        )


@pytest.fixture
def client():
    zoho_client = ZohoCRMClient(oauth_engine=_FakeOAuthEngine())
    yield zoho_client
    zoho_client.close()


@respx.mock
def test_get_leads_returns_all_records_across_pages(client, zoho_leads_response):
    page_two_response = {"data": [], "info": {"more_records": False}}
    route = respx.get(f"{API_BASE}/Leads").mock(
        side_effect=[
            Response(200, json={**zoho_leads_response, "info": {**zoho_leads_response["info"], "more_records": True}}),
            Response(200, json=page_two_response),
        ]
    )

    leads = client.get_leads()

    assert route.call_count == 2
    assert len(leads) == 2
    assert leads[0]["id"] == "3652397000000123001"


@respx.mock
def test_client_retries_on_transient_5xx_then_succeeds(client, zoho_deals_response):
    route = respx.get(f"{API_BASE}/Deals").mock(
        side_effect=[
            Response(503, json={"code": "INTERNAL_ERROR"}),
            Response(200, json=zoho_deals_response),
        ]
    )

    deals = client.get_deals()

    assert route.call_count == 2
    assert len(deals) == 2


@respx.mock
def test_client_maps_401_authentication_failure_to_invalid_grant(client):
    respx.get(f"{API_BASE}/Contacts").mock(
        return_value=Response(401, json={"code": "INVALID_TOKEN", "message": "invalid oauth token"})
    )

    with pytest.raises(ZohoInvalidGrantError):
        client.get_contacts()


@respx.mock
def test_client_maps_other_errors_to_generic_zoho_api_error(client):
    respx.get(f"{API_BASE}/Accounts").mock(
        return_value=Response(400, json={"code": "INVALID_QUERY", "message": "bad request"})
    )

    with pytest.raises(ZohoAPIError):
        client.get_accounts()
