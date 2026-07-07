class ZohoAPIError(Exception):
    """Raised for any non-recoverable error returned by the Zoho CRM API."""


class ZohoInvalidClientError(ZohoAPIError):
    """Raised when Zoho rejects the client_id/client_secret pair."""


class ZohoInvalidGrantError(ZohoAPIError):
    """Raised when Zoho rejects the refresh token (revoked, expired, or wrong DC)."""


class ZohoReauthRequiredError(ZohoAPIError):
    """
    Raised when the OAuth engine determines the stored refresh token can no
    longer be used and an administrator must re-authorize the application
    (generate a new grant token and refresh token).
    """
