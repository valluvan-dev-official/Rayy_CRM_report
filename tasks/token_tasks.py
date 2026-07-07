import logging

from celery import shared_task

from integrations.zoho.exceptions import ZohoAPIError
from integrations.zoho.oauth import ZohoOAuthEngine

logger = logging.getLogger("reporting_service")


@shared_task(
    name="tasks.token_tasks.refresh_oauth_tokens",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def refresh_oauth_tokens(self):
    """
    Proactively refreshes the Zoho access token before it expires, so
    request-time latency never includes an OAuth round trip and so a
    revoked/expired refresh token is caught by monitoring quickly rather
    than surfacing first as a user-facing API failure.
    """
    try:
        ZohoOAuthEngine().force_refresh()
        logger.info("refresh_oauth_tokens_succeeded")
    except ZohoAPIError as exc:
        logger.error("refresh_oauth_tokens_failed", extra={"detail": str(exc)})
        raise self.retry(exc=exc)
