from datetime import date, datetime
from decimal import Decimal

from django.conf import settings

from reports.repositories.cache_repository import CacheRepository, build_key
from warehouse.models import (
    CrmAccount,
    CrmContact,
    CrmDeal,
    CrmInvoice,
    CrmLead,
    CrmProduct,
    CrmTask,
    CrmUser,
)

# Warehouse column names that differ from the DTO/serializer field names Power
# BI already consumes — applied uniformly after the `.values()` query so every
# module's output keeps its pre-warehouse shape without per-module special-casing.
_RENAME_MAP = {
    "zoho_id": "id",
    "owner_name": "owner",
    "source_created_at": "created_at",
    "source_modified_at": "updated_at",
}

# Audit/bookkeeping columns present on every warehouse table (SyncedRecordBase)
# that every module's report should expose. Deliberately excludes the model's
# own `created_at`/`updated_at` (local "row synced into Postgres" bookkeeping)
# since those names collide with the already-contracted `created_at`/
# `updated_at` output fields (mapped from `source_created_at`/
# `source_modified_at`, i.e. Zoho's own timestamps, via _RENAME_MAP below) —
# adding them would silently overwrite the existing Zoho-timestamp values
# under the same output key. `synced_at` (distinctly named, no collision)
# already covers "when did the sync engine last touch this row". Also
# excludes `search_vector` (a Postgres tsvector, not meaningfully JSON output).
_COMMON_AUDIT_COLUMNS = ["is_deleted", "deleted_at", "source_system", "version", "synced_at", "raw_payload"]

# Each entry: module_key -> (warehouse_model, columns_to_select, cache_ttl_setting).
# `columns_to_select` are warehouse column names (pre-rename) chosen to match
# each module's existing DTO/serializer field set, plus every other stored
# column on the model (all business fields + shared audit columns).
_MODULE_REGISTRY = {
    "leads": (
        CrmLead,
        ["zoho_id", "name", "email", "phone", "company", "owner_id", "owner_name", "status",
         "source_created_at", "source_modified_at", *_COMMON_AUDIT_COLUMNS],
        "CACHE_TTL_RECORDS",
    ),
    "contacts": (
        CrmContact,
        ["zoho_id", "name", "email", "phone", "account_id", "account_name", "owner_id", "owner_name",
         "source_created_at", "source_modified_at", *_COMMON_AUDIT_COLUMNS],
        "CACHE_TTL_RECORDS",
    ),
    "deals": (
        CrmDeal,
        ["zoho_id", "name", "amount", "stage", "closing_date", "account_id", "account_name", "owner_id", "owner_name",
         "source_created_at", "source_modified_at", *_COMMON_AUDIT_COLUMNS],
        "CACHE_TTL_RECORDS",
    ),
    "accounts": (
        CrmAccount,
        ["zoho_id", "name", "industry", "phone", "website", "owner_id", "owner_name",
         "source_created_at", "source_modified_at", *_COMMON_AUDIT_COLUMNS],
        "CACHE_TTL_RECORDS",
    ),
    "users": (
        CrmUser,
        ["zoho_id", "name", "email", "role", "status", *_COMMON_AUDIT_COLUMNS],
        "CACHE_TTL_USERS",
    ),
    "products": (
        CrmProduct,
        ["zoho_id", "name", "category", "price", "owner_id", "owner_name",
         "source_created_at", "source_modified_at", *_COMMON_AUDIT_COLUMNS],
        "CACHE_TTL_RECORDS",
    ),
    "tasks": (
        CrmTask,
        ["zoho_id", "subject", "status", "due_date", "priority", "owner_id", "owner_name",
         "source_created_at", "source_modified_at", *_COMMON_AUDIT_COLUMNS],
        "CACHE_TTL_RECORDS",
    ),
    "invoices": (
        CrmInvoice,
        ["zoho_id", "subject", "amount", "status", "account_id", "account_name", "owner_id", "owner_name",
         "source_created_at", "source_modified_at", *_COMMON_AUDIT_COLUMNS],
        "CACHE_TTL_RECORDS",
    ),
}


def _serialize_value(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


class ReportService:
    """
    Orchestrates the warehouse-query -> cache flow shared by every
    /api/reports/* module endpoint. Views call exactly one method here and
    never touch the warehouse models, cache, or Zoho directly.

    This never calls Zoho: it only reads from the local PostgreSQL warehouse
    (kept fresh by sync_engine's background sync), so /api/reports/* stays
    available even if Zoho itself is down or rate-limited. A thin Redis layer
    still sits in front of the warehouse query — `cached=True` now means
    "served from Redis", `cached=False` means "fresh Postgres query", but both
    are always Zoho-independent.
    """

    def __init__(self, cache_repo: CacheRepository | None = None):
        self._cache = cache_repo or CacheRepository()

    def get_module(self, module_key: str) -> tuple[list[dict], bool]:
        model, columns, ttl_setting_name = _MODULE_REGISTRY[module_key]
        cache_key = build_key("module", module_key)
        ttl = getattr(settings, ttl_setting_name)

        def _query_warehouse() -> list[dict]:
            rows = model.objects.filter(is_deleted=False).values(*columns)
            return [
                {_RENAME_MAP.get(key, key): _serialize_value(value) for key, value in row.items()}
                for row in rows
            ]

        records, was_cached = self._cache.get_or_set(cache_key, ttl, _query_warehouse)
        return records, was_cached

    def get_leads(self):
        return self.get_module("leads")

    def get_contacts(self):
        return self.get_module("contacts")

    def get_deals(self):
        return self.get_module("deals")

    def get_accounts(self):
        return self.get_module("accounts")

    def get_users(self):
        return self.get_module("users")

    def get_products(self):
        return self.get_module("products")

    def get_tasks(self):
        return self.get_module("tasks")

    def get_invoices(self):
        return self.get_module("invoices")
