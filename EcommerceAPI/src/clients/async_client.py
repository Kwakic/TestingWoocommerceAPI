"""Async protocol clients with explicit identities and pool ownership."""

from contextlib import AbstractAsyncContextManager

from EcommerceAPI.src.auth.base_auth import AuthStrategy
from EcommerceAPI.src.core.transport import AsyncTransport
from EcommerceAPI.src.core.retry import RetryPolicy
from EcommerceAPI.src.core.http_response import HttpResponse
from EcommerceAPI.src.core.graphql_response import GraphQLResponse
from EcommerceAPI.src.transports.httpx_async import HttpxAsyncTransport
from .protocols import graphql_request, graphql_result, rest_request, log_rest_response


class _AsyncClient(AbstractAsyncContextManager):
    """Own the default pool or borrow an injected transport until client teardown."""

    def __init__(
        self,
        base_url: str,
        auth_strategy: AuthStrategy | None = None,
        *,
        transport: AsyncTransport | None = None
    ):
        self.base_url = base_url
        self.auth_strategy = auth_strategy
        self._owns_transport = transport is None
        self._transport = HttpxAsyncTransport() if transport is None else transport
        self._closed = False

    async def _send(self, request, policy):
        if self._closed:
            raise RuntimeError("API client is closed")
        return await self._transport.send(request, self.auth_strategy, policy)

    async def aclose(self):
        """Close the owned pool once. An injected transport stays with its creator."""
        if not self._closed and self._owns_transport:
            await self._transport.aclose()
        self._closed = True

    async def __aexit__(self, exc_type, exc_value, traceback):
        await self.aclose()


class AsyncAPIClient(_AsyncClient):
    """Send REST requests relative to a service root. None selects anonymous access."""

    def __init__(
        self, base_url, auth_strategy=None, *, transport=None, policy=RetryPolicy()
    ):
        super().__init__(base_url, auth_strategy, transport=transport)
        self.policy = policy

    async def request(
        self, method, endpoint, *, params=None, payload=None, headers=None
    ) -> HttpResponse:
        """Return a buffered result, including HTTP errors, for the supplied route."""
        ctx = rest_request(self.base_url, method, endpoint, params, payload, headers)
        response = await self._send(ctx, self.policy)
        log_rest_response(ctx, payload, response)
        return response

    async def get(self, endpoint, params=None, headers=None):
        """Fetch a resource or filtered collection."""
        return await self.request("GET", endpoint, params=params, headers=headers)

    async def post(self, endpoint, payload=None, headers=None):
        """Submit JSON once, including for non-idempotent creates."""
        return await self.request("POST", endpoint, payload=payload, headers=headers)

    async def put(self, endpoint, payload=None, headers=None):
        """Update a resource using the client's retry policy."""
        return await self.request("PUT", endpoint, payload=payload, headers=headers)

    async def delete(self, endpoint, params=None, headers=None):
        """Delete a resource with optional query flags."""
        return await self.request("DELETE", endpoint, params=params, headers=headers)


class AsyncGraphQLClient(_AsyncClient):
    """Execute GraphQL documents against a full endpoint with an independent identity."""

    async def execute(self, query, variables=None) -> GraphQLResponse:
        """Send a single POST and retain both partial data and field errors."""
        http = await self._send(
            graphql_request(self.base_url, query, variables),
            RetryPolicy(max_attempts=1),
        )
        return graphql_result(query, http)
