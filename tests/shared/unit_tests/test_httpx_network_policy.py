"""Verify service-specific HTTPX policy without changing process-wide defaults."""

import ssl
from contextlib import aclosing, closing

import pytest

from EcommerceAPI.src.core.request_context import RequestContext
from EcommerceAPI.src.core.retry import RetryPolicy
from EcommerceAPI.src.transports.httpx_async import HttpxAsyncTransport
from EcommerceAPI.src.transports.httpx_sync import HttpxSyncTransport
from tests.shared.unit_tests.test_httpx_sync import peer

pytestmark = [pytest.mark.unit, pytest.mark.shared, pytest.mark.pr]
ONCE = RetryPolicy(max_attempts=1)


def test_sync_explicit_context_and_redirect_policy(monkeypatch, tmp_path):
    """A per-service trust context wins over a process-level CA bundle path."""
    monkeypatch.setenv("REQUESTS_CA_BUNDLE", str(tmp_path / "missing.pem"))
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    with peer() as site, closing(
        HttpxSyncTransport(
            ssl_context=ssl.create_default_context(), follow_redirects=False
        )
    ) as pool:
        assert (
            pool.send(RequestContext("GET", site + "/redirect"), None, ONCE).status_code
            == 302
        )


@pytest.mark.asyncio
async def test_async_explicit_proxy_and_redirect_policy():
    """An isolated async pool can use a service proxy or opt into redirects."""
    with peer() as site:
        async with aclosing(HttpxAsyncTransport(proxy=site)) as pool:
            target = "http://service.invalid/items"
            response = await pool.send(RequestContext("GET", target), None, ONCE)
            assert response.json[0] == target
        async with aclosing(HttpxAsyncTransport(follow_redirects=True)) as pool:
            response = await pool.send(
                RequestContext("GET", site + "/redirect"), None, ONCE
            )
            assert response.url == site + "/after"
