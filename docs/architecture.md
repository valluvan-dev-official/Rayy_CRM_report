# Architecture

## Purpose

This service is a standalone ETL + data warehouse platform between Zoho CRM
and Power BI (or any other BI tool). It exists so that:

- Power BI never holds Zoho OAuth credentials, and never depends on Zoho's
  availability, rate limits, or latency during a dashboard refresh.
- Zoho OAuth logic lives in exactly one place and is reusable for future
  providers (Salesforce, HubSpot, ...).
- BI tools consume a stable, normalized JSON contract backed by a local
  PostgreSQL warehouse, not Zoho's raw, frequently-changing, rate-limited API.

It has **no dependency on the LMS** or any other application in this
workspace — it is deployed and operated independently.

## The two halves of the system

**1. Background sync engine** (Zoho → warehouse): `sync_engine` +
`tasks/warehouse_sync_tasks.py` continuously replicate Zoho CRM data into
local PostgreSQL tables (`warehouse/models.py`), on a schedule (Celery Beat)
or on demand (`/api/admin/sync/*`).

**2. Reporting API** (warehouse → Power BI): `/api/reports/*` reads
*exclusively* from PostgreSQL. It has no code path that calls Zoho — even if
Zoho is completely unreachable, every reporting endpoint keeps serving the
most recently synced data.

```mermaid
flowchart LR
    subgraph "Background sync (Zoho -> warehouse)"
        BEAT[Celery Beat] --> WORKER[Celery Worker]
        ADMIN[POST /api/admin/sync/*<br/>X-Admin-API-Key] --> WORKER
        WORKER --> SYNC[SyncService<br/>full / incremental / deletion]
        SYNC --> CHECKPOINT[(SyncCheckpoint /<br/>SyncExecution)]
        SYNC --> OAUTH[ZohoOAuthEngine]
        OAUTH --> CRED[(encrypted OAuthCredential/OAuthToken)]
        OAUTH --> ZOHO_AUTH[Zoho Accounts]
        SYNC --> CLIENT[ZohoCRMClient]
        CLIENT --> ZOHO_API[Zoho CRM API]
        SYNC --> WH[(PostgreSQL warehouse<br/>crm_leads, crm_deals, ...)]
    end

    subgraph "Reporting API (warehouse -> Power BI)"
        PBI[Power BI] -- "GET /api/reports/* (X-API-Key)" --> API[Reporting Service]
        API --> SVC[ReportService / DashboardService]
        SVC --> CACHE[(Redis Cache)]
        SVC --> WH
    end
```

Note there is **no arrow from the Reporting API subgraph to Zoho** — that's
the whole point.

## Layered request flow (reporting side)

```
DRF View (reports/views.py)
    -> Service (reports/services/report_service.py, dashboard_service.py)
        -> Cache Repository (reports/repositories/cache_repository.py)   [checked first]
        -> Warehouse query (warehouse/models.py, via Django ORM)         [on cache miss]
    -> Serializer -> standard JSON envelope
```

`cached=true` in the response envelope now means "served from Redis";
`cached=false` means "fresh PostgreSQL query" — both are always
Zoho-independent, so Power BI's contract and its meaning are unchanged.

## Layered flow (sync side)

```
Celery task (tasks/warehouse_sync_tasks.py)
    -> SyncService (sync_engine/services/sync_service.py)
        -> ZohoCRMClient (integrations/zoho/client.py)          [fetch]
            -> ZohoOAuthEngine (integrations/zoho/oauth.py)     [valid access token]
        -> module_registry normalize_fn (reports/dto/*.py)      [reused from the original DTO layer]
        -> warehouse model upsert (idempotent, by zoho_id)
        -> SyncCheckpoint / SyncExecution bookkeeping
```

Enforced rules:

- Views contain no business logic — they call exactly one service method.
- `ReportService`/`DashboardService` never import `ZohoCRMClient` — the
  reporting path is fully decoupled from Zoho.
- `SyncService` is the only thing that calls `ZohoCRMClient`.
- `integrations/base/` defines provider-agnostic contracts so a second
  provider integration can be added without touching `reports/`, `sync_engine/`,
  or `core/`.

## Sync strategy

- **Initial full sync**: paginates every record for a module
  (`iter_module_pages`), upserts by `zoho_id`, checkpoints after every page
  so a crash resumes from the last completed page rather than starting over.
- **Incremental sync** (every 5 min for leads/contacts/deals): fetches only
  records with `Modified_Time` greater than the last confirmed watermark
  (Zoho Search API), via `get_modified_records`.
- **Deletion sync**: reconciles soft-deletes via Zoho's dedicated Deleted
  Records API (`get_deleted_record_ids`) — warehouse rows are never hard-deleted
  (`is_deleted`/`deleted_at` columns), preserving history and referential
  context for `owner_id`/`account_id` lookups elsewhere.
- **Conflict detection**: an incoming record whose `Modified_Time` is not
  newer than what's already stored is skipped (counted as `records_skipped`),
  protecting against out-of-order/duplicate delivery.
- **Idempotency**: every ingest path is a `zoho_id`-keyed upsert; re-running
  a full or incremental sync with identical data is a safe no-op.

## Response envelope

Every `/api/reports/*` endpoint returns:

```json
{
  "data": [ { "...": "normalized fields" } ],
  "meta": {
    "count": 2,
    "cached": true,
    "generated_at": "2026-07-03T12:00:00+00:00"
  }
}
```

Errors always use:

```json
{ "error": { "code": "zoho_reauth_required", "message": "..." } }
```

`error.code` is stable and safe for programmatic handling; `error.message`
never contains a raw Zoho error body or stack trace. Since `/api/reports/*`
no longer calls Zoho, `zoho_*` error codes can now only originate from the
sync engine's own background tasks / admin API, never from a Power BI request.

## Admin sync-control API

`/api/admin/sync/*` (see `docs/sync_engine_guide.md`) is authenticated by a
**separate** `X-Admin-API-Key` header, checked against `ADMIN_API_KEYS` — a
distinct key set from `REPORTING_API_KEYS`/`X-API-Key`. A leaked Power BI key
can read data but can never trigger, pause, resume, or retry a sync; an admin
key can control syncs but is rejected by `/api/reports/*`.

## Extensibility

Adding a new CRM/analytics provider (e.g. Salesforce):

1. Implement `integrations/salesforce/oauth.py` against
   `integrations/base/oauth_engine.AbstractOAuthEngine`.
2. Implement `integrations/salesforce/client.py` against
   `integrations/base/client_base.BaseAPIClient`.
3. Add normalization functions under a new `reports/dto/` module.
4. Add warehouse tables (or a `source_system` discriminator on existing ones)
   and a `sync_engine.services.module_registry` entry per module.

`reports/views.py`, `core/`, and `monitoring/` require no changes.
