"""Request construction and result reporting shared by sync and async clients."""

import logging
import re
from urllib.parse import urlsplit
from EcommerceAPI.src.core.graphql_response import GraphQLResponse
from EcommerceAPI.src.core.request_context import RequestContext
from EcommerceAPI.src.utils.custom_logger import is_include_payloads, redact_obj

log = logging.getLogger(__name__)


def rest_request(base_url, method, endpoint, params, payload, headers):
    """Build a relative REST route with query parameters and an optional JSON payload."""
    if not endpoint:
        raise ValueError("API endpoint is required")
    url = f"{base_url.rstrip('/')}/{endpoint.lstrip('/')}"
    return RequestContext(
        method.upper(),
        url,
        headers or {"Content-Type": "application/json"},
        params,
        payload,
    )


def log_rest_response(ctx, payload, response):
    """Emit credential-safe REST diagnostics for either sending mode."""
    route = urlsplit(ctx.url).path
    extra = {
        "event": "request.response",
        "method": ctx.method,
        "endpoint": route,
        "status": response.status_code,
        "duration": response.elapsed,
    }
    if is_include_payloads() and payload is not None:
        extra["payload"] = redact_obj(payload, force=True)
    log.info(
        "%s %s → HTTP %d (%.3fs)",
        ctx.method,
        route,
        response.status_code,
        response.elapsed,
        extra=extra,
    )


def graphql_request(base_url, query, variables):
    """Encode the document and variables for a single GraphQL POST."""
    return RequestContext(
        "POST", base_url, json={"query": query, "variables": variables or {}}
    )


def _get_operation_info(query: str) -> tuple[str, str]:
    """Return the GraphQL operation type and name for logging."""
    # Remove leading whitespace and GraphQL comments before inspecting
    # the operation definition.
    cleaned_query = re.sub(r"^\s*(?:#.*(?:\r?\n|$))*", "", query)

    match = re.match(
        r"^(query|mutation|subscription)\b(?:\s+([A-Za-z_][A-Za-z0-9_]*))?",
        cleaned_query,
    )

    if not match:
        return "unknown", "unknown"

    operation_type = match.group(1)
    operation_name = match.group(2)

    if operation_name:
        return operation_type, operation_name

    # Anonymous operations have no GraphQL operation name. For logging,
    # use the first root field (e.g. createProduct) so the log remains
    # meaningful without requiring a GraphQL parser.
    root_field_match = re.search(
        r"\{\s*([A-Za-z_][A-Za-z0-9_]*)",
        cleaned_query,
    )

    operation_name = root_field_match.group(1) if root_field_match else "unknown"

    return operation_type, operation_name


def _get_http_error_message(status_code: int) -> str:
    """Return an actionable description for an HTTP-level GraphQL failure."""
    messages = {
        400: "Bad request — the GraphQL endpoint rejected the HTTP request.",
        401: "Authentication failed — check the GraphQL credentials.",
        403: "Access forbidden — the authenticated user is not allowed to access the GraphQL endpoint.",
        404: "GraphQL endpoint not found — check the GraphQL URL and selected environment.",
        405: "HTTP method not allowed — the GraphQL endpoint does not accept this request method.",
        408: "Request timed out — the GraphQL endpoint did not respond in time.",
        429: "Too many requests — the GraphQL endpoint rate-limited the request.",
        500: "GraphQL server error — the server failed while processing the request.",
        502: "Bad gateway — the GraphQL endpoint could not be reached through the gateway.",
        503: "GraphQL service unavailable — the endpoint is unavailable.",
        504: "Gateway timeout — the GraphQL endpoint did not respond in time.",
    }

    return messages.get(
        status_code,
        f"HTTP request failed with status {status_code}.",
    )


def graphql_result(query, http):
    """Project partial data and log operation metadata without remote error text."""
    result = GraphQLResponse.from_http_response(http)
    operation, name = _get_operation_info(query)
    log.log(
        logging.INFO if result.ok else logging.ERROR,
        "GraphQL %s %s → HTTP %d (%.3fs), errors=%d",
        operation,
        name,
        result.status_code,
        result.elapsed,
        len(result.errors),
        extra={
            "method": "POST",
            "status": result.status_code,
            "duration": result.elapsed,
            "event": "request.response",
        },
    )
    if result.status_code >= 400:
        log.error("%s", _get_http_error_message(result.status_code))
    return result
