"""Failure classification shared by the blocking and asynchronous HTTPX pools."""

from urllib.parse import urlsplit

import httpx

from EcommerceAPI.src.core.request_context import RequestContext


# Only failures that another connection or attempt could resolve reach RetryPolicy.
# In particular, UnsupportedProtocol and LocalProtocolError are TransportErrors too.
RETRYABLE_ERRORS = (
    httpx.TimeoutException,
    httpx.NetworkError,
    httpx.RemoteProtocolError,
    httpx.ProxyError,
)


def request_target(request: RequestContext) -> tuple[str, str]:
    """Build the query and diagnostic path, sanitizing URL parser failures.

    Parse the authority before adding query parameters. This keeps malformed
    URLs on the transport error contract without masking query serialization errors.
    """
    try:
        route = urlsplit(request.url).path
    except ValueError:
        raise OSError(f"{request.method} failed (InvalidURL)") from None
    return request.url_with_params(), route
