import json
import uuid
from pathlib import Path

import fakeredis
import pytest
from cryptography.fernet import Fernet
from rest_framework.test import APIClient

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _test_settings(settings):
    """
    Applies test-safe overrides to every test: an in-memory cache (no real
    Redis dependency), a valid Fernet key for encrypted model fields, and a
    known API key so DRF API tests can authenticate.

    LOCATION is randomized per test because Django's LocMemCache backend
    shares its underlying storage dict process-wide by LOCATION string —
    recreating the cache backend on setting_changed does NOT clear data on
    its own, so without a unique location, cache state leaks between tests.
    """
    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": f"test-cache-{uuid.uuid4()}",
        }
    }
    settings.FIELD_ENCRYPTION_KEY = Fernet.generate_key().decode()
    settings.REPORTING_API_KEYS = ["test-api-key"]
    settings.ZOHO_DC = "IN"
    yield


@pytest.fixture(autouse=True)
def _fake_redis_connection(monkeypatch):
    """
    ZohoOAuthEngine takes a distributed lock via django_redis.get_redis_connection
    directly (bypassing the cache abstraction, since Django's cache API has no
    locking primitive). Tests substitute a fakeredis instance so no real Redis
    server is required.
    """
    fake_conn = fakeredis.FakeStrictRedis()
    monkeypatch.setattr(
        "integrations.zoho.oauth.get_redis_connection", lambda alias: fake_conn
    )
    yield fake_conn


@pytest.fixture
def api_client():
    client = APIClient()
    client.credentials(HTTP_X_API_KEY="test-api-key")
    return client


@pytest.fixture
def unauthenticated_client():
    return APIClient()


def _load_fixture(name: str):
    with open(FIXTURES_DIR / name, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def zoho_leads_response():
    return _load_fixture("zoho_leads_response.json")


@pytest.fixture
def zoho_contacts_response():
    return _load_fixture("zoho_contacts_response.json")


@pytest.fixture
def zoho_deals_response():
    return _load_fixture("zoho_deals_response.json")


@pytest.fixture
def oauth_credential(db):
    from accounts_app.models import OAuthCredential

    return OAuthCredential.objects.create(
        provider="zoho",
        client_id="test-client-id",
        client_secret="test-client-secret",
        refresh_token="test-refresh-token",
        dc_region="IN",
        is_active=True,
    )
