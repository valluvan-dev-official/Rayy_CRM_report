from drf_spectacular.extensions import OpenApiAuthenticationExtension


class AdminApiKeyScheme(OpenApiAuthenticationExtension):
    """
    Registers sync_engine.authentication.AdminApiKeyAuthentication as an
    OpenAPI `apiKey` security scheme so Swagger UI renders an Authorize button
    for it, distinct from the reporting ApiKeyAuth scheme (core/schema.py).
    Documentation-only — request authentication is unchanged, defined
    entirely by AdminApiKeyAuthentication.authenticate().
    """

    target_class = "sync_engine.authentication.AdminApiKeyAuthentication"
    name = "AdminApiKeyAuth"

    def get_security_definition(self, auto_schema):
        return {
            "type": "apiKey",
            "in": "header",
            "name": "X-Admin-API-Key",
            "description": (
                "Sync-control admin API key. Checked against ADMIN_API_KEYS. "
                "Required for /api/admin/sync/* and /api/sync-dashboard. "
                "Distinct from the reporting X-API-Key — never reuse the same value."
            ),
        }
