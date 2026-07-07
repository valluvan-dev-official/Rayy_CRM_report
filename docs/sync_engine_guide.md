# Sync Engine Guide

## What syncs, and how often

| Module | Full sync | Incremental sync | Deletion sync |
|---|---|---|---|
| Leads, Contacts, Deals | manual / admin API | every 5 min (Celery Beat) | weekly (`run_weekly_integrity_check`) |
| Accounts, Products, Tasks, Invoices, Activities | manual / admin API | manual / admin API | weekly |
| Users | manual / admin API only | not supported (no Zoho endpoint) | not supported |

`CrmModule` (module/field metadata) is refreshed hourly via
`tasks.warehouse_sync_tasks.run_metadata_sync`.

## Bootstrapping a new environment

After following `docs/zoho_oauth_guide.md` to seed `OAuthCredential`, run an
initial full sync for every module before turning on incremental sync (which
assumes a full sync has already established a baseline):

```bash
python manage.py shell
```

```python
from sync_engine.services.sync_service import SyncService

service = SyncService()
for module in ["leads", "contacts", "deals", "accounts", "products", "users", "tasks", "invoices", "activities"]:
    execution = service.run_full_sync(module, triggered_by="manual")
    print(module, execution.status, execution.records_inserted)
```

Or via the admin API (see below) once the service is running with Celery.

## Admin sync-control API

Base path: `/api/admin/sync/`. Auth header: `X-Admin-API-Key` (checked
against `ADMIN_API_KEYS` in `.env` — **not** the same key set Power BI uses).

| Method | Path | Effect |
|---|---|---|
| `POST` | `/full/<module>` | Enqueues a full sync (resumes from checkpoint if the last run failed mid-page) |
| `POST` | `/incremental/<module>` | Enqueues an incremental sync (400 if the module doesn't support it, e.g. `users`) |
| `POST` | `/pause` | Body `{"module": "leads"}` pauses one module, or omit `module` to pause all |
| `POST` | `/resume` | Same shape as `/pause` |
| `GET` | `/status` | Current `SyncCheckpoint` for every module |
| `GET` | `/history?module=leads` | Paginated `SyncExecution` history, optionally filtered by module |
| `POST` | `/retry/<module>` | Re-enqueues the same sync type as the module's most recent failed execution; 400 if there isn't one |

All trigger/pause/resume/retry actions return **202/200 immediately** — the
actual sync runs asynchronously via Celery, so the HTTP request never blocks
on a full page-by-page Zoho fetch.

## Monitoring

`GET /api/sync-dashboard` (also `X-Admin-API-Key`) returns:

```json
{
  "modules": [
    {"module": "leads", "status": "completed", "last_sync": "...", "next_sync": "...", "retry_count": 0, "error_message": ""}
  ],
  "queue": {"active": 0, "reserved": 0, "workers_online": 1},
  "avg_processing_seconds": 1.24,
  "failed_sync_count_24h": 0
}
```

`queue` reflects live Celery worker state (via `celery_app.control.inspect()`)
— it degrades to `{"active": null, "reserved": null, "workers_online": 0}`
rather than erroring if no worker is currently reachable.

## Data quality

`sync_engine.services.data_quality.run_data_quality_checks()` runs on the
`daily-full-validation` and `weekly-integrity-check` beat schedules, checking:

- **Duplicate detection** — same email across different `zoho_id`s (leads,
  contacts, users).
- **Null validation** — required fields (`name`/`subject`) blank.
- **Broken relationship detection** — `owner_id`/`account_id` values with no
  matching row in `crm_users`/`crm_accounts` (expected transiently during
  incremental sync if a parent record hasn't synced yet; persistent breakage
  usually means a bad Zoho record or an org restructure).
- **Schema drift** — fields present in a record's raw payload that aren't in
  the cached `CrmModule.fields` list (a signal that Zoho added a field and
  the normalize/warehouse mapping should be updated).

Issues are logged at `WARNING` and returned as a structured per-module report
(surfaced in the monitoring dashboard).

## Full-text search

`crm_leads`, `crm_contacts`, `crm_deals`, and `crm_accounts` each have a
Postgres `SearchVectorField` + GIN index, populated at ingest time from each
row's key text fields (see `search_fields` in
`sync_engine/services/module_registry.py`). Query it directly:

```python
from django.contrib.postgres.search import SearchQuery
from warehouse.models import CrmLead

CrmLead.objects.filter(search_vector=SearchQuery("acme"), is_deleted=False)
```

This is Postgres-only — the sync engine detects non-Postgres backends
(`connection.vendor`) and skips populating `search_vector` rather than
erroring, so the warehouse schema still works (minus full-text search) if
ever run against a different database in local development.
