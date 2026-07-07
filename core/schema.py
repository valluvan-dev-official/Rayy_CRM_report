from drf_spectacular.extensions import OpenApiAuthenticationExtension


class ApiKeyScheme(OpenApiAuthenticationExtension):
    """
    Registers core.authentication.ApiKeyAuthentication as an OpenAPI `apiKey`
    security scheme so Swagger UI renders an Authorize button for it. This is
    documentation-only — it does not participate in request authentication,
    which remains entirely defined by ApiKeyAuthentication.authenticate().
    """

    target_class = "core.authentication.ApiKeyAuthentication"
    name = "ApiKeyAuth"

    def get_security_definition(self, auto_schema):
        return {
            "type": "apiKey",
            "in": "header",
            "name": "X-API-Key",
            "description": (
                "Power BI / reporting API key. Checked against REPORTING_API_KEYS. "
                "Required for /api/reports/*."
            ),
        }
