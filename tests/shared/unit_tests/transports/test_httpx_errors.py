"""Exercise the same failure and replay contract through both real HTTPX clients."""

from unittest.mock import Mock

import httpx
import pytest

from EcommerceAPI.src.core.request_context import RequestContext
from EcommerceAPI.src.core.retry import RetryPolicy
from EcommerceAPI.src.transports.httpx_async import HttpxAsyncTransport
from EcommerceAPI.src.transports.httpx_sync import HttpxSyncTransport


pytestmark = [pytest.mark.unit, pytest.mark.shared, pytest.mark.asyncio]


@pytest.fixture(params=["sync", "async"])
def exchange(request, monkeypatch):
    """Run one exchange in its owning mode and always release the pool."""
    mode = request.param
    monkeypatch.setattr(
        f"EcommerceAPI.src.transports.httpx_{mode}.uniform", lambda *_: 0
    )

    async def execute(ctx, handler, policy):
        options = dict(trust_env=False, follow_redirects=True)
        if handler is not None:
            options["transport"] = httpx.MockTransport(handler)
        if mode == "sync":
            pool = HttpxSyncTransport(**options)
            try:
                return pool.send(ctx, None, policy)
            finally:
                pool.close()
        pool = HttpxAsyncTransport(**options)
        try:
            return await pool.send(ctx, None, policy)
        finally:
            await pool.aclose()

    return execute


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        ("https://[broken-host", "InvalidURL"),
        ("https://private-canary:bad-port/items", "InvalidURL"),
        ("ftp://example.test/items", "UnsupportedProtocol"),
        ("https://example.test/start", "TooManyRedirects"),
        ("https://example.test/compressed", "DecodingError"),
    ],
)
async def test_deterministic_failure_excludes_replay(
    exchange, url, reason, monkeypatch
):
    """Exercise parser, protocol, redirect-limit and wire-content decoding failures."""
    policy = RetryPolicy(backoff=0)
    monkeypatch.setattr(
        RetryPolicy,
        "delay",
        Mock(side_effect=AssertionError("unexpected replay decision")),
    )
    paths = []

    def respond(request):
        paths.append(request.url.path)
        if reason == "TooManyRedirects":
            return httpx.Response(302, headers={"Location": "/loop"})
        return httpx.Response(
            200, headers={"Content-Encoding": "gzip"}, content=b"private-canary"
        )

    ctx = RequestContext("GET", url, params={"token": "private-canary"})
    with pytest.raises(OSError) as exc:
        # The default backend rejects ftp before opening a network connection.
        await exchange(
            ctx, None if reason == "UnsupportedProtocol" else respond, policy
        )
    assert str(exc.value) == f"GET failed ({reason})"
    policy.delay.assert_not_called()
    if reason == "TooManyRedirects":
        assert paths.count("/start") == 1 and "/loop" in paths
    elif reason == "DecodingError":
        assert paths == ["/compressed"]
    else:
        assert not paths


@pytest.mark.parametrize("failure", [httpx.ReadTimeout, httpx.ConnectError])
@pytest.mark.parametrize(
    ("method", "attempts"), [("GET", 3), ("POST", 1), ("PATCH", 1)]
)
async def test_transient_failure_obeys_replay_policy(
    exchange, failure, method, attempts
):
    """Exhaust read attempts but send a non-idempotent write only once."""
    handler = Mock(side_effect=failure("private-canary"))
    ctx = RequestContext(method, "https://example.test/items?token=private-canary")
    with pytest.raises(OSError) as exc:
        await exchange(ctx, handler, RetryPolicy(backoff=0))
    assert str(exc.value) == f"{method} failed ({failure.__name__})"
    assert handler.call_count == attempts
