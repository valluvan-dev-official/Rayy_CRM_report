from dataclasses import dataclass


@dataclass(frozen=True)
class UserDTO:
    id: str
    name: str
    email: str | None
    role: str | None
    status: str | None


def normalize_user(raw: dict) -> UserDTO:
    role = raw.get("role")
    return UserDTO(
        id=str(raw.get("id")),
        name=raw.get("full_name") or "",
        email=raw.get("email"),
        role=role.get("name") if isinstance(role, dict) else role,
        status=raw.get("status"),
    )
