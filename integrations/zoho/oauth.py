import logging
from datetime import timedelta

import httpx
from django.core.cache import cache
from django.utils import timezone
from django_redis import get_redis_connection
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from integrations.base.oauth_engine import AbstractOAuthEngine
from integrations.zoho import config
from monitoring.metrics import record_token_refresh_latency
from integrations.zoho.exceptions import (
    ZohoAPIError,
    ZohoInvalidClientError,
    ZohoInvalidGrantError,
    ZohoReauthRequiredError,
)

logger = logging.getLogger("reporting_service")


class ZohoOAuthEngine(AbstractOAuthEngine):
    """
    Owns the full lifecycle of a Zoho CRM OAuth access token:

      1. Serve a cached, still-valid access token from Redis if one exists.
      2. Otherwise, refresh it via the stored refresh token (DB-persisted,
         encrypted at rest — see accounts_app.models.OAuthCredential).
      3. Guard the refresh call with a distributed Redis lock so concurrent
         requests/workers never issue overlapping refresh calls (Zoho
         invalidates the previous access token on every refresh, so a race
         here would cause spurious 401s under load).

    Client secret and refresh token never leave this module in plaintext —
    callers only ever receive a short-lived access token string.
    """

    provider_name = "zoho"

    def __init__(self):
        self._accounts_base_url = config.get_accounts_base_url()

    def _get_credential(self):
        from accounts_app.models import OAuthCredential

        try:
            return OAuthCredential.objects.get(provider=self.provider_name, is_active=True)
        except OAuthCredential.DoesNotExist as exc:
            raise ZohoReauthRequiredError(
                "No active Zoho OAuthCredential found. Run the Zoho OAuth "
                "bootstrap procedure described in docs/zoho_oauth_guide.md."
            ) from exc

    def get_valid_access_token(self) -> str:
        cached_token = cache.get(config.ACCESS_TOKEN_CACHE_KEY)
        if cached_token:
            return cached_token
        return self.force_refresh()

    def force_refresh(self) -> str:
        redis_conn = get_redis_connection("default")
        lock = redis_conn.lock(
            config.REFRESH_LOCK_KEY,
            timeout=config.REFRESH_LOCK_TIMEOUT_SECONDS,
        )
        acquired = lock.acquire(blocking=True, blocking_timeout=config.REFRESH_LOCK_TIMEOUT_SECONDS)
        try:
            # Another worker may have refreshed while we waited for the lock.
            cached_token = cache.get(config.ACCESS_TOKEN_CACHE_KEY)
            if cached_token:
                return cached_token
            return self._refresh_access_token()
        finally:
            if acquired:
                try:
                    lock.release()
                except Exception:  # noqa: BLE001 - lock may have already expired
                    pass

    def _refresh_access_token(self) -> str:
        credential = self._get_credential()

        start = timezone.now()
        try:
            token_response = self._call_token_endpoint(
                client_id=credential.client_id,
                client_secret=credential.client_secret,
                refresh_token=credential.refresh_token,
            )
        except ZohoInvalidGrantError:
            logger.critical(
                "zoho_oauth_invalid_grant",
                extra={"provider": self.provider_name},
            )
            raise
        except ZohoInvalidClientError:
            logger.critical(
                "zoho_oauth_invalid_client",
                extra={"provider": self.provider_name},
            )
            raise

        latency_ms = round((timezone.now() - start).total_seconds() * 1000, 2)
        access_token = token_response["access_token"]
        expires_in = int(token_response.get("expires_in", 3600))

        ttl = max(expires_in - config.TOKEN_EXPIRY_SAFETY_BUFFER_SECONDS, 30)
        cache.set(config.ACCESS_TOKEN_CACHE_KEY, access_token, timeout=ttl)
        self._persist_token(access_token, expires_in)
        record_token_refresh_latency(latency_ms)

        logger.info(
            "zoho_oauth_token_refreshed",
            extra={"provider": self.provider_name, "latency_ms": latency_ms, "expires_in": expires_in},
        )
        return access_token

    def _persist_token(self, access_token: str, expires_in: int) -> None:
        from accounts_app.models import OAuthToken

        OAuthToken.objects.update_or_create(
            provider=self.provider_name,
            defaults={
                "access_token": access_token,
                "expires_at": timezone.now() + timedelta(seconds=expires_in),
            },
        )

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=6),
        retry=retry_if_exception_type(httpx.TransportError),
    )
    def _call_token_endpoint(self, *, client_id: str, client_secret: str, refresh_token: str) -> dict:
        url = f"{self._accounts_base_url}{config.ZOHO_TOKEN_ENDPOINT_PATH}"
        with httpx.Client(timeout=15.0) as client:
            response = client.post(
                url,
                data={
                    "grant_type": "refresh_token",
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "refresh_token": refresh_token,
                },
            )

        payload = response.json()
        error = payload.get("error")
        if error == "invalid_client":
            raise ZohoInvalidClientError("Zoho rejected the client_id/client_secret pair.")
        if error == "invalid_grant" or error == "invalid_code":
            raise ZohoInvalidGrantError("Zoho rejected the refresh token.")
        if error or "access_token" not in payload:
            raise ZohoAPIError(f"Unexpected Zoho token response: {payload}")

        return payload
