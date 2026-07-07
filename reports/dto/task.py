from dataclasses import dataclass

from reports.dto._util import lookup_name


@dataclass(frozen=True)
class TaskDTO:
    id: str
    subject: str
    status: str | None
    due_date: str | None
    priority: str | None
    owner: str | None
    created_at: str | None
    updated_at: str | None


def normalize_task(raw: dict) -> TaskDTO:
    return TaskDTO(
        id=str(raw.get("id")),
        subject=raw.get("Subject") or "",
        status=raw.get("Status"),
        due_date=raw.get("Due_Date"),
        priority=raw.get("Priority"),
        owner=lookup_name(raw, "Owner"),
        created_at=raw.get("Created_Time"),
        updated_at=raw.get("Modified_Time"),
    )
