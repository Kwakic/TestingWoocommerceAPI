"""
Loop-local HTTPX connection pool with prepared signing and cancellable retries.

Note: A connection pool is a cache of open, reusable network connections kept ready,
so your application doesn't have to build a brand-new connection from scratch
for every single request."""

import asyncio
import logging
import ssl
from datetime import datetime, timezone
from random import uniform

import httpx

from EcommerceAPI.src.auth.base_auth import AuthStrategy
from EcommerceAPI.src.core.http_response import HttpResponse
from EcommerceAPI.src.core.request_context import RequestContext
from EcommerceAPI.src.core.retry import RetryPolicy
from ._httpx_errors import RETRYABLE_ERRORS, request_target

log = logging.getLogger(__name__)


class HttpxAsyncTransport:
    """Own a pool on the current running loop. Join callers before aclose().

    max_concurrency bounds active attempts per pool. Passing a low-level HTTPX
    transport allows deterministic offline tests; the pool also closes that adapter.
    """

    def __init__(
        self,
        *,
        max_concurrency: int = 4,
        transport=None,
        trust_env=False,
        follow_redirects=False,
        proxy=None,
        ssl_context: ssl.SSLContext | None = None,
    ):
        """Configure the loop-local pool without changing other service identities.

        Async pools default to direct connections and return redirect responses.
        An explicit SSLContext can carry enterprise CA roots or a client certificate.
        """
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be positive")
        self._loop = asyncio.get_running_loop()
        self._slots = asyncio.Semaphore(max_concurrency)
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=5, read=30, write=30, pool=5),
            limits=httpx.Limits(
                max_connections=max_concurrency,
                max_keepalive_connections=max_concurrency,
            ),
            transport=transport,
            trust_env=trust_env,
            follow_redirects=follow_redirects,
            proxy=proxy,
            verify=ssl_context if ssl_context is not None else True,
        )

    def _check_loop(self):
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("Async transport belongs to a different event loop")

    async def aclose(self):
        """Release pooled connections on the loop that created them."""
        self._check_loop()
        await self._client.aclose()

    async def send(
        self, request: RequestContext, auth: AuthStrategy | None, policy: RetryPolicy
    ) -> HttpResponse:
        """Buffer the final response or raise a sanitized OSError for HTTPX failures.

        Only transient failures are eligible for replay under the supplied policy.

        The concurrency slot covers one network attempt. Backoff frees the slot.
        Cancellation propagates through the semaphore, network call and retry wait.
        """
        self._check_loop()
        if self._client.is_closed:
            raise RuntimeError("HTTP transport is closed")
        start = self._loop.time()
        url, route = request_target(request)
        for attempt in range(1, policy.max_attempts + 1):
            response = None
            allow_retry = True
            try:
                async with self._slots:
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
                    # send() buffers and closes the response stream before returning.
                    response = await self._client.send(prepared)
            except (httpx.RequestError, httpx.InvalidURL) as exc:
                failure = type(exc).__name__
                allow_retry = isinstance(exc, RETRYABLE_ERRORS)

            elapsed = self._loop.time() - start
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
                if response is None:
                    log.error(
                        "%s %s failed (%s)",
                        request.method,
                        route,
                        failure,
                        extra={
                            "event": "request.exception",
                            "method": request.method,
                            "endpoint": route,
                            "duration": elapsed,
                        },
                    )
                    raise OSError(f"{request.method} failed ({failure})") from None
                return HttpResponse.from_buffered(response, elapsed)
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
            await asyncio.sleep(delay)
        raise AssertionError("Retry policy exceeded the maximum attempt count")
