"""GraphQL fixtures for worker-local connections and shared entity cleanup."""

import pytest

from EcommerceAPI.src.auth.auth_resolver import resolve_auth
from EcommerceAPI.src.clients.graphql_client import GraphQLClient
from EcommerceAPI.src.configs.config_graphql import get_graphql_host


@pytest.fixture(scope="session")
def graphql_client():
    """Yield a worker-local GraphQL client using the endpoint for the active profile.
    Resolve the GraphQL identity independently of REST; release the owned pool
    after dependent fixtures finish.
    """
    with GraphQLClient(get_graphql_host(), resolve_auth("graphql")) as client:
        yield client


@pytest.fixture(scope="module")
def graphql_resources(shared_api_resources):
    """
    Provide resource-registration helpers for GraphQL tests.

    GraphQL uses the same shared resource tracking and teardown mechanism as
    the REST API tests. This fixture does NOT implement its own cleanup.

    Behavior
    --------
    - Registers GraphQL-created resources with `shared_api_resources`.
    - Reuses the existing entity cleanup mechanism at module teardown.
    - Supports `skip_cleanup=True` for cases where a test intentionally wants
      to keep the created resource in the database.

    Example
    -------
        product = create_product(...)
        graphql_resources(
            product["databaseId"]
        )

    To keep the product in the database:

        graphql_resources(
            product["databaseId"],
            skip_cleanup=True,
        )

    This mirrors the existing REST fixture pattern:

        create_valid_product(skip_cleanup=True)

    Notes
    -----
    The cleanup itself remains owned by `shared_api_resources`. GraphQL only
    tells the shared framework which resources were created.
    """

    register = shared_api_resources["register_resource"]

    def _register_product(
        product_id: int | str,
        skip_cleanup: bool = False,
    ) -> None:
        """
        Register a GraphQL-created product for existing framework cleanup.

        Args:
            product_id: WooCommerce/WordPress product database ID.
            skip_cleanup: If True, do not register the product for deletion.
        """
        if skip_cleanup:
            return

        register("products", str(product_id))

    return _register_product
