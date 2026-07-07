from dataclasses import dataclass

from reports.dto._util import lookup_name


@dataclass(frozen=True)
class InvoiceDTO:
    id: str
    subject: str
    amount: float | None
    status: str | None
    account_name: str | None
    owner: str | None
    created_at: str | None
    updated_at: str | None


def normalize_invoice(raw: dict) -> InvoiceDTO:
    return InvoiceDTO(
        id=str(raw.get("id")),
        subject=raw.get("Subject") or "",
        amount=raw.get("Grand_Total"),
        status=raw.get("Status"),
        account_name=lookup_name(raw, "Account_Name"),
        owner=lookup_name(raw, "Owner"),
        created_at=raw.get("Created_Time"),
        updated_at=raw.get("Modified_Time"),
    )
