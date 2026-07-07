import abc


class AbstractOAuthEngine(abc.ABC):
    """
    Provider-agnostic OAuth2 engine contract. Every SaaS integration (Zoho today;
    Salesforce, HubSpot, etc. tomorrow) implements this so the rest of the
    codebase (clients, services) never needs to know provider-specific OAuth
    details — it only ever calls `get_valid_access_token()`.
    """

    provider_name: str

    @abc.abstractmethod
    def get_valid_access_token(self) -> str:
        """Return a currently-valid access token, refreshing it if necessary."""
        raise NotImplementedError

    @abc.abstractmethod
    def force_refresh(self) -> str:
        """Bypass the cache and unconditionally obtain a fresh access token."""
        raise NotImplementedError
