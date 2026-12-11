"""Buffered response returned by framework transports, including HTTP errors."""

from dataclasses import dataclass, field
from typing import Any
from collections.abc import Mapping
from multidict import CIMultiDict


@dataclass
class HttpResponse:
    """Snapshot of an HTTP exchange for assertions, independent of pool lifetime.
    Use response.json as a value, including for error payloads. elapsed is in
    seconds across all attempts. Headers, final URL and body remain available
    for inspection and may contain private data even though repr omits them.
    """

    status_code: int
    headers: Mapping[str, str] = field(repr=False)
    json: Any = field(repr=False)
    text: str = field(repr=False)
    url: str = field(repr=False)
    elapsed: float
    content: bytes | None = field(default=None, repr=False)

    def __post_init__(self):
        """Keep header lookups case-insensitive, including for injected test responses."""
        if not isinstance(self.headers, CIMultiDict):
            self.headers = CIMultiDict(self.headers)

    @classmethod
    def from_buffered(cls, response, elapsed: float) -> "HttpResponse":
        """Copy status, headers, final URL, decoded text and bytes from a backend response.
        Parse JSON once. Empty or malformed bodies and JSON null all yield None;
        inspect content or the media type if the test must distinguish them.
        """
        try:
            parsed = response.json()
        except ValueError:
            parsed = None
        return cls(
            status_code=response.status_code,
            headers=response.headers,
            json=parsed,
            text=response.text,
            url=str(response.url),
            elapsed=elapsed,
            content=response.content,
        )

    # Compatibility for callers using the original response constructor.
    from_http_requests = from_buffered
