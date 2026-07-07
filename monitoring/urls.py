from django.urls import path

from monitoring.views import HealthView, MetricsView, ReadinessView, SyncDashboardView

urlpatterns = [
    path("health", HealthView.as_view(), name="health"),
    path("health/ready", ReadinessView.as_view(), name="health-ready"),
    path("metrics", MetricsView.as_view(), name="metrics"),
    path("sync-dashboard", SyncDashboardView.as_view(), name="sync-dashboard"),
]
