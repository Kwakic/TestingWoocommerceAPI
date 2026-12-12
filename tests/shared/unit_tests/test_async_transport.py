"""Offline contracts for async scheduling, signing, diagnostics and resource lifetime."""

import asyncio
import logging
from unittest.mock import AsyncMock

import httpx
import pytest

from EcommerceAPI.src.auth.oauth1_auth import OAuth1Auth
from EcommerceAPI.src.clients.async_client import AsyncAPIClient, AsyncGraphQLClient
from EcommerceAPI.src.core.request_context import RequestContext
from EcommerceAPI.src.core.retry import RetryPolicy
from EcommerceAPI.src.transports.httpx_async import HttpxAsyncTransport

pytestmark = [pytest.mark.unit, pytest.mark.shared, pytest.mark.asyncio]


async def test_loop_affinity_and_owned_pool_teardown():
    """Cross-loop use fails before I/O, and an owning client releases its pool."""
    pool = HttpxAsyncTransport()
    with pytest.raises(RuntimeError, match="different event loop"):
        await asyncio.to_thread(lambda: asyncio.run(pool.aclose()))
    await pool.aclose()
    async with AsyncAPIClient("https://example.test") as client:
        owned = client._transport
    with pytest.raises(RuntimeError, match="transport is closed"):
        await owned.send(
            RequestContext("GET", "https://example.test"), None, RetryPolicy()
        )
    await client.aclose()


async def test_signed_retry_and_partial_data(monkeypatch, caplog):
    """Sign the final query again on replay and retain data from a GraphQL error."""
    seen = []

    def handler(req):
        seen.append(req)
        if len(seen) == 1:
            return httpx.Response(503, headers={"Retry-After": "1"})
        return httpx.Response(
            200, json={"data": {"x": None}, "errors": [{"path": ["x"]}]}
        )

    sleep = AsyncMock()
    monkeypatch.setattr("EcommerceAPI.src.transports.httpx_async.asyncio.sleep", sleep)
    caplog.set_level(logging.INFO, logger="EcommerceAPI")
    pool = HttpxAsyncTransport(transport=httpx.MockTransport(handler))
    try:
        async with AsyncAPIClient(
            "https://example.test",
            OAuth1Auth("key", "secret"),
            transport=pool,
            policy=RetryPolicy(backoff=0),
        ) as client:
            response = await client.get(
                "items", params={"tag": ["a", "b"], "token": "private-canary"}
            )
            assert response.headers["CONTENT-type"] == "application/json"
        with pytest.raises(RuntimeError, match="closed"):
            await client.get("items")
        assert sleep.await_args.args[0] >= 1
        assert seen[0].url.params.get_list("tag") == ["a", "b"]
        assert seen[0].headers["Authorization"] != seen[1].headers["Authorization"]
        assert seen[0].extensions["timeout"] == dict(
            connect=5, read=30, write=30, pool=5
        )
        async with AsyncGraphQLClient(
            "https://example.test/graphql", transport=pool
        ) as gql:
            result = await gql.execute("query Read { x }")
            assert result.data == {"x": None} and result.errors and not result.ok
        assert "private-canary" not in caplog.text
        assert len(seen) == 3
    finally:
        await pool.aclose()


async def test_cancellation_releases_slot():
    entered, release = asyncio.Event(), asyncio.Event()
    calls = []

    async def handler(request):
        calls.append(request.url.path)
        entered.set()
        await release.wait()
        return httpx.Response(200)

    pool = HttpxAsyncTransport(
        max_concurrency=1, transport=httpx.MockTransport(handler)
    )
    try:
        async with AsyncAPIClient("https://example.test", transport=pool) as client:
            first = asyncio.create_task(client.get("first"))
            await asyncio.wait_for(entered.wait(), 2)
            queued = asyncio.create_task(client.get("next"))
            await asyncio.sleep(0)
            assert calls == ["/first"]
            first.cancel()
            with pytest.raises(asyncio.CancelledError):
                await first
            release.set()
            assert (await asyncio.wait_for(queued, 2)).status_code == 200
    finally:
        await pool.aclose()


async def test_cancel_backoff_and_single_attempt_mutation(monkeypatch):
    waiting = asyncio.Event()
    calls = []

    async def sleep(_delay):
        waiting.set()
        await asyncio.Event().wait()

    def fail(request):
        calls.append(request.method)
        raise httpx.ReadTimeout("private-canary")

    monkeypatch.setattr("EcommerceAPI.src.transports.httpx_async.asyncio.sleep", sleep)
    pool = HttpxAsyncTransport(transport=httpx.MockTransport(fail))
    try:
        async with AsyncAPIClient("https://example.test", transport=pool) as client:
            task = asyncio.create_task(client.get("items"))
            await asyncio.wait_for(waiting.wait(), 2)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            with pytest.raises(OSError, match=r"^POST failed \(ReadTimeout\)$"):
                await client.post("items", {})
            assert calls == ["GET", "POST"]
    finally:
        await pool.aclose()
