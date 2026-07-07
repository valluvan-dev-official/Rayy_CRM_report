import json
import logging
import re
from datetime import datetime, timezone

from core.middleware import get_correlation_id

_SENSITIVE_KEY_PATTERN = re.compile(
    r"(secret|token|password|authorization|refresh_token|access_token|client_secret)",
    re.IGNORECASE,
)
_MASK = "***MASKED***"


def _mask_value(key, value):
    if isinstance(value, str) and _SENSITIVE_KEY_PATTERN.search(key):
        return _MASK
    return value


def _mask_dict(data):
    if not isinstance(data, dict):
        return data
    return {k: _mask_value(k, v) if not isinstance(v, dict) else _mask_dict(v) for k, v in data.items()}


class SensitiveDataFilter(logging.Filter):
    """Masks any log record attribute whose key looks like a secret before emission."""

    def filter(self, record: logging.LogRecord) -> bool:
        if hasattr(record, "extra") and isinstance(record.extra, dict):
            record.extra = _mask_dict(record.extra)
        if isinstance(record.msg, str) and _SENSITIVE_KEY_PATTERN.search(record.msg):
            record.msg = _MASK
        return True


class JsonFormatter(logging.Formatter):
    """Structured JSON log formatter carrying a correlation ID for request tracing."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": get_correlation_id(),
        }
        for key, value in record.__dict__.items():
            if key in (
                "args", "msg", "levelname", "levelno", "pathname", "filename",
                "module", "exc_info", "exc_text", "stack_info", "lineno",
                "funcName", "created", "msecs", "relativeCreated", "thread",
                "threadName", "processName", "process", "name",
            ):
                continue
            if key.startswith("_"):
                continue
            payload[key] = _mask_value(key, value)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)
