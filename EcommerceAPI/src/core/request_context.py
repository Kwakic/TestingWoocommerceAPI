"""Inputs to one logical HTTP exchange, before library-specific preparation."""

from collections.abc import Mapping, Iterable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlencode, urlsplit, urlunsplit


@dataclass(frozen=True)
class RequestContext:
    """Describe one logical exchange before preparing or signing an attempt.
    The URL may already contain a query. Supply additional filters in params
    and the Python JSON value in json. The frozen record holds references to
    its inputs; callers should leave nested values alone throughout the send.
    """

    method: str
    url: str = field(repr=False)
    headers: dict[str, str] | None = field(default=None, repr=False)
    params: dict[str, Any] | None = field(default=None, repr=False)
    json: Any = field(default=None, repr=False)

    def url_with_params(self) -> str:
        """Append encoded parameters while preserving existing query text and fragments.
        For example, {'tag': ['a', 'b'], 'page': None} adds tag=a&tag=b.
        Prepare the URL once so the signer and sender see the same query.
        """
        if not self.params:
            return self.url
        if isinstance(self.params, (str, bytes)):
            query = (
                self.params.decode("ascii")
                if isinstance(self.params, bytes)
                else self.params
            )
        else:
            pairs = (
                self.params.items() if isinstance(self.params, Mapping) else self.params
            )
            items = []
            for key, values in pairs:
                if isinstance(values, (str, bytes)) or not isinstance(values, Iterable):
                    values = (values,)
                items.extend((key, value) for value in values if value is not None)
            query = urlencode(items)
        parts = urlsplit(self.url)
        return urlunsplit(
            parts._replace(query="&".join(filter(None, (parts.query, query))))
        )
