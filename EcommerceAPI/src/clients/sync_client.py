"""Shared ownership rules for synchronous protocol clients."""

from contextlib import AbstractContextManager

from EcommerceAPI.src.auth.base_auth import AuthStrategy
from EcommerceAPI.src.core.transport import SyncTransport
from EcommerceAPI.src.transports.httpx_sync import HttpxSyncTransport


class SyncClient(AbstractContextManager):
    """Manage the lifecycle shared by synchronous REST and GraphQL clients.
    Omitting transport creates an owned session. An injected transport stays
    with its creator so that closing one borrower cannot close another's pool.
    """

    def __init__(
        self,
        base_url: str,
        auth_strategy: AuthStrategy | None,
        transport: SyncTransport | None,
    ):
        self.base_url = base_url
        self.auth_strategy = auth_strategy
        self._owns_transport = transport is None
        self._transport = HttpxSyncTransport() if transport is None else transport
        self._closed = False

    @property
    def transport(self) -> SyncTransport:
        """Return the active transport, raising RuntimeError after client teardown."""
        if self._closed:
            raise RuntimeError("API client is closed")
        return self._transport

    def close(self) -> None:
        """Mark this client closed and release its transport only if it created it."""
        if not self._closed and self._owns_transport:
            self._transport.close()
        self._closed = True

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
