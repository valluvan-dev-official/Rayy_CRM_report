from django.db import models

from accounts_app.fields import EncryptedTextField


class OAuthCredential(models.Model):
    """
    Long-lived OAuth application credentials for a single provider
    (Zoho, and future providers). Client secret and refresh token are
    encrypted at rest and are never included in any serializer or log line.
    """

    provider = models.CharField(max_length=50, unique=True)
    client_id = models.CharField(max_length=255)
    client_secret = EncryptedTextField()
    refresh_token = EncryptedTextField()
    dc_region = models.CharField(max_length=10, blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "oauth_credential"

    def __str__(self):
        return f"OAuthCredential(provider={self.provider})"


class OAuthToken(models.Model):
    """
    Durable record of the most recently issued access token per provider.
    Redis is the primary read path (see ZohoOAuthEngine); this table exists so
    a fresh access token can be recovered after a full cache flush without
    forcing an unnecessary refresh call to the provider.
    """

    provider = models.CharField(max_length=50, unique=True)
    access_token = EncryptedTextField()
    expires_at = models.DateTimeField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "oauth_token"

    def __str__(self):
        return f"OAuthToken(provider={self.provider}, expires_at={self.expires_at})"
