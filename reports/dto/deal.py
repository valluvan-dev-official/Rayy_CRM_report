from dataclasses import dataclass

from reports.dto._util import lookup_name


@dataclass(frozen=True)
class DealDTO:
    id: str
    name: str
    amount: float | None
    stage: str | None
    closing_date: str | None
    account_name: str | None
    owner: str | None
    created_at: str | None
    updated_at: str | None


def normalize_deal(raw: dict) -> DealDTO:
    return DealDTO(
        id=str(raw.get("id")),
        name=raw.get("Deal_Name") or "",
        amount=raw.get("Amount"),
        stage=raw.get("Stage"),
        closing_date=raw.get("Closing_Date"),
        account_name=lookup_name(raw, "Account_Name"),
        owner=lookup_name(raw, "Owner"),
        created_at=raw.get("Created_Time"),
        updated_at=raw.get("Modified_Time"),
    )
