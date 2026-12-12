"""Synchronous sending contract. The caller supplies the identity for each request."""

from typing import Protocol

from EcommerceAPI.src.auth.base_auth import AuthStrategy
from .http_response import HttpResponse
from .request_context import RequestContext
from .retry import RetryPolicy


class SyncTransport(Protocol):
    """A protocol client borrows this interface to execute a logical exchange.
    An adapter owns its pool and backend exception handling. Implementations
    can also be in-memory senders for deterministic client tests.
    """

    def send(
        self, request: RequestContext, auth: AuthStrategy | None, policy: RetryPolicy
    ) -> HttpResponse:
        """Execute a request with the supplied identity and replay policy.
        Return a fully buffered HttpResponse even for 4xx or 5xx statuses.
        Raise a sanitized OSError when the URL, exchange or content decoding
        prevents a buffered response. Callers can inspect a
        returned response after the transport has closed.
        """
        ...

    def close(self) -> None:
        """Release the connection pool and other resources owned by this adapter."""
        ...


class AsyncTransport(Protocol):
    """Awaitable equivalent of SyncTransport using the same buffered exchange."""

    async def send(
        self, request: RequestContext, auth: AuthStrategy | None, policy: RetryPolicy
    ) -> HttpResponse:
        """Return the buffered result or raise the same sanitized OSError as sync send.

        Cancellation propagates to the awaiting caller without replay.
        """
        ...

    async def aclose(self) -> None:
        """Release resources on their owning loop after sends have completed."""
        ...
