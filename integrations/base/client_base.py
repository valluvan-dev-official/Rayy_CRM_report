import abc
import logging
import time
from typing import Any, Iterator

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

logger = logging.getLogger("reporting_service")

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def _is_retryable(exc: Exception) -> bool:
    if isinstance(exc, httpx.TransportError):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in RETRYABLE_STATUS_CODES
    return False


_default_wait = wait_exponential(multiplier=0.5, min=0.5, max=8)


def _wait_respecting_retry_after(retry_state):
    """
    Rate-limit-aware wait strategy: if the failed attempt's response carried a
    `Retry-After` header (Zoho sends this on 429s), honor it exactly instead
    of guessing via exponential backoff. Falls back to the standard backoff
    for transport errors or responses without the header.
    """
    exc = retry_state.outcome.exception() if retry_state.outcome else None
    if isinstance(exc, httpx.HTTPStatusError):
        retry_after = exc.response.headers.get("Retry-After")
        if retry_after:
            try:
                return float(retry_after)
            except ValueError:
                pass
    return _default_wait(retry_state)


class BaseAPIClient(abc.ABC):
    """
    Reusable HTTP client base providing automatic retries with exponential
    backoff, structured request logging, and a generic cursor-style pagination
    helper. Provider clients (ZohoCRMClient, future SalesforceClient, ...)
    subclass this and only implement `base_url` and `auth_headers`.
    """

    timeout_seconds: float = 30.0
    max_attempts: int = 4

    def __init__(self):
        self._http = httpx.Client(timeout=self.timeout_seconds)

    @property
    @abc.abstractmethod
    def base_url(self) -> str:
        raise NotImplementedError

    @abc.abstractmethod
    def auth_headers(self) -> dict:
        """Headers carrying a valid access token, sourced from the OAuth engine."""
        raise NotImplementedError

    def _request(self, method: str, path: str, *, params: dict | None = None, json: dict | None = None) -> httpx.Response:
        url = f"{self.base_url}{path}"

        @retry(
            reraise=True,
            stop=stop_after_attempt(self.max_attempts),
            wait=_wait_respecting_retry_after,
            retry=retry_if_exception(_is_retryable),
        )
        def _do_request() -> httpx.Response:
            start = time.monotonic()
            response = self._http.request(
                method, url, params=params, json=json, headers=self.auth_headers()
            )
            latency_ms = round((time.monotonic() - start) * 1000, 2)
            logger.info(
                "external_api_call",
                extra={
                    "provider": getattr(self, "provider_name", "unknown"),
                    "method": method,
                    "path": path,
                    "status_code": response.status_code,
                    "latency_ms": latency_ms,
                },
            )
            if response.is_error:
                logger.error(
                    "external_api_error_response",
                    extra={
                        "provider": getattr(self, "provider_name", "unknown"),
                        "method": method,
                        "path": path,
                        "status_code": response.status_code,
                        "response_text": response.text,
                        "response_headers": dict(response.headers),
                    },
                )
            response.raise_for_status()
            return response

        return _do_request()

    def get(self, path: str, *, params: dict | None = None) -> httpx.Response:
        return self._request("GET", path, params=params)

    def paginate(
        self,
        path: str,
        *,
        params: dict | None = None,
        page_param: str = "page",
        page_size_param: str = "per_page",
        page_size: int = 200,
        has_more_fn=None,
        extract_records_fn=None,
    ) -> Iterator[Any]:
        """
        Generic page-number-based pagination. `has_more_fn(payload) -> bool` and
        `extract_records_fn(payload) -> list` let each provider define its own
        response shape without duplicating the loop/backoff logic.
        """
        page = 1
        params = dict(params or {})
        while True:
            params[page_param] = page
            params[page_size_param] = page_size
            response = self.get(path, params=params)
            payload = response.json()
            records = extract_records_fn(payload) if extract_records_fn else payload
            for record in records:
                yield record
            if not records or not (has_more_fn(payload) if has_more_fn else False):
                break
            page += 1

    def close(self):
        self._http.close()
