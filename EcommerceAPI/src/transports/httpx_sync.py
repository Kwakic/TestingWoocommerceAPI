"""Blocking HTTPX adapter for the buffered synchronous sending contract."""

import logging
import os
import ssl
import time
from datetime import datetime, timezone
from random import uniform

import httpx

from EcommerceAPI.src.auth.base_auth import AuthStrategy
from EcommerceAPI.src.core.http_response import HttpResponse
from EcommerceAPI.src.core.request_context import RequestContext
from EcommerceAPI.src.core.retry import RetryPolicy
from ._httpx_errors import RETRYABLE_ERRORS, request_target

log = logging.getLogger(__name__)


class HttpxSyncTransport:
    """Own one connection pool per client/worker. Close it after dependent teardown.

    timeout contains connect and read seconds. Write uses the read limit and
    pool acquisition uses the connect limit. trust_env enables environment
    proxies and trust roots; turn it off for an isolated control.
    """

    def __init__(
        self,
        timeout=(5, 30),
        *,
        trust_env=True,
        transport=None,
        follow_redirects=True,
        proxy=None,
        ssl_context: ssl.SSLContext | None = None,
    ):
        """Use an explicit proxy or TLS context for this pool when supplied.

        An explicit context takes precedence over environment CA bundle paths.
        Set follow_redirects=False to inspect redirects before sending a signed request.
        """
        connect, read = timeout
        verify = ssl_context if ssl_context is not None else True
        if trust_env and ssl_context is None:
            bundle = os.getenv("REQUESTS_CA_BUNDLE") or os.getenv("CURL_CA_BUNDLE")
            if bundle:
                # Preserve existing private CA deployments during the migration.
                verify = ssl.create_default_context(
                    **(
                        {"capath": bundle}
                        if os.path.isdir(bundle)
                        else {"cafile": bundle}
                    )
                )
        self._client = httpx.Client(
            timeout=httpx.Timeout(connect=connect, read=read, write=read, pool=connect),
            follow_redirects=follow_redirects,
            proxy=proxy,
            max_redirects=30,
            trust_env=trust_env,
            verify=verify,
            transport=transport,
        )

    def close(self) -> None:
        """Release connections. Subsequent requests are rejected."""
        self._client.close()

    def send(
        self, request: RequestContext, auth: AuthStrategy | None, policy: RetryPolicy
    ) -> HttpResponse:
        """Sign each prepared attempt and return its final buffered HTTP result.

        HTTP error responses remain assertable. Terminal HTTPX failures become
        sanitized OSError instances so readiness and cleanup can handle them.
        Only transient failures are eligible for replay under the supplied policy.
        """
        if self._client.is_closed:
            raise RuntimeError("HTTP transport is closed")
        start = time.perf_counter()
        url, route = request_target(request)
        for attempt in range(1, policy.max_attempts + 1):
            response = None
            allow_retry = True
            try:
                prepared = self._client.build_request(
                    request.method, url, headers=request.headers, json=request.json
                )
                if auth is not None:
                    prepared.headers["Authorization"] = auth.authorization(
                        prepared.method,
                        str(prepared.url),
                        prepared.headers,
                        prepared.content,
                    )
                response = self._client.send(prepared)
            except (httpx.RequestError, httpx.InvalidURL) as exc:
                failure = type(exc).__name__
                allow_retry = isinstance(exc, RETRYABLE_ERRORS)
            elapsed = time.perf_counter() - start
            status = response.status_code if response is not None else None
            delay = None
            if allow_retry:
                delay = policy.delay(
                    request.method,
                    attempt,
                    status,
                    response.headers if response is not None else {},
                    elapsed=elapsed,
                    jitter=uniform(0, 1),
                    now=datetime.now(timezone.utc),
                )
            if delay is None:
                if response is not None:
                    return HttpResponse.from_buffered(response, elapsed)
                log.error(
                    "%s %s failed (%s)",
                    request.method,
                    route,
                    failure,
                    extra={
                        "event": "request.exception",
                        "method": request.method,
                        "endpoint": route,
                    },
                )
                raise OSError(f"{request.method} failed ({failure})") from None
            log.warning(
                "Retry %s %s after %.2fs (attempt %d)",
                request.method,
                route,
                delay,
                attempt,
                extra={
                    "event": "request.retry",
                    "method": request.method,
                    "endpoint": route,
                },
            )
            time.sleep(delay)
        raise AssertionError("Retry policy exceeded the maximum attempt count")
