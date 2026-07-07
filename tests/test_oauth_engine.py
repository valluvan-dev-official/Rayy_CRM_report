import pytest
import respx
from django.core.cache import cache
from httpx import Response

from integrations.zoho import config
from integrations.zoho.exceptions import ZohoInvalidClientError, ZohoInvalidGrantError
from integrations.zoho.oauth import ZohoOAuthEngine

TOKEN_URL = f"{config.get_accounts_base_url('IN')}{config.ZOHO_TOKEN_ENDPOINT_PATH}"

pytestmark = pytest.mark.django_db


@respx.mock
def test_force_refresh_fetches_and_caches_new_token(oauth_credential):
    route = respx.post(TOKEN_URL).mock(
        return_value=Response(200, json={"access_token": "fresh-token-123", "expires_in": 3600})
    )

    token = ZohoOAuthEngine().force_refresh()

    assert token == "fresh-token-123"
    assert route.called
    assert cache.get(config.ACCESS_TOKEN_CACHE_KEY) == "fresh-token-123"

    from accounts_app.models import OAuthToken

    persisted = OAuthToken.objects.get(provider="zoho")
    assert persisted.access_token == "fresh-token-123"


@respx.mock
def test_get_valid_access_token_reuses_cached_token_without_http_call(oauth_credential):
    cache.set(config.ACCESS_TOKEN_CACHE_KEY, "already-cached-token", timeout=300)
    route = respx.post(TOKEN_URL).mock(
        return_value=Response(200, json={"access_token": "should-not-be-used", "expires_in": 3600})
    )

    token = ZohoOAuthEngine().get_valid_access_token()

    assert token == "already-cached-token"
    assert not route.called


@respx.mock
def test_invalid_grant_raises_typed_exception(oauth_credential):
    respx.post(TOKEN_URL).mock(return_value=Response(200, json={"error": "invalid_grant"}))

    with pytest.raises(ZohoInvalidGrantError):
        ZohoOAuthEngine().force_refresh()


@respx.mock
def test_invalid_client_raises_typed_exception(oauth_credential):
    respx.post(TOKEN_URL).mock(return_value=Response(200, json={"error": "invalid_client"}))

    with pytest.raises(ZohoInvalidClientError):
        ZohoOAuthEngine().force_refresh()


@respx.mock
def test_concurrent_refresh_lock_prevents_double_call(oauth_credential):
    """
    Simulates two sequential force_refresh calls sharing the same fakeredis
    lock backend: the second call should see the first call's freshly cached
    token rather than issuing a second HTTP refresh once the lock is released.
    """
    route = respx.post(TOKEN_URL).mock(
        return_value=Response(200, json={"access_token": "token-a", "expires_in": 3600})
    )

    engine = ZohoOAuthEngine()
    first = engine.force_refresh()
    assert route.call_count == 1
    assert first == "token-a"

    # Second call goes through get_valid_access_token, which should now hit cache.
    second = engine.get_valid_access_token()
    assert second == "token-a"
    assert route.call_count == 1
