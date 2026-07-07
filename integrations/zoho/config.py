from django.conf import settings

# Zoho data-center domain mapping. Every DC has its own accounts (OAuth) host
# and API host — using the wrong one for a given org silently fails auth.
DC_DOMAINS = {
    "US": {"accounts": "accounts.zoho.com", "api": "www.zohoapis.com"},
    "EU": {"accounts": "accounts.zoho.eu", "api": "www.zohoapis.eu"},
    "IN": {"accounts": "accounts.zoho.in", "api": "www.zohoapis.in"},
    "CN": {"accounts": "accounts.zoho.com.cn", "api": "www.zohoapis.com.cn"},
    "JP": {"accounts": "accounts.zoho.jp", "api": "www.zohoapis.jp"},
    "AU": {"accounts": "accounts.zoho.com.au", "api": "www.zohoapis.com.au"},
}


def get_accounts_base_url(dc_region: str | None = None) -> str:
    dc = (dc_region or settings.ZOHO_DC or "US").upper()
    domain = DC_DOMAINS.get(dc, DC_DOMAINS["US"])["accounts"]
    return f"https://{domain}"


def get_api_base_url(dc_region: str | None = None) -> str:
    dc = (dc_region or settings.ZOHO_DC or "US").upper()
    domain = DC_DOMAINS.get(dc, DC_DOMAINS["US"])["api"]
    version = settings.ZOHO_API_VERSION
    return f"https://{domain}/crm/{version}"


ZOHO_TOKEN_ENDPOINT_PATH = "/oauth/v2/token"

# Redis cache keys / lock names used by the OAuth engine.
ACCESS_TOKEN_CACHE_KEY = "zoho:access_token"
REFRESH_LOCK_KEY = "zoho:oauth:refresh_lock"
REFRESH_LOCK_TIMEOUT_SECONDS = 30
TOKEN_EXPIRY_SAFETY_BUFFER_SECONDS = 60
