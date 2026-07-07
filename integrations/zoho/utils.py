from datetime import datetime


def format_criteria_timestamp(value: datetime) -> str:
    """
    Formats a timezone-aware datetime the way Zoho's Search API criteria
    expects: `2026-06-01T10:15:00+05:30` (seconds precision, colon in the
    UTC offset). Used to build `(Modified_Time:greater_than:<...>)` criteria.
    """
    return value.isoformat(timespec="seconds")


def parse_zoho_datetime(value: str | None) -> datetime | None:
    """
    Parses a Zoho ISO-8601 timestamp (e.g. Created_Time/Modified_Time/
    deleted_time) into a timezone-aware datetime. Returns None for missing/
    unparseable values rather than raising, since this is used opportunistically
    across sync/normalize code paths on data Zoho itself produced.
    """
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None
