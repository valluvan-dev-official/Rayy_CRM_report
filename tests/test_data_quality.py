import pytest

from sync_engine.services.data_quality import run_data_quality_checks
from warehouse.models import CrmAccount, CrmContact, CrmDeal, CrmLead, CrmModule

pytestmark = pytest.mark.django_db


def test_detects_duplicate_emails():
    CrmLead.objects.create(zoho_id="L1", name="Person One", email="dup@example.com")
    CrmLead.objects.create(zoho_id="L2", name="Person Two", email="dup@example.com")
    CrmLead.objects.create(zoho_id="L3", name="Person Three", email="unique@example.com")

    report = run_data_quality_checks("leads")

    assert report["leads"]["duplicates"] == [{"email": "dup@example.com", "count": 2}]
    assert report["leads"]["has_issues"] is True


def test_detects_missing_required_field():
    CrmLead.objects.create(zoho_id="L1", name="", email="blank-name@example.com")

    report = run_data_quality_checks("leads")

    assert report["leads"]["null_violations"] == [{"field": "name", "missing_count": 1}]


def test_detects_broken_account_relationship():
    CrmContact.objects.create(zoho_id="C1", name="Ghost Account Contact", account_id="ghost-account")
    CrmAccount.objects.create(zoho_id="real-account", name="Real Account")
    CrmContact.objects.create(zoho_id="C2", name="Real Account Contact", account_id="real-account")

    report = run_data_quality_checks("contacts")

    assert report["contacts"]["broken_relationships"] == [
        {"relation": "account_id", "broken_count": 1, "sample": ["ghost-account"]}
    ]


def test_detects_schema_drift_against_cached_module_fields():
    CrmModule.objects.create(
        module_name="deals", api_name="Deals",
        fields=[{"api_name": "Deal_Name"}, {"api_name": "Amount"}],
    )
    CrmDeal.objects.create(
        zoho_id="D1", name="Some Deal",
        raw_payload={"id": "D1", "Deal_Name": "Some Deal", "Amount": 1000, "Mystery_New_Field": "surprise"},
    )

    report = run_data_quality_checks("deals")

    assert report["deals"]["schema_drift"] == [{"unknown_fields": ["Mystery_New_Field"]}]


def test_clean_data_reports_no_issues():
    CrmLead.objects.create(zoho_id="L1", name="Clean Lead", email="clean@example.com")

    report = run_data_quality_checks("leads")

    assert report["leads"]["has_issues"] is False


def test_soft_deleted_rows_are_excluded_from_checks():
    CrmLead.objects.create(zoho_id="L1", name="Person One", email="dup@example.com")
    CrmLead.objects.create(zoho_id="L2", name="Person Two", email="dup@example.com", is_deleted=True)

    report = run_data_quality_checks("leads")

    assert report["leads"]["duplicates"] == []
