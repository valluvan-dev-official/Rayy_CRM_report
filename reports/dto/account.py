from dataclasses import dataclass

from reports.dto._util import lookup_name


@dataclass(frozen=True)
class AccountDTO:
    id: str
    name: str
    industry: str | None
    phone: str | None
    website: str | None
    owner: str | None
    created_at: str | None
    updated_at: str | None


def normalize_account(raw: dict) -> AccountDTO:
    return AccountDTO(
        id=str(raw.get("id")),
        name=raw.get("Account_Name") or "",
        industry=raw.get("Industry"),
        phone=raw.get("Phone"),
        website=raw.get("Website"),
        owner=lookup_name(raw, "Owner"),
        created_at=raw.get("Created_Time"),
        updated_at=raw.get("Modified_Time"),
    )
