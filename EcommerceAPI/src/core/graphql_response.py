"""GraphQL envelope projected from the protocol-independent HTTP response."""

from dataclasses import dataclass, field
from typing import Any
from collections.abc import Mapping
from multidict import CIMultiDict

from .http_response import HttpResponse


@dataclass
class GraphQLResponse:
    """GraphQL result with HTTP diagnostics and both halves of the envelope.
    A field error can coexist with usable partial data, including on HTTP 200.
    Check the fields required by the operation before using them.
    """

    status_code: int
    headers: Mapping[str, str] = field(repr=False)
    data: Any = field(repr=False)
    errors: list = field(repr=False)
    text: str = field(repr=False)
    url: str = field(repr=False)
    elapsed: float
    content: bytes | None = field(default=None, repr=False)

    def __post_init__(self):
        """Keep header lookups case-insensitive, including for injected test responses."""
        if not isinstance(self.headers, CIMultiDict):
            self.headers = CIMultiDict(self.headers)

    @property
    def ok(self) -> bool:
        """Return the historical success check: HTTP 200 and an empty errors collection.
        An empty or malformed 200 response still requires a data-shape assertion.
        """
        return self.status_code == 200 and not self.errors

    @classmethod
    def from_http_response(cls, response: HttpResponse) -> "GraphQLResponse":
        """Project data and errors from a buffered HTTP response without parsing it again.
        For a non-object body, preserve HTTP diagnostics and expose empty errors.
        """
        body = response.json if isinstance(response.json, dict) else {}
        return cls(
            status_code=response.status_code,
            headers=response.headers,
            data=body.get("data"),
            errors=body.get("errors") or [],
            text=response.text,
            url=response.url,
            elapsed=response.elapsed,
            content=response.content,
        )

    @classmethod
    def from_http_requests(cls, response, elapsed: float) -> "GraphQLResponse":
        """Compatibility constructor for callers migrating to from_http_response()."""
        return cls.from_http_response(HttpResponse.from_buffered(response, elapsed))
