from datetime import datetime, timezone

from rest_framework.response import Response


def envelope(data, *, cached: bool, count: int | None = None, extra_meta: dict | None = None) -> Response:
    """Standard success envelope used by every /api/reports/* endpoint."""
    meta = {
        "count": count if count is not None else (len(data) if isinstance(data, list) else 1),
        "cached": cached,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    if extra_meta:
        meta.update(extra_meta)
    return Response({"data": data, "meta": meta})
