import contextvars
import uuid

_correlation_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "correlation_id", default="-"
)

CORRELATION_ID_HEADER = "X-Correlation-ID"


def get_correlation_id() -> str:
    return _correlation_id_var.get()


class CorrelationIdMiddleware:
    """
    Assigns a correlation ID to every incoming request (reusing one supplied by
    the caller if present), stores it in a context variable so it can be picked
    up by structured logging and propagated to outbound Zoho API calls, and
    echoes it back on the response.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        correlation_id = request.headers.get(CORRELATION_ID_HEADER) or str(uuid.uuid4())
        token = _correlation_id_var.set(correlation_id)
        request.correlation_id = correlation_id
        try:
            response = self.get_response(request)
        finally:
            _correlation_id_var.reset(token)
        response[CORRELATION_ID_HEADER] = correlation_id
        return response
