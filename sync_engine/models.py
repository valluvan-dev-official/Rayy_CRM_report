from django.db import models

MODULE_CHOICES = [
    ("leads", "Leads"),
    ("contacts", "Contacts"),
    ("deals", "Deals"),
    ("accounts", "Accounts"),
    ("users", "Users"),
    ("products", "Products"),
    ("tasks", "Tasks"),
    ("invoices", "Invoices"),
    ("activities", "Activities"),
]

CHECKPOINT_STATUS_CHOICES = [
    ("idle", "Idle"),
    ("running", "Running"),
    ("completed", "Completed"),
    ("failed", "Failed"),
    ("paused", "Paused"),
]

EXECUTION_STATUS_CHOICES = [
    ("running", "Running"),
    ("success", "Success"),
    ("failed", "Failed"),
    ("partial", "Partial"),
]

SYNC_TYPE_CHOICES = [
    ("full", "Full"),
    ("incremental", "Incremental"),
    ("deletion", "Deletion"),
]

TRIGGERED_BY_CHOICES = [
    ("scheduled", "Scheduled"),
    ("manual", "Manual"),
    ("retry", "Retry"),
]


class SyncCheckpoint(models.Model):
    """
    One row per module — the sync engine's resume/watermark state. Incremental
    syncs fetch only records with Modified_Time > last_record_timestamp;
    full syncs resume from last_page_processed if a prior run didn't complete.
    """

    module_name = models.CharField(max_length=50, choices=MODULE_CHOICES, unique=True)
    last_successful_sync = models.DateTimeField(null=True, blank=True)
    last_record_timestamp = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=CHECKPOINT_STATUS_CHOICES, default="idle")
    last_page_processed = models.PositiveIntegerField(default=0)
    duration_seconds = models.FloatField(null=True, blank=True)
    records_processed = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    retry_count = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sync_checkpoint"

    def __str__(self):
        return f"SyncCheckpoint({self.module_name}, {self.status})"


class SyncExecution(models.Model):
    """Append-only execution history — one row per sync run, for audit and monitoring."""

    module_name = models.CharField(max_length=50, choices=MODULE_CHOICES, db_index=True)
    sync_type = models.CharField(max_length=20, choices=SYNC_TYPE_CHOICES)
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=EXECUTION_STATUS_CHOICES, default="running")
    duration_seconds = models.FloatField(null=True, blank=True)
    records_inserted = models.PositiveIntegerField(default=0)
    records_updated = models.PositiveIntegerField(default=0)
    records_deleted = models.PositiveIntegerField(default=0)
    records_skipped = models.PositiveIntegerField(default=0)
    error_count = models.PositiveIntegerField(default=0)
    error_details = models.JSONField(default=list, blank=True)
    triggered_by = models.CharField(max_length=20, choices=TRIGGERED_BY_CHOICES, default="scheduled")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "sync_execution"
        indexes = [models.Index(fields=["module_name", "-started_at"])]
        ordering = ["-started_at"]

    def __str__(self):
        return f"SyncExecution({self.module_name}, {self.sync_type}, {self.status})"
