"""Synchronous GraphQL over the shared buffered transport."""

from .protocols import graphql_request, graphql_result

from EcommerceAPI.src.auth.base_auth import AuthStrategy
from EcommerceAPI.src.core.graphql_response import GraphQLResponse
from EcommerceAPI.src.core.retry import RetryPolicy
from EcommerceAPI.src.core.transport import SyncTransport
from .sync_client import SyncClient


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

    def execute(self, query: str, variables: dict | None = None) -> GraphQLResponse:
        """POST the document and variables once and project the GraphQL envelope.
        Mutations may change state, so a failed exchange is never replayed here.
        HTTP errors and GraphQL errors remain available to assertions; failures
        to obtain any HTTP response propagate from the transport.
        """
        http = self.transport.send(
            graphql_request(self.base_url, query, variables),
            self.auth_strategy,
            RetryPolicy(max_attempts=1),
        )
        return graphql_result(query, http)
