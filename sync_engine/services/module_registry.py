from typing import Callable, NamedTuple

from reports.dto._util import lookup_id
from reports.dto.account import normalize_account
from reports.dto.activity import normalize_activity
from reports.dto.contact import normalize_contact
from reports.dto.deal import normalize_deal
from reports.dto.invoice import normalize_invoice
from reports.dto.lead import normalize_lead
from reports.dto.product import normalize_product
from reports.dto.task import normalize_task
from reports.dto.user import normalize_user
from warehouse.models import (
    CrmAccount,
    CrmActivity,
    CrmContact,
    CrmDeal,
    CrmInvoice,
    CrmLead,
    CrmProduct,
    CrmTask,
    CrmUser,
)


def _lead_fields(raw: dict, dto) -> dict:
    return {
        "name": dto.name,
        "email": dto.email,
        "phone": dto.phone,
        "company": dto.company,
        "owner_id": lookup_id(raw, "Owner"),
        "owner_name": dto.owner,
        "status": dto.status,
    }


def _contact_fields(raw: dict, dto) -> dict:
    return {
        "name": dto.name,
        "email": dto.email,
        "phone": dto.phone,
        "account_id": lookup_id(raw, "Account_Name"),
        "account_name": dto.account_name,
        "owner_id": lookup_id(raw, "Owner"),
        "owner_name": dto.owner,
    }


def _deal_fields(raw: dict, dto) -> dict:
    return {
        "name": dto.name,
        "amount": dto.amount,
        "stage": dto.stage,
        "closing_date": dto.closing_date,
        "account_id": lookup_id(raw, "Account_Name"),
        "account_name": dto.account_name,
        "owner_id": lookup_id(raw, "Owner"),
        "owner_name": dto.owner,
    }


def _account_fields(raw: dict, dto) -> dict:
    return {
        "name": dto.name,
        "industry": dto.industry,
        "phone": dto.phone,
        "website": dto.website,
        "owner_id": lookup_id(raw, "Owner"),
        "owner_name": dto.owner,
    }


def _product_fields(raw: dict, dto) -> dict:
    return {
        "name": dto.name,
        "category": dto.category,
        "price": dto.price,
        "owner_id": lookup_id(raw, "Owner"),
        "owner_name": dto.owner,
    }


def _user_fields(raw: dict, dto) -> dict:
    return {"name": dto.name, "email": dto.email, "role": dto.role, "status": dto.status}


def _task_fields(raw: dict, dto) -> dict:
    return {
        "subject": dto.subject,
        "status": dto.status,
        "due_date": dto.due_date,
        "priority": dto.priority,
        "owner_id": lookup_id(raw, "Owner"),
        "owner_name": dto.owner,
    }


def _invoice_fields(raw: dict, dto) -> dict:
    return {
        "subject": dto.subject,
        "amount": dto.amount,
        "status": dto.status,
        "account_id": lookup_id(raw, "Account_Name"),
        "account_name": dto.account_name,
        "owner_id": lookup_id(raw, "Owner"),
        "owner_name": dto.owner,
    }


def _activity_fields(raw: dict, dto) -> dict:
    return {
        "subject": dto.subject,
        "activity_type": dto.activity_type,
        "status": dto.status,
        "owner_id": lookup_id(raw, "Owner"),
        "owner_name": dto.owner,
        "related_to_id": lookup_id(raw, "What_Id") or lookup_id(raw, "Related_To"),
        "related_to_name": dto.related_to,
    }


class ModuleSpec(NamedTuple):
    warehouse_model: type
    zoho_fetch_method: str
    normalize_fn: Callable
    build_fields_fn: Callable
    supports_incremental: bool
    search_fields: tuple[str, ...] | None = None


MODULE_REGISTRY: dict[str, ModuleSpec] = {
    "leads": ModuleSpec(CrmLead, "get_leads", normalize_lead, _lead_fields, True, ("name", "email", "company")),
    "contacts": ModuleSpec(CrmContact, "get_contacts", normalize_contact, _contact_fields, True, ("name", "email", "account_name")),
    "deals": ModuleSpec(CrmDeal, "get_deals", normalize_deal, _deal_fields, True, ("name", "account_name")),
    "accounts": ModuleSpec(CrmAccount, "get_accounts", normalize_account, _account_fields, True, ("name", "industry", "website")),
    "products": ModuleSpec(CrmProduct, "get_products", normalize_product, _product_fields, True, None),
    "users": ModuleSpec(CrmUser, "get_users", normalize_user, _user_fields, False, None),
    "tasks": ModuleSpec(CrmTask, "get_tasks", normalize_task, _task_fields, True, None),
    "invoices": ModuleSpec(CrmInvoice, "get_invoices", normalize_invoice, _invoice_fields, True, None),
    "activities": ModuleSpec(CrmActivity, "get_activities", normalize_activity, _activity_fields, True, None),
}
