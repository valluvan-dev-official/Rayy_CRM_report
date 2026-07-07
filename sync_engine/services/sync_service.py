import logging
from datetime import timedelta

from django.contrib.postgres.search import SearchVector
from django.db import connection
from django.utils import timezone

from integrations.zoho.client import ZohoCRMClient
from integrations.zoho.utils import parse_zoho_datetime
from sync_engine.models import SyncCheckpoint, SyncExecution
from sync_engine.services.module_registry import MODULE_REGISTRY

logger = logging.getLogger("reporting_service")

# How far back an incremental sync looks the very first time it runs for a
# module (i.e. before any checkpoint watermark exists). A full sync should
# normally run first, but this keeps incremental sync safe to run standalone.
DEFAULT_INCREMENTAL_LOOKBACK = timedelta(days=30)


class SyncService:
    """
    Orchestrates full sync, incremental sync, and deletion sync for every
    warehouse module. All three are idempotent (upsert by zoho_id) and
    checkpoint-aware: a crashed full sync resumes from the last completed
    page; incremental sync always starts from the last confirmed watermark.
    """

    def _ingest_records(self, module_key: str, raw_records: list[dict]) -> dict:
        spec = MODULE_REGISTRY[module_key]
        inserted = updated = skipped = 0
        touched_zoho_ids: list[str] = []
        max_modified = None

        for raw in raw_records:
            dto = spec.normalize_fn(raw)
            zoho_id = dto.id
            modified_at = parse_zoho_datetime(getattr(dto, "updated_at", None))
            created_at = parse_zoho_datetime(getattr(dto, "created_at", None))

            existing = spec.warehouse_model.objects.filter(zoho_id=zoho_id).first()

            # Conflict detection: an out-of-order/duplicate delivery carrying
            # a Modified_Time no newer than what's already stored is skipped
            # rather than overwriting newer local state with stale data.
            if existing and existing.source_modified_at and modified_at and modified_at <= existing.source_modified_at:
                skipped += 1
                continue

            fields = spec.build_fields_fn(raw, dto)
            defaults = {
                **fields,
                "source_created_at": created_at,
                "source_modified_at": modified_at,
                "raw_payload": raw,
                "is_deleted": False,
                "deleted_at": None,
            }

            if existing:
                defaults["version"] = existing.version + 1
                spec.warehouse_model.objects.filter(pk=existing.pk).update(**defaults)
                updated += 1
            else:
                spec.warehouse_model.objects.create(zoho_id=zoho_id, version=1, **defaults)
                inserted += 1

            touched_zoho_ids.append(zoho_id)
            if modified_at and (max_modified is None or modified_at > max_modified):
                max_modified = modified_at

        # SearchVector is a Postgres-only SQL function (unlike the field/index,
        # which degrade harmlessly on other backends) — full-text indexing is
        # simply skipped outside Postgres rather than erroring.
        if spec.search_fields and touched_zoho_ids and connection.vendor == "postgresql":
            spec.warehouse_model.objects.filter(zoho_id__in=touched_zoho_ids).update(
                search_vector=SearchVector(*spec.search_fields)
            )

        return {
            "inserted": inserted,
            "updated": updated,
            "skipped": skipped,
            "max_modified": max_modified,
        }

    def run_full_sync(self, module_key: str, *, triggered_by: str = "scheduled") -> SyncExecution | None:
        checkpoint, _ = SyncCheckpoint.objects.get_or_create(module_name=module_key)
        if checkpoint.status == "paused":
            logger.info("sync_skipped_paused", extra={"module_name": module_key, "sync_type": "full"})
            return None

        start_page = checkpoint.last_page_processed + 1 if checkpoint.status == "failed" else 1
        started_at = timezone.now()
        execution = SyncExecution.objects.create(
            module_name=module_key, sync_type="full", started_at=started_at,
            status="running", triggered_by=triggered_by,
        )
        checkpoint.status = "running"
        checkpoint.save(update_fields=["status"])

        inserted = updated = skipped = 0
        max_modified = None
        client = ZohoCRMClient()
        try:
            for page, records in client.iter_module_pages(module_key, start_page=start_page):
                result = self._ingest_records(module_key, records)
                inserted += result["inserted"]
                updated += result["updated"]
                skipped += result["skipped"]
                if result["max_modified"] and (max_modified is None or result["max_modified"] > max_modified):
                    max_modified = result["max_modified"]

                checkpoint.last_page_processed = page
                checkpoint.records_processed = inserted + updated
                checkpoint.save(update_fields=["last_page_processed", "records_processed"])
        except Exception as exc:  # noqa: BLE001 - deliberately broad: any failure must be checkpointed
            self._mark_failed(checkpoint, execution, started_at, exc, inserted=inserted, updated=updated, skipped=skipped)
            raise
        finally:
            client.close()

        self._mark_completed(
            checkpoint, execution, started_at,
            inserted=inserted, updated=updated, skipped=skipped, max_modified=max_modified,
        )
        checkpoint.last_page_processed = 0
        checkpoint.save(update_fields=["last_page_processed"])
        return execution

    def run_incremental_sync(self, module_key: str, *, triggered_by: str = "scheduled") -> SyncExecution | None:
        spec = MODULE_REGISTRY[module_key]
        if not spec.supports_incremental:
            raise ValueError(f"Module '{module_key}' does not support incremental sync; use run_full_sync.")

        checkpoint, _ = SyncCheckpoint.objects.get_or_create(module_name=module_key)
        if checkpoint.status == "paused":
            logger.info("sync_skipped_paused", extra={"module_name": module_key, "sync_type": "incremental"})
            return None

        since = checkpoint.last_record_timestamp or (timezone.now() - DEFAULT_INCREMENTAL_LOOKBACK)
        started_at = timezone.now()
        execution = SyncExecution.objects.create(
            module_name=module_key, sync_type="incremental", started_at=started_at,
            status="running", triggered_by=triggered_by,
        )
        checkpoint.status = "running"
        checkpoint.save(update_fields=["status"])

        client = ZohoCRMClient()
        try:
            records = client.get_modified_records(module_key, since)
            result = self._ingest_records(module_key, records)
        except Exception as exc:  # noqa: BLE001
            self._mark_failed(checkpoint, execution, started_at, exc)
            raise
        finally:
            client.close()

        self._mark_completed(
            checkpoint, execution, started_at,
            inserted=result["inserted"], updated=result["updated"], skipped=result["skipped"],
            max_modified=result["max_modified"],
        )
        return execution

    def run_deletion_sync(self, module_key: str, *, triggered_by: str = "scheduled") -> SyncExecution | None:
        spec = MODULE_REGISTRY[module_key]
        if not spec.supports_incremental:
            raise ValueError(f"Module '{module_key}' does not support deletion sync.")

        started_at = timezone.now()
        execution = SyncExecution.objects.create(
            module_name=module_key, sync_type="deletion", started_at=started_at,
            status="running", triggered_by=triggered_by,
        )

        client = ZohoCRMClient()
        deleted_count = 0
        try:
            deleted_stubs = client.get_deleted_record_ids(module_key)
            deleted_ids = [stub["id"] for stub in deleted_stubs if stub.get("id")]
            if deleted_ids:
                deleted_count = spec.warehouse_model.objects.filter(
                    zoho_id__in=deleted_ids, is_deleted=False
                ).update(is_deleted=True, deleted_at=timezone.now())
        except Exception as exc:  # noqa: BLE001
            ended_at = timezone.now()
            execution.status = "failed"
            execution.error_count = 1
            execution.error_details = [str(exc)]
            execution.ended_at = ended_at
            execution.duration_seconds = (ended_at - started_at).total_seconds()
            execution.save()
            raise
        finally:
            client.close()

        ended_at = timezone.now()
        execution.status = "success"
        execution.ended_at = ended_at
        execution.duration_seconds = (ended_at - started_at).total_seconds()
        execution.records_deleted = deleted_count
        execution.save()
        return execution

    def retry_failed(self, module_key: str, *, triggered_by: str = "retry") -> SyncExecution | None:
        checkpoint = SyncCheckpoint.objects.filter(module_name=module_key).first()
        if checkpoint and checkpoint.status == "paused":
            raise ValueError(f"Module '{module_key}' is paused; resume it before retrying.")

        last_failed = (
            SyncExecution.objects.filter(module_name=module_key, status="failed")
            .order_by("-started_at")
            .first()
        )
        if not last_failed:
            raise ValueError(f"No failed sync execution found for module '{module_key}'.")

        if last_failed.sync_type == "incremental":
            return self.run_incremental_sync(module_key, triggered_by=triggered_by)
        if last_failed.sync_type == "deletion":
            return self.run_deletion_sync(module_key, triggered_by=triggered_by)
        return self.run_full_sync(module_key, triggered_by=triggered_by)

    def pause(self, module_key: str | None = None) -> None:
        if module_key:
            SyncCheckpoint.objects.update_or_create(module_name=module_key, defaults={"status": "paused"})
        else:
            SyncCheckpoint.objects.update(status="paused")

    def resume(self, module_key: str | None = None) -> None:
        qs = SyncCheckpoint.objects.filter(status="paused")
        if module_key:
            qs = qs.filter(module_name=module_key)
        qs.update(status="idle")

    @staticmethod
    def _mark_failed(
        checkpoint: SyncCheckpoint,
        execution: SyncExecution,
        started_at,
        exc: Exception,
        *,
        inserted: int = 0,
        updated: int = 0,
        skipped: int = 0,
    ) -> None:
        ended_at = timezone.now()
        duration = (ended_at - started_at).total_seconds()

        checkpoint.status = "failed"
        checkpoint.error_message = str(exc)
        checkpoint.retry_count += 1
        checkpoint.duration_seconds = duration
        checkpoint.records_processed = inserted + updated
        checkpoint.save()

        execution.status = "failed"
        execution.error_count = 1
        execution.error_details = [str(exc)]
        execution.ended_at = ended_at
        execution.duration_seconds = duration
        execution.records_inserted = inserted
        execution.records_updated = updated
        execution.records_skipped = skipped
        execution.save()
        logger.error(
            "sync_execution_failed",
            extra={"module_name": execution.module_name, "sync_type": execution.sync_type, "detail": str(exc)},
        )

    @staticmethod
    def _mark_completed(
        checkpoint: SyncCheckpoint,
        execution: SyncExecution,
        started_at,
        *,
        inserted: int,
        updated: int,
        skipped: int,
        max_modified,
    ) -> None:
        ended_at = timezone.now()
        duration = (ended_at - started_at).total_seconds()

        checkpoint.status = "completed"
        checkpoint.last_successful_sync = ended_at
        if max_modified and (not checkpoint.last_record_timestamp or max_modified > checkpoint.last_record_timestamp):
            checkpoint.last_record_timestamp = max_modified
        checkpoint.duration_seconds = duration
        checkpoint.records_processed = inserted + updated
        checkpoint.retry_count = 0
        checkpoint.error_message = ""
        checkpoint.save()

        execution.status = "success"
        execution.ended_at = ended_at
        execution.duration_seconds = duration
        execution.records_inserted = inserted
        execution.records_updated = updated
        execution.records_skipped = skipped
        execution.save()
        logger.info(
            "sync_execution_succeeded",
            extra={
                "module_name": execution.module_name,
                "sync_type": execution.sync_type,
                "inserted": inserted,
                "updated": updated,
                "skipped": skipped,
            },
        )
