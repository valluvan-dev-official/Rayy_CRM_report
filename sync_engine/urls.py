from django.urls import path

from sync_engine.views import (
    PauseSyncView,
    ResumeSyncView,
    RetrySyncView,
    SyncHistoryView,
    SyncStatusView,
    TriggerFullSyncView,
    TriggerIncrementalSyncView,
)

urlpatterns = [
    path("full/<str:module>", TriggerFullSyncView.as_view(), name="admin-sync-full"),
    path("incremental/<str:module>", TriggerIncrementalSyncView.as_view(), name="admin-sync-incremental"),
    path("pause", PauseSyncView.as_view(), name="admin-sync-pause"),
    path("resume", ResumeSyncView.as_view(), name="admin-sync-resume"),
    path("status", SyncStatusView.as_view(), name="admin-sync-status"),
    path("history", SyncHistoryView.as_view(), name="admin-sync-history"),
    path("retry/<str:module>", RetrySyncView.as_view(), name="admin-sync-retry"),
]
