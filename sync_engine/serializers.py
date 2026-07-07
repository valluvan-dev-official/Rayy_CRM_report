from rest_framework import serializers

from sync_engine.models import SyncCheckpoint, SyncExecution


class SyncCheckpointSerializer(serializers.ModelSerializer):
    class Meta:
        model = SyncCheckpoint
        fields = [
            "module_name", "status", "last_successful_sync", "last_record_timestamp",
            "last_page_processed", "duration_seconds", "records_processed",
            "error_message", "retry_count", "updated_at",
        ]


class SyncExecutionSerializer(serializers.ModelSerializer):
    class Meta:
        model = SyncExecution
        fields = [
            "id", "module_name", "sync_type", "started_at", "ended_at", "status",
            "duration_seconds", "records_inserted", "records_updated", "records_deleted",
            "records_skipped", "error_count", "error_details", "triggered_by", "created_at",
        ]
