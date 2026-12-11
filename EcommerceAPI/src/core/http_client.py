"""Requests implementation of the synchronous transport contract."""

import logging
import time
from datetime import datetime, timezone
from random import uniform
from urllib.parse import urlsplit

import requests

from EcommerceAPI.src.auth.base_auth import AuthStrategy
from .http_response import HttpResponse
from .request_context import RequestContext
from .retry import RetryPolicy

log = logging.getLogger(__name__)


class _PreparedAuth(requests.auth.AuthBase):
    """Bridge a library-neutral strategy to Requests after URL and body preparation."""

    def __init__(self, strategy: AuthStrategy):
        self.strategy = strategy

    def __call__(self, request):
        # Requests has now encoded the query and body. Signing the logical
        # RequestContext earlier could authenticate a different URL.
        request.headers["Authorization"] = self.strategy.authorization(
            request.method, request.url, request.headers, request.body
        )
        return request


class HttpClient:
    """Synchronous Requests adapter with one owned session for connection reuse.
    The timeout pair applies to connect and read on each attempt. Scope each
    instance to its caller or worker and release the pool with close().
    """

    def __init__(self, timeout: tuple[int, int] = (5, 30)):
        self.timeout = timeout
        self.session = requests.Session()
        self._closed = False

    def close(self) -> None:
        """Close the pooled session once. Subsequent requests raise RuntimeError."""
        if not self._closed:
            self._closed = True
            self.session.close()

    def request(
        self, method: str, url: str, *, headers=None, params=None, json=None, auth=None
    ) -> requests.Response:
        """Legacy single-attempt Requests entry point. The caller owns the response."""
        if self._closed:
            raise RuntimeError("HTTP transport is closed")
        return self.session.request(
            method,
            url,
            headers=headers,
            params=params,
            json=json,
            auth=auth,
            timeout=self.timeout,
        )

    def send_raw(
        self, request: RequestContext, auth: AuthStrategy | None, policy: RetryPolicy
    ) -> tuple[requests.Response, float]:
        """Send through the pooled session and return (native response, elapsed seconds).
        Each attempt prepares and signs its own request. Close intermediate responses
        before waiting; the caller owns the final response. A terminal network error
        retains its Requests exception class with a sanitized message.
        """
        if self._closed:
            raise RuntimeError("HTTP transport is closed")
        start = time.perf_counter()
        method = request.method.upper()
        route = urlsplit(request.url).path
        url = request.url_with_params()
        adapter = _PreparedAuth(auth) if auth is not None else None
        for attempt in range(1, policy.max_attempts + 1):
            response = None
            try:
                response = self.request(
                    method,
                    url,
                    headers=request.headers,
                    json=request.json,
                    auth=adapter,
                )
                if response is None:
                    raise RuntimeError("HTTP sender returned no response")
            except requests.RequestException as exc:
                # Preserve the specific Requests exception class for synchronous callers.
                # Native messages can contain complete URLs or header values.
                error = exc
                error.args = (f"{method} failed ({type(exc).__name__})",)
            elapsed = time.perf_counter() - start
            status = response.status_code if response is not None else None
            delay = policy.delay(
                method,
                attempt,
                status,
                response.headers if response is not None else {},
                elapsed=elapsed,
                jitter=uniform(0, 1),
                now=datetime.now(timezone.utc),
            )
            if delay is None:
                if response is not None:
                    return response, elapsed
                log.error(
                    "%s %s failed after %d attempt(s)",
                    method,
                    route,
                    attempt,
                    extra={
                        "event": "request.exception",
                        "method": method,
                        "endpoint": route,
                    },
                )
                raise error from None
            if response is not None:
                response.close()
            log.warning(
                "Retry %s %s after %.2fs (attempt %d, status %s)",
                method,
                route,
                delay,
                attempt,
                status,
                extra={"event": "request.retry", "method": method, "endpoint": route},
            )
            time.sleep(delay)
        raise AssertionError("Retry policy exceeded the maximum attempt count")

    def send(
        self, request: RequestContext, auth: AuthStrategy | None, policy: RetryPolicy
    ) -> HttpResponse:
        """Buffer the final response and release the native response before returning.
        HTTP error statuses are valid test results and receive the same treatment.
        """
        response, elapsed = self.send_raw(request, auth, policy)
        with response:
            return HttpResponse.from_buffered(response, elapsed)
