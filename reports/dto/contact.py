from dataclasses import dataclass

from reports.dto._util import lookup_name


@dataclass(frozen=True)
class ContactDTO:
    id: str
    name: str
    email: str | None
    phone: str | None
    account_name: str | None
    owner: str | None
    created_at: str | None
    updated_at: str | None


def normalize_contact(raw: dict) -> ContactDTO:
    first_name = raw.get("First_Name") or ""
    last_name = raw.get("Last_Name") or ""
    full_name = f"{first_name} {last_name}".strip() or raw.get("Full_Name") or ""
    return ContactDTO(
        id=str(raw.get("id")),
        name=full_name,
        email=raw.get("Email"),
        phone=raw.get("Phone") or raw.get("Mobile"),
        account_name=lookup_name(raw, "Account_Name"),
        owner=lookup_name(raw, "Owner"),
        created_at=raw.get("Created_Time"),
        updated_at=raw.get("Modified_Time"),
    )
