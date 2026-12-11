"""Synchronous REST client. HTTP error responses remain available to assertions."""

import warnings

from EcommerceAPI.src.auth.auth_resolver import resolve_auth
from EcommerceAPI.src.auth.base_auth import AuthStrategy
from EcommerceAPI.src.core.http_client import HttpClient
from EcommerceAPI.src.core.http_response import HttpResponse
from EcommerceAPI.src.core.retry import RetryPolicy
from EcommerceAPI.src.core.transport import SyncTransport
from .protocols import rest_request, log_rest_response
from .sync_client import SyncClient


class APIClient(SyncClient):
    """Build requests relative to a REST service root and return buffered results.
    By default the client resolves the functional REST identity. Supply an
    explicit strategy for permission tests, or inject a transport for offline
    contract tests. Use a context manager for clients created outside pytest.
    """

    def __init__(
        self,
        base_url: str,
        retries: int = 3,
        backoff: float = 2.0,
        auth_strategy: AuthStrategy | None = None,
        *,
        transport: SyncTransport | None = None,
    ):
        """Configure total attempts (retries includes the first send) and backoff base.
        A borrowed transport is closed by its owner. Invalid retry settings raise
        ValueError before a session is allocated.
        """
        self.policy = RetryPolicy(retries, backoff)
        super().__init__(
            base_url,
            resolve_auth() if auth_strategy is None else auth_strategy,
            transport,
        )

    def request(
        self, method: str, endpoint: str, *, params=None, payload=None, headers=None
    ) -> HttpResponse:
        """Send method to an endpoint relative to base_url; an empty endpoint is invalid.
        Pass query filters in params and a JSON value in payload. Inspect status_code
        before using response.json. A network failure raises a transport exception.
        """
        ctx = rest_request(self.base_url, method, endpoint, params, payload, headers)
        response = self.transport.send(ctx, self.auth_strategy, self.policy)
        log_rest_response(ctx, payload, response)
        return response

    def request_raw(
        self, method: str, endpoint: str, *, params=None, payload=None, headers=None
    ):
        """Deprecated: return (requests.Response, elapsed seconds) via the legacy adapter.
        Close the native response after inspection. Injecting another transport raises
        TypeError. Use request() for portable status, parsed JSON, bytes and timing.
        """
        warnings.warn(
            "request_raw() is deprecated; use request() and HttpResponse",
            DeprecationWarning,
            stacklevel=2,
        )
        transport = self.transport
        if not isinstance(transport, HttpClient):
            raise TypeError("request_raw() requires the legacy Requests transport")
        ctx = rest_request(self.base_url, method, endpoint, params, payload, headers)
        return transport.send_raw(ctx, self.auth_strategy, self.policy)

    def get(
        self, endpoint: str, params: dict = None, headers: dict = None
    ) -> HttpResponse:
        """Read a resource or filtered collection and return its buffered response."""
        return self.request("GET", endpoint, params=params, headers=headers)

    def post(
        self, endpoint: str, payload: dict = None, headers: dict = None
    ) -> HttpResponse:
        """Submit a JSON payload once; assert the creation or error status in the test."""
        return self.request("POST", endpoint, payload=payload, headers=headers)

    def put(
        self, endpoint: str, payload: dict = None, headers: dict = None
    ) -> HttpResponse:
        """Send a JSON update to the relative endpoint under the configured replay policy."""
        return self.request("PUT", endpoint, payload=payload, headers=headers)

    def delete(
        self, endpoint: str, params: dict = None, headers: dict = None
    ) -> HttpResponse:
        """Delete a resource with optional query flags such as force. Return its HTTP result."""
        return self.request("DELETE", endpoint, params=params, headers=headers)
