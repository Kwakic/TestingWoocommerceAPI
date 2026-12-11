"""Protected async REST reads and explicit OAuth1 negative controls."""

import asyncio

import pytest

from EcommerceAPI.src.auth.oauth1_auth import OAuth1Auth
from EcommerceAPI.src.clients.async_client import AsyncAPIClient
from EcommerceAPI.src.utils.credentials_utility import get_wc_api_keys

pytestmark = [pytest.mark.asyncio, pytest.mark.shared, pytest.mark.contract]


async def test_concurrent_reads(async_api_client):
    async with asyncio.TaskGroup() as group:
        reads = [
            group.create_task(async_api_client.get(route, {"per_page": 1}))
            for route in ("products", "orders")
        ]
    for read in reads:
        result = read.result()
        assert result.status_code == 200 and isinstance(result.json, list)
        assert "json" in result.headers["Content-Type"]


@pytest.mark.parametrize("variant", ["anonymous", "invalid_signature"])
async def test_protected_read_denied(api_base_url, variant):
    strategy = None
    if variant == "invalid_signature":
        strategy = OAuth1Auth(get_wc_api_keys()["wc_key"], "invalid-test-value")
    async with AsyncAPIClient(api_base_url, strategy) as client:
        result = await client.get("orders", {"per_page": 1})
    assert result.status_code == 401
    if strategy:
        assert "signature" in result.json["message"].lower()
