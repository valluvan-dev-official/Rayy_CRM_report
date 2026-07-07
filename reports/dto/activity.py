from dataclasses import dataclass

from reports.dto._util import lookup_name


@dataclass(frozen=True)
class ActivityDTO:
    id: str
    subject: str
    activity_type: str | None
    status: str | None
    owner: str | None
    related_to: str | None
    created_at: str | None
    updated_at: str | None


def normalize_activity(raw: dict) -> ActivityDTO:
    return ActivityDTO(
        id=str(raw.get("id")),
        subject=raw.get("Subject") or raw.get("Event_Title") or "",
        activity_type=raw.get("Activity_Type") or raw.get("se_module"),
        status=raw.get("Status"),
        owner=lookup_name(raw, "Owner"),
        related_to=lookup_name(raw, "What_Id") or lookup_name(raw, "Related_To"),
        created_at=raw.get("Created_Time"),
        updated_at=raw.get("Modified_Time"),
    )
