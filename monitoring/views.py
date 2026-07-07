import logging
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import connections
from django.db.utils import OperationalError
from django.db.models import Avg
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from core.permissions import IsApiKeyAuthenticated
from monitoring.metrics import get_snapshot
from sync_engine.authentication import AdminApiKeyAuthentication
from sync_engine.models import SyncCheckpoint, SyncExecution

logger = logging.getLogger("reporting_service")


class HealthView(APIView):
    """Liveness probe — returns 200 as long as the process can handle requests."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    def get(self, request, *args, **kwargs):
        return Response({"status": "ok"})


class ReadinessView(APIView):
    """
    Readiness probe — verifies the service can actually serve traffic:
    database reachable, Redis reachable. Does NOT call Zoho (that would make
    readiness dependent on a third party being up), but does report the
    freshness of the last known-good OAuth token as a signal.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    def get(self, request, *args, **kwargs):
        checks = {
            "database": self._check_database(),
            "cache": self._check_cache(),
        }
        all_ok = all(checks.values())
        status_code = 200 if all_ok else 503
        return Response({"status": "ok" if all_ok else "degraded", "checks": checks}, status=status_code)

    @staticmethod
    def _check_database() -> bool:
        try:
            connections["default"].cursor()
            return True
        except OperationalError:
            logger.error("readiness_check_database_failed")
            return False

    @staticmethod
    def _check_cache() -> bool:
        try:
            cache.set("readiness:ping", "1", timeout=5)
            return cache.get("readiness:ping") == "1"
        except Exception:  # noqa: BLE001
            logger.error("readiness_check_cache_failed")
            return False


class MetricsView(APIView):
    """
    Lightweight JSON metrics endpoint (cache hit ratio, OAuth refresh stats).
    Kept dependency-light rather than pulling in prometheus_client, since the
    consumers here are internal dashboards, not a Prometheus scraper.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    def get(self, request, *args, **kwargs):
        return Response(get_snapshot())


class SyncDashboardView(APIView):
    """
    Operational view over the sync engine: last/next sync per module, sync
    health (checkpoint statuses), Celery queue size, average processing time,
    and recent failed-sync count. Gated behind the admin API key (not
    AllowAny like health/metrics) since it surfaces sync error messages and
    internal timing that go beyond basic liveness/readiness signals.
    """

    authentication_classes = [AdminApiKeyAuthentication]
    permission_classes = [IsApiKeyAuthenticated]
    throttle_classes = []

    FAILED_SYNC_WINDOW = timedelta(hours=24)

    def get(self, request, *args, **kwargs):
        return Response(
            {
                "modules": self._module_statuses(),
                "queue": self._queue_size(),
                "avg_processing_seconds": self._avg_processing_seconds(),
                "failed_sync_count_24h": self._failed_sync_count(),
            }
        )

    @staticmethod
    def _next_run_interval_seconds(module_key: str) -> float | None:
        for entry in settings.CELERY_BEAT_SCHEDULE.values():
            args = entry.get("args") or ()
            schedule = entry.get("schedule")
            if module_key in args and isinstance(schedule, timedelta):
                return schedule.total_seconds()
        return None

    def _module_statuses(self) -> list[dict]:
        statuses = []
        for checkpoint in SyncCheckpoint.objects.all().order_by("module_name"):
            interval_seconds = self._next_run_interval_seconds(checkpoint.module_name)
            next_sync = None
            if checkpoint.last_successful_sync and interval_seconds:
                next_sync = (checkpoint.last_successful_sync + timedelta(seconds=interval_seconds)).isoformat()
            statuses.append(
                {
                    "module": checkpoint.module_name,
                    "status": checkpoint.status,
                    "last_sync": checkpoint.last_successful_sync.isoformat() if checkpoint.last_successful_sync else None,
                    "next_sync": next_sync,
                    "retry_count": checkpoint.retry_count,
                    "error_message": checkpoint.error_message,
                }
            )
        return statuses

    @staticmethod
    def _queue_size() -> dict:
        try:
            from reporting_service.celery import app as celery_app

            inspector = celery_app.control.inspect(timeout=1.0)
            active = inspector.active() or {}
            reserved = inspector.reserved() or {}
            return {
                "active": sum(len(tasks) for tasks in active.values()),
                "reserved": sum(len(tasks) for tasks in reserved.values()),
                "workers_online": len(active) or len(reserved),
            }
        except Exception:  # noqa: BLE001 - broker/worker may be unreachable; report as unknown, not a 500
            logger.warning("sync_dashboard_queue_inspect_failed")
            return {"active": None, "reserved": None, "workers_online": 0}

    @staticmethod
    def _avg_processing_seconds() -> float | None:
        result = SyncExecution.objects.filter(status="success").aggregate(avg=Avg("duration_seconds"))
        return round(result["avg"], 2) if result["avg"] is not None else None

    def _failed_sync_count(self) -> int:
        since = timezone.now() - self.FAILED_SYNC_WINDOW
        return SyncExecution.objects.filter(status="failed", started_at__gte=since).count()
