"""One owned async write with explicit deletion and the existing teardown fallback."""

from urllib.parse import urlsplit

import pytest

from EcommerceAPI.src.test_data.factories.products.product_factory import ProductFactory
from EcommerceAPI.src.utils.env_utils import active_profile


@pytest.mark.products
@pytest.mark.integration
@pytest.mark.asyncio
async def test_owned_product(async_api_client, shared_api_resources):
    if active_profile() != "test" or urlsplit(
        async_api_client.base_url
    ).hostname not in {"localhost", "127.0.0.1"}:
        pytest.skip("Owned mutation targets the checkout's host-based Docker site")
    created = await async_api_client.post("products", ProductFactory().build())
    assert created.status_code == 201
    product_id = created.json["id"]
    shared_api_resources["register_resource"]("products", product_id)
    route = f"products/{product_id}"
    deleted = await async_api_client.delete(route, {"force": "true"})
    assert deleted.status_code == 200
    assert (await async_api_client.get(route)).status_code == 404
    shared_api_resources["mark_resource_deleted"]("products", product_id)
