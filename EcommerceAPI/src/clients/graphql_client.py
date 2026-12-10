"""Synchronous GraphQL over the shared buffered transport."""

import logging
import re

from EcommerceAPI.src.auth.base_auth import AuthStrategy
from EcommerceAPI.src.core.graphql_response import GraphQLResponse
from EcommerceAPI.src.core.request_context import RequestContext
from EcommerceAPI.src.core.retry import RetryPolicy
from EcommerceAPI.src.core.transport import SyncTransport
from .sync_client import SyncClient

log = logging.getLogger(__name__)


class GraphQLClient(SyncClient):
    """Send GraphQL operations to a complete endpoint URL, including its path.
    The fixture injects the configured GraphQL identity. Direct construction
    without a strategy leaves authentication to the underlying session.
    """

    def __init__(
        self,
        base_url: str,
        auth_strategy: AuthStrategy | None = None,
        *,
        transport: SyncTransport | None = None,
    ):
        super().__init__(base_url, auth_strategy, transport)

    @staticmethod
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

    @staticmethod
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

    def execute(self, query: str, variables: dict | None = None) -> GraphQLResponse:
        """POST the document and variables once and project the GraphQL envelope.
        Mutations may change state, so a failed exchange is never replayed here.
        HTTP errors and GraphQL errors remain available to assertions; failures
        to obtain any HTTP response propagate from the transport.
        """
        request = RequestContext(
            "POST", self.base_url, json={"query": query, "variables": variables or {}}
        )
        http = self.transport.send(
            request, self.auth_strategy, RetryPolicy(max_attempts=1)
        )
        result = GraphQLResponse.from_http_response(http)
        operation, name = self._get_operation_info(query)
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
            log.error("%s", self._get_http_error_message(result.status_code))
        return result
