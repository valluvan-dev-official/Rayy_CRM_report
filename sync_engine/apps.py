from django.apps import AppConfig


class SyncEngineConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "sync_engine"

    def ready(self):
        # Registers AdminApiKeyScheme with drf-spectacular's extension registry
        # (see sync_engine/schema.py) so Swagger UI can render an Authorize
        # button for AdminApiKeyAuthentication. Import side effect only.
        import sync_engine.schema  # noqa: F401
