def lookup_name(raw: dict, field: str) -> str | None:
    """
    Zoho represents relationship fields (Owner, Account_Name, ...) as a nested
    object like {"id": "123", "name": "Jane Doe"}. This safely pulls the
    display name regardless of whether the field is present, null, or a bare
    string (some modules return plain strings for a few fields).
    """
    value = raw.get(field)
    if isinstance(value, dict):
        return value.get("name")
    if isinstance(value, str):
        return value
    return None


def lookup_id(raw: dict, field: str) -> str | None:
    value = raw.get(field)
    if isinstance(value, dict):
        return value.get("id")
    return None
