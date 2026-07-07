from django.contrib import admin

from sync_engine.models import SyncCheckpoint, SyncExecution


@admin.register(SyncCheckpoint)
class SyncCheckpointAdmin(admin.ModelAdmin):
    list_display = ("module_name", "status", "last_successful_sync", "records_processed", "retry_count")


@admin.register(SyncExecution)
class SyncExecutionAdmin(admin.ModelAdmin):
    list_display = ("module_name", "sync_type", "status", "started_at", "ended_at", "records_inserted", "records_updated")
    list_filter = ("module_name", "sync_type", "status")
    readonly_fields = [f.name for f in SyncExecution._meta.fields]
