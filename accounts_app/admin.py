from django.contrib import admin

from accounts_app.models import OAuthCredential, OAuthToken


@admin.register(OAuthCredential)
class OAuthCredentialAdmin(admin.ModelAdmin):
    list_display = ("provider", "client_id", "dc_region", "is_active", "updated_at")
    readonly_fields = ("created_at", "updated_at")
    # Secrets are intentionally excluded from list_display and never rendered
    # in plaintext anywhere in the admin.


@admin.register(OAuthToken)
class OAuthTokenAdmin(admin.ModelAdmin):
    list_display = ("provider", "expires_at", "updated_at")
    readonly_fields = ("updated_at",)
