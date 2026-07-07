import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from integrations.zoho.exceptions import (
    ZohoAPIError,
    ZohoInvalidClientError,
    ZohoInvalidGrantError,
    ZohoReauthRequiredError,
)

logger = logging.getLogger("reporting_service")


class ReportingServiceError(Exception):
    """Base class for domain errors raised by services/repositories in this project."""

    error_code = "reporting_service_error"
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def _error_response(error_code: str, message: str, http_status: int) -> Response:
    return Response(
        {"error": {"code": error_code, "message": message}},
        status=http_status,
    )


def reporting_exception_handler(exc, context):
    """
    Central DRF exception handler. Ensures no raw upstream (Zoho) error body or
    stack trace ever reaches the API consumer — everything is translated into a
    stable, documented error envelope.
    """
    # Zoho / integration-layer errors first, since they carry the most context.
    if isinstance(exc, ZohoReauthRequiredError):
        logger.critical("zoho_reauth_required", extra={"detail": str(exc)})
        return _error_response(
            "zoho_reauth_required",
            "Zoho authorization has expired and must be re-established by an administrator.",
            status.HTTP_502_BAD_GATEWAY,
        )

    if isinstance(exc, ZohoInvalidClientError):
        logger.critical("zoho_invalid_client", extra={"detail": str(exc)})
        return _error_response(
            "zoho_invalid_client",
            "Zoho client credentials are invalid. Contact an administrator.",
            status.HTTP_502_BAD_GATEWAY,
        )

    if isinstance(exc, ZohoInvalidGrantError):
        logger.critical("zoho_invalid_grant", extra={"detail": str(exc)})
        return _error_response(
            "zoho_invalid_grant",
            "Zoho refresh token is invalid or revoked. Re-authorization required.",
            status.HTTP_502_BAD_GATEWAY,
        )

    if isinstance(exc, ZohoAPIError):
        logger.error("zoho_api_error", extra={"detail": str(exc)})
        return _error_response(
            "zoho_api_error",
            "Upstream Zoho CRM API request failed.",
            status.HTTP_502_BAD_GATEWAY,
        )

    if isinstance(exc, ReportingServiceError):
        logger.error(exc.error_code, extra={"detail": exc.message})
        return _error_response(exc.error_code, exc.message, exc.status_code)

    # Fall back to DRF's default handling for standard DRF/Django exceptions.
    response = exception_handler(exc, context)
    if response is not None:
        response.data = {
            "error": {
                "code": "request_error",
                "message": response.data,
            }
        }
        return response

    # Unhandled exception — log full detail internally, return a generic message.
    logger.exception("unhandled_exception")
    return _error_response(
        "internal_error",
        "An unexpected error occurred.",
        status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
