import logging

from django.db.models import Count

from sync_engine.services.module_registry import MODULE_REGISTRY
from warehouse.models import CrmAccount, CrmModule, CrmUser

logger = logging.getLogger("reporting_service")

# Modules whose warehouse model has an `email` column worth deduplicating on.
_EMAIL_FIELD_MODULES = {"leads", "contacts", "users"}

_REQUIRED_FIELDS = {
    "leads": ["name"],
    "contacts": ["name"],
    "deals": ["name"],
    "accounts": ["name"],
    "products": ["name"],
    "users": ["name"],
    "tasks": ["subject"],
    "invoices": ["subject"],
    "activities": [],
}

_OWNER_REF_MODULES = {"leads", "contacts", "deals", "accounts", "products", "tasks", "invoices", "activities"}
_ACCOUNT_REF_MODULES = {"contacts", "deals", "invoices"}


def _detect_duplicates(module_key: str, model) -> list[dict]:
    if module_key not in _EMAIL_FIELD_MODULES:
        return []
    duplicates = (
        model.objects.filter(is_deleted=False)
        .exclude(email__isnull=True)
        .exclude(email="")
        .values("email")
        .annotate(count=Count("id"))
        .filter(count__gt=1)
    )
    return [{"email": row["email"], "count": row["count"]} for row in duplicates]


def _detect_nulls(module_key: str, model) -> list[dict]:
    issues = []
    for field in _REQUIRED_FIELDS.get(module_key, []):
        missing = model.objects.filter(is_deleted=False).filter(**{f"{field}__in": ["", None]}).count()
        if missing:
            issues.append({"field": field, "missing_count": missing})
    return issues


def _detect_broken_relationships(module_key: str, model) -> list[dict]:
    issues = []

    if module_key in _OWNER_REF_MODULES:
        owner_ids = set(
            model.objects.filter(is_deleted=False)
            .exclude(owner_id__isnull=True)
            .exclude(owner_id="")
            .values_list("owner_id", flat=True)
            .distinct()
        )
        known_user_ids = set(CrmUser.objects.filter(zoho_id__in=owner_ids).values_list("zoho_id", flat=True))
        broken = owner_ids - known_user_ids
        if broken:
            issues.append({"relation": "owner_id", "broken_count": len(broken), "sample": sorted(broken)[:5]})

    if module_key in _ACCOUNT_REF_MODULES:
        account_ids = set(
            model.objects.filter(is_deleted=False)
            .exclude(account_id__isnull=True)
            .exclude(account_id="")
            .values_list("account_id", flat=True)
            .distinct()
        )
        known_account_ids = set(CrmAccount.objects.filter(zoho_id__in=account_ids).values_list("zoho_id", flat=True))
        broken = account_ids - known_account_ids
        if broken:
            issues.append({"relation": "account_id", "broken_count": len(broken), "sample": sorted(broken)[:5]})

    return issues


def _detect_schema_drift(module_key: str, model) -> list[dict]:
    module_meta = CrmModule.objects.filter(module_name=module_key).first()
    if not module_meta or not module_meta.fields:
        return []

    known_fields = {f.get("api_name") for f in module_meta.fields if isinstance(f, dict)}
    sample = (
        model.objects.filter(is_deleted=False)
        .exclude(raw_payload__isnull=True)
        .order_by("-synced_at")
        .first()
    )
    if not sample or not sample.raw_payload:
        return []

    unknown_keys = set(sample.raw_payload.keys()) - known_fields - {"id"}
    return [{"unknown_fields": sorted(unknown_keys)}] if unknown_keys else []


def run_data_quality_checks(module_key: str | None = None) -> dict:
    """
    Runs duplicate/null/broken-relationship/schema-drift checks across one or
    all warehouse modules. Returns a structured per-module report; issues are
    also logged at WARNING so they surface in the monitoring dashboard.
    """
    module_keys = [module_key] if module_key else list(MODULE_REGISTRY.keys())
    report = {}

    for key in module_keys:
        model = MODULE_REGISTRY[key].warehouse_model
        module_report = {
            "duplicates": _detect_duplicates(key, model),
            "null_violations": _detect_nulls(key, model),
            "broken_relationships": _detect_broken_relationships(key, model),
            "schema_drift": _detect_schema_drift(key, model),
        }
        has_issues = any(module_report.values())
        module_report["has_issues"] = has_issues
        if has_issues:
            logger.warning("data_quality_issue_detected", extra={"module_name": key, "report": module_report})
        report[key] = module_report

    return report
