import hmac

from django.conf import settings
from rest_framework import authentication, exceptions

API_KEY_HEADER = "HTTP_X_API_KEY"


class ApiKeyUser:
    """Lightweight stand-in for a Django user, representing an authenticated API consumer."""

    is_authenticated = True

    def __init__(self, key_label: str):
        self.key_label = key_label
        # DRF's ScopedRateThrottle keys authenticated requests off request.user.pk.
        self.pk = key_label

    def __str__(self):
        return f"ApiKeyUser({self.key_label})"


class ApiKeyAuthentication(authentication.BaseAuthentication):
    """
    Authenticates Power BI / BI-tool consumers via a static API key sent in the
    `X-API-Key` header. Keys are configured via the REPORTING_API_KEYS env var —
    there is no OAuth, session, or credential exchange on this side; that
    complexity is fully contained in the Zoho OAuth engine.
    """

    def authenticate(self, request):
        provided_key = request.META.get(API_KEY_HEADER)
        if not provided_key:
            return None

        for configured_key in settings.REPORTING_API_KEYS:
            if configured_key and hmac.compare_digest(provided_key, configured_key):
                return (ApiKeyUser(key_label=provided_key[:6] + "..."), None)

        raise exceptions.AuthenticationFailed("Invalid API key.")

    def authenticate_header(self, request):
        return "X-API-Key"
