import logging

from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from core.pagination import StandardResultsSetPagination
from core.permissions import IsApiKeyAuthenticated
from sync_engine.authentication import AdminApiKeyAuthentication
from sync_engine.models import SyncCheckpoint, SyncExecution
from sync_engine.serializers import SyncCheckpointSerializer, SyncExecutionSerializer
from sync_engine.services.module_registry import MODULE_REGISTRY
from sync_engine.services.sync_service import SyncService
from tasks.warehouse_sync_tasks import retry_failed_sync as retry_failed_sync_task
from tasks.warehouse_sync_tasks import run_full_sync as run_full_sync_task
from tasks.warehouse_sync_tasks import run_incremental_sync as run_incremental_sync_task

logger = logging.getLogger("reporting_service")


def _validate_module(module_key: str) -> None:
    if module_key not in MODULE_REGISTRY:
        raise ValidationError({"module": f"Unknown module '{module_key}'."})


def _audit(action: str, request, **extra) -> None:
    """
    Every admin sync-control action is logged at INFO with who (masked key
    label) did what — correlation ID and secret-masking are already handled
    by the existing structured logging/middleware, so this just adds the
    action-specific fields.
    """
    logger.info("admin_sync_action", extra={"action": action, "actor": str(request.user), **extra})


class BaseAdminSyncView(APIView):
    authentication_classes = [AdminApiKeyAuthentication]
    permission_classes = [IsApiKeyAuthenticated]
    throttle_scope = "admin_sync"


class TriggerFullSyncView(BaseAdminSyncView):
    def post(self, request, module):
        _validate_module(module)
        run_full_sync_task.delay(module, triggered_by="manual")
        _audit("trigger_full_sync", request, module_name=module)
        return Response({"status": "queued", "module": module, "sync_type": "full"}, status=202)


class TriggerIncrementalSyncView(BaseAdminSyncView):
    def post(self, request, module):
        _validate_module(module)
        if not MODULE_REGISTRY[module].supports_incremental:
            raise ValidationError({"module": f"'{module}' does not support incremental sync."})
        run_incremental_sync_task.delay(module)
        _audit("trigger_incremental_sync", request, module_name=module)
        return Response({"status": "queued", "module": module, "sync_type": "incremental"}, status=202)


class PauseSyncView(BaseAdminSyncView):
    def post(self, request):
        module = request.data.get("module")
        if module:
            _validate_module(module)
        SyncService().pause(module)
        _audit("pause_sync", request, module_name=module or "all")
        return Response({"status": "paused", "module": module or "all"})


class ResumeSyncView(BaseAdminSyncView):
    def post(self, request):
        module = request.data.get("module")
        if module:
            _validate_module(module)
        SyncService().resume(module)
        _audit("resume_sync", request, module_name=module or "all")
        return Response({"status": "resumed", "module": module or "all"})


class SyncStatusView(BaseAdminSyncView):
    def get(self, request):
        checkpoints = SyncCheckpoint.objects.all().order_by("module_name")
        serializer = SyncCheckpointSerializer(checkpoints, many=True)
        return Response({"data": serializer.data})


class SyncHistoryView(BaseAdminSyncView, ListAPIView):
    queryset = SyncExecution.objects.all()
    serializer_class = SyncExecutionSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        queryset = super().get_queryset()
        module = self.request.query_params.get("module")
        if module:
            queryset = queryset.filter(module_name=module)
        return queryset


class RetrySyncView(BaseAdminSyncView):
    def post(self, request, module):
        _validate_module(module)
        has_failed_execution = SyncExecution.objects.filter(module_name=module, status="failed").exists()
        if not has_failed_execution:
            raise ValidationError({"module": f"No failed sync execution found for module '{module}'."})

        retry_failed_sync_task.delay(module)
        _audit("retry_sync", request, module_name=module)
        return Response({"status": "queued", "module": module}, status=202)
