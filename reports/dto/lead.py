from dataclasses import dataclass

from reports.dto._util import lookup_name


@dataclass(frozen=True)
class LeadDTO:
    id: str
    name: str
    email: str | None
    phone: str | None
    company: str | None
    owner: str | None
    status: str | None
    created_at: str | None
    updated_at: str | None


def normalize_lead(raw: dict) -> LeadDTO:
    first_name = raw.get("First_Name") or ""
    last_name = raw.get("Last_Name") or ""
    full_name = f"{first_name} {last_name}".strip() or raw.get("Full_Name") or ""
    return LeadDTO(
        id=str(raw.get("id")),
        name=full_name,
        email=raw.get("Email"),
        phone=raw.get("Phone") or raw.get("Mobile"),
        company=raw.get("Company"),
        owner=lookup_name(raw, "Owner"),
        status=raw.get("Lead_Status"),
        # This Zoho org's Leads layout does not expose the standard
        # Created_Time/Modified_Time system fields (confirmed: absent from
        # /settings/fields metadata and never returned by the API even when
        # explicitly requested). The UI shows "Create Date" + "Time" in place
        # of "Created Time" — `Time` carries the full datetime (Create_Date
        # is the same day but date-only, so it's not used here). For
        # "modified", `Change_Log_Time__s` is this org's system change-log
        # timestamp and is always >= `Time` across sampled records, matching
        # expected created/modified ordering.
        created_at=raw.get("Time"),
        updated_at=raw.get("Change_Log_Time__s"),
    )
