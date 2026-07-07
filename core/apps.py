from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self):
        # Registers ApiKeyScheme with drf-spectacular's extension registry
        # (see core/schema.py) so Swagger UI can render an Authorize button
        # for ApiKeyAuthentication. Import side effect only — no other setup.
        import core.schema  # noqa: F401
