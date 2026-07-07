import logging
from datetime import datetime
from typing import Iterator

import httpx
from django.conf import settings
from django.core.cache import cache

from integrations.base.client_base import BaseAPIClient
from integrations.zoho import config
from integrations.zoho.exceptions import ZohoAPIError, ZohoInvalidGrantError
from integrations.zoho.oauth import ZohoOAuthEngine
from integrations.zoho.utils import format_criteria_timestamp

logger = logging.getLogger("reporting_service")

_STANDARD_MODULES = {
    "leads": "Leads",
    "contacts": "Contacts",
    "deals": "Deals",
    "accounts": "Accounts",
    "users": "users",  # Zoho's Users API is a distinct top-level resource, not a module
    "products": "Products",
    "tasks": "Tasks",
    "invoices": "Invoices",
    "activities": "Activities",
}

# Zoho's List/Search Records APIs reject the `fields` query parameter with
# `LIMIT_EXCEEDED` if it names more than 50 fields.
_MAX_FIELDS_PARAM = 50

# Created_Time/Modified_Time are implicit system fields Zoho does NOT list in
# its /settings/fields module metadata, so the metadata-driven field list
# built by _resolve_field_names() never contains them on its own — and Zoho's
# List/Search Records APIs only return fields explicitly named in `fields=`.
# Without requesting these explicitly, Zoho's response omits them entirely,
# which is why source_created_at/source_modified_at end up NULL in the
# warehouse. They're prepended so they're always requested, ahead of the
# 50-field cap.
_MANDATORY_FIELDS = ["id", "Created_Time", "Modified_Time"]


class ZohoCRMClient(BaseAPIClient):
    """
    Thin, reusable client over the Zoho CRM REST API. All HTTP concerns
    (retries, backoff, pagination, logging, auth header injection) live in
    BaseAPIClient / this class — callers (services) only ever call the
    semantic get_* methods below and receive plain lists of raw Zoho record
    dicts, which the reports/dto layer then normalizes.
    """

    provider_name = "zoho"

    def __init__(self, oauth_engine: ZohoOAuthEngine | None = None):
        super().__init__()
        self._oauth_engine = oauth_engine or ZohoOAuthEngine()

    @property
    def base_url(self) -> str:
        return config.get_api_base_url()

    def auth_headers(self) -> dict:
        token = self._oauth_engine.get_valid_access_token()
        return {"Authorization": f"Zoho-oauthtoken {token}"}

    def _get(self, path: str, *, params: dict | None = None) -> httpx.Response:
        try:
            return self.get(path, params=params)
        except httpx.HTTPStatusError as exc:
            self._raise_for_status(exc)

    def _raise_for_status(self, exc: httpx.HTTPStatusError):
        status_code = exc.response.status_code
        try:
            body = exc.response.json()
        except ValueError:
            body = {}

        code = body.get("code")
        if status_code == 401 and code in ("INVALID_TOKEN", "AUTHENTICATION_FAILURE"):
            raise ZohoInvalidGrantError(
                "Zoho rejected the access token; a token refresh is required."
            ) from exc

        raise ZohoAPIError(
            f"Zoho CRM API request failed with status {status_code}: {code or body}"
        ) from exc

    def _fetch_module_records(self, module_key: str, *, params: dict | None = None) -> list[dict]:
        module_path = _STANDARD_MODULES[module_key]
        path = f"/{module_path}" if module_key != "users" else "/users"
        base_params = {"page": 1}
        if module_key != "users":
            base_params["fields"] = self._resolve_field_names(module_path)
        if params:
            base_params.update(params)

        records: list[dict] = []
        try:
            for record in self.paginate(
                path,
                params=base_params,
                page_param="page",
                page_size_param="per_page",
                page_size=200,
                extract_records_fn=lambda payload: payload.get("data") or payload.get("users") or [],
                has_more_fn=lambda payload: bool(
                    (payload.get("info") or {}).get("more_records", False)
                ),
            ):
                records.append(record)
        except httpx.HTTPStatusError as exc:
            self._raise_for_status(exc)
        return records

    # --- Semantic, reusable module accessors -----------------------------

    def get_leads(self) -> list[dict]:
        return self._fetch_module_records("leads")

    def get_contacts(self) -> list[dict]:
        return self._fetch_module_records("contacts")

    def get_deals(self) -> list[dict]:
        return self._fetch_module_records("deals")

    def get_accounts(self) -> list[dict]:
        return self._fetch_module_records("accounts")

    def get_users(self) -> list[dict]:
        return self._fetch_module_records("users")

    def get_products(self) -> list[dict]:
        return self._fetch_module_records("products")

    def get_tasks(self) -> list[dict]:
        return self._fetch_module_records("tasks")

    def get_invoices(self) -> list[dict]:
        return self._fetch_module_records("invoices")

    def get_activities(self) -> list[dict]:
        return self._fetch_module_records("activities")

    def get_modules(self) -> list[dict]:
        response = self._get("/settings/modules")
        return response.json().get("modules", [])

    def get_fields(self, module_api_name: str) -> list[dict]:
        response = self._get("/settings/fields", params={"module": module_api_name})
        return response.json().get("fields", [])

    def _resolve_field_names(self, module_path: str) -> str:
        """
        Resolves the comma-separated field API names Zoho's List/Search
        Records APIs require via the `fields` query parameter — every plain
        CRM module needs one (Zoho returns `REQUIRED_PARAM_MISSING` without
        it), and this is metadata-driven rather than hardcoded per module:

          1. Redis, if a prior call in this or another process already
             resolved and cached it.
          2. `warehouse.CrmModule` (already synced by
             `tasks.warehouse_sync_tasks.run_metadata_sync`), if a row exists
             for this module — reuses metadata the sync engine already
             persisted rather than re-fetching it.
          3. Otherwise, a live call to `self.get_fields(module_path)`, whose
             result is then cached so subsequent calls (including from other
             modules' first sync) don't repeat the round trip.

        `warehouse` is imported lazily inside this method — not at module
        level — so `integrations/` (the bottom of the layering: OAuth/HTTP
        primitives only) doesn't gain a hard dependency on the warehouse app;
        this mirrors the same lazy-import discipline
        `integrations/zoho/oauth.py` already uses for `accounts_app.models`.
        """
        cache_key = f"zoho:fields:{module_path}"
        cached_fields = cache.get(cache_key)
        if cached_fields:
            return cached_fields

        from warehouse.models import CrmModule

        module_meta = CrmModule.objects.filter(module_name=module_path).first()
        if module_meta and module_meta.fields:
            field_names = [
                field["api_name"]
                for field in module_meta.fields
                if isinstance(field, dict) and field.get("api_name")
            ]
        else:
            field_names = [field["api_name"] for field in self.get_fields(module_path) if field.get("api_name")]

        if not field_names:
            raise ZohoAPIError(
                f"No field metadata available for module '{module_path}'; "
                "run metadata sync (tasks.warehouse_sync_tasks.run_metadata_sync) first."
            )

        # Mandatory fields go first (deduplicated against the metadata-driven
        # list, in case one of them ever does appear there), then remaining
        # slots are filled dynamically from metadata up to the 50-field cap.
        field_names = list(dict.fromkeys(_MANDATORY_FIELDS + field_names))

        if len(field_names) > _MAX_FIELDS_PARAM:
            logger.warning(
                "zoho_fields_param_truncated",
                extra={
                    "module_name": module_path,
                    "available_field_count": len(field_names),
                    "truncated_to": _MAX_FIELDS_PARAM,
                },
            )
            field_names = field_names[:_MAX_FIELDS_PARAM]

        fields_param = ",".join(field_names)
        cache.set(cache_key, fields_param, timeout=settings.CACHE_TTL_METADATA)
        return fields_param

    # --- Incremental sync support ------------------------------------------
    #
    # Zoho's Search/Deleted-Records APIs both return HTTP 204 (empty body,
    # not JSON) when zero records match — the common case for a narrow
    # incremental window — so these use a dedicated loop rather than the
    # generic `paginate()` helper, which assumes every page has a JSON body.

    def get_modified_records(self, module_key: str, since: datetime) -> list[dict]:
        """
        Fetches records modified after `since` via Zoho's Search API
        (`criteria=(Modified_Time:greater_than:...)`), for use by incremental
        sync. Not supported for the "users" module — Zoho's Users API has no
        search/criteria endpoint; use get_users() for a full refresh instead.
        """
        if module_key == "users":
            raise ValueError("Zoho Users API has no modified-time search; use get_users().")

        module_path = _STANDARD_MODULES[module_key]
        criteria = f"(Modified_Time:greater_than:{format_criteria_timestamp(since)})"
        fields = self._resolve_field_names(module_path)
        return self._paginate_search_style(f"/{module_path}/search", {"criteria": criteria, "fields": fields})

    def get_deleted_record_ids(self, module_key: str) -> list[dict]:
        """
        Fetches recycle-bin/deleted record stubs (`{"id", "display_name",
        "type", "deleted_time"}`) via Zoho's dedicated Deleted Records API,
        used by soft-delete sync. Not supported for "users".
        """
        if module_key == "users":
            raise ValueError("Zoho Users API has no deleted-records endpoint.")

        module_path = _STANDARD_MODULES[module_key]
        return self._paginate_search_style(f"/{module_path}/deleted", {"type": "all"})

    def iter_module_pages(self, module_key: str, *, start_page: int = 1) -> Iterator[tuple[int, list[dict]]]:
        """
        Yields `(page_number, records)` for a full-sync pass over a module,
        starting at `start_page`. Used by the sync engine so a crashed full
        sync can resume from the last completed page instead of re-fetching
        everything from page 1.

        Zoho's Get Records API only allows `page`/`per_page`-based access to
        the first 2,000 records; beyond that it requires switching to
        `page_token`-based pagination (the `next_page_token` from the
        previous response), which extends reach to 100,000 records —
        `page` and `page_token` cannot be sent in the same request
        (https://www.zoho.com/crm/developer/docs/api/v8/get-records.html).
        This method uses `page`/`per_page` under the 2,000-record boundary
        and transparently switches to `page_token` once Zoho's response
        supplies one, continuing until `more_records` is false.

        Resume note: `page_token` is only obtainable sequentially from the
        prior response, so it isn't (and can't be, without a schema change)
        persisted in `SyncCheckpoint.last_page_processed`. If a crash
        happened after crossing into token-based pagination, resuming
        restarts the Zoho-side fetch from page 1 rather than the exact
        token position. This is safe: ingestion is an idempotent zoho_id
        upsert (see SyncService._ingest_records), so re-fetching
        already-ingested records is a correctness no-op.
        """
        module_path = _STANDARD_MODULES[module_key]
        path = f"/{module_path}" if module_key != "users" else "/users"
        per_page = 200
        base_params = {"per_page": per_page}
        if module_key != "users":
            base_params["fields"] = self._resolve_field_names(module_path)

        max_page_based_page = 2000 // per_page  # Zoho's page/per_page boundary (10 pages @ 200/page)
        page = start_page if start_page <= max_page_based_page else 1
        page_token: str | None = None
        using_token_mode = False

        try:
            while True:
                params = dict(base_params)
                if using_token_mode:
                    params["page_token"] = page_token
                else:
                    params["page"] = page

                response = self.get(path, params=params)
                if response.status_code == 204:
                    break
                payload = response.json()
                records = payload.get("data") or payload.get("users") or []
                if not records:
                    break

                yield page, records

                info = payload.get("info") or {}
                if not info.get("more_records", False):
                    break

                next_token = info.get("next_page_token")
                if next_token:
                    if not using_token_mode:
                        logger.info(
                            "zoho_pagination_switched_to_token",
                            extra={"module_name": module_path, "page": page},
                        )
                    using_token_mode = True
                    page_token = next_token
                page += 1
        except httpx.HTTPStatusError as exc:
            self._raise_for_status(exc)

    def _paginate_search_style(self, path: str, extra_params: dict) -> list[dict]:
        records: list[dict] = []
        page = 1
        try:
            while True:
                params = {**extra_params, "page": page, "per_page": 200}
                response = self.get(path, params=params)
                if response.status_code == 204:
                    break
                payload = response.json()
                page_records = payload.get("data") or []
                records.extend(page_records)
                if not page_records or not (payload.get("info") or {}).get("more_records", False):
                    break
                page += 1
        except httpx.HTTPStatusError as exc:
            self._raise_for_status(exc)
        return records
