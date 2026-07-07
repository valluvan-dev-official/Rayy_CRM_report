import hmac

from django.conf import settings
from rest_framework import authentication, exceptions

ADMIN_API_KEY_HEADER = "HTTP_X_ADMIN_API_KEY"


class AdminApiKeyUser:
    """Mirrors core.authentication.ApiKeyUser but for admin sync-control callers."""

    is_authenticated = True

    def __init__(self, key_label: str):
        self.key_label = key_label
        self.pk = key_label

    def __str__(self):
        return f"AdminApiKeyUser({self.key_label})"


class AdminApiKeyAuthentication(authentication.BaseAuthentication):
    """
    Authenticates sync-control operators via a distinct `X-Admin-API-Key`
    header checked against `settings.ADMIN_API_KEYS`. Deliberately separate
    from `core.authentication.ApiKeyAuthentication` (which reads
    `REPORTING_API_KEYS` from an `X-API-Key` header): a leaked Power BI
    reporting key must never be able to trigger, pause, or resume a sync, and
    using a different header name (not just a different key value) means a
    reporting key sent on the wrong header is rejected outright rather than
    silently falling through to a lookup against the wrong key set.
    """

    def authenticate(self, request):
        provided_key = request.META.get(ADMIN_API_KEY_HEADER)
        if not provided_key:
            return None

        for configured_key in settings.ADMIN_API_KEYS:
            if configured_key and hmac.compare_digest(provided_key, configured_key):
                return (AdminApiKeyUser(key_label=provided_key[:6] + "..."), None)

        raise exceptions.AuthenticationFailed("Invalid admin API key.")

    def authenticate_header(self, request):
        return "X-Admin-API-Key"
