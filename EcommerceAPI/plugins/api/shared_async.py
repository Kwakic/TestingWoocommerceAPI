"""Function-scoped async fixtures; each owned pool closes on the test's loop."""

import pytest_asyncio

from EcommerceAPI.src.auth.auth_resolver import resolve_auth
from EcommerceAPI.src.clients.async_client import AsyncAPIClient, AsyncGraphQLClient
from EcommerceAPI.src.configs.config_graphql import get_graphql_host
from EcommerceAPI.src.integrations.woocommerce import service_identity


@pytest_asyncio.fixture
async def async_api_client(api_base_url):
    """Yield the checkout's REST identity on its own pool; ownership fixtures handle cleanup."""
    identity = resolve_auth("rest", identity_for=service_identity)
    async with AsyncAPIClient(api_base_url, identity) as client:
        yield client


@pytest_asyncio.fixture
async def async_graphql_client():
    """Use the GraphQL endpoint and service identity independently of REST."""
    identity = resolve_auth("graphql", identity_for=service_identity)
    async with AsyncGraphQLClient(get_graphql_host(), identity) as client:
        yield client
