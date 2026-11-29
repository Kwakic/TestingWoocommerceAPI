"""
Environment-specific GraphQL endpoint configuration.

This module defines the public GraphQL endpoint for each
supported execution environment.

The public endpoint templates are selected using API_ENV. Host pytest also
uses the checkout's published WordPress port to reach the correct /graphql route.

This module must not:
- read environment variables directly
- contain secrets
- contain authentication credentials
- contain runtime configuration
- contain pytest logic
"""

from EcommerceAPI.src.configs.config_loader import local_stack_url
from EcommerceAPI.src.configs.runtime_config import get_config


GRAPHQL_HOSTS = {
    # ------------------------------------------------------------------
    # Local Docker development
    #
    # pytest:
    #     Runs directly on the host machine.
    #
    # WordPress:
    #     Publishes port 8080 by default. A named stack may publish a different port.
    # ------------------------------------------------------------------
    "test": "http://localhost:8080/graphql",
    # ------------------------------------------------------------------
    # Docker-to-Docker communication
    #
    # Both pytest and WordPress run inside the same Docker network.
    # ------------------------------------------------------------------
    "docker": "http://wordpress/graphql",
    # ------------------------------------------------------------------
    # Legacy local development
    #
    # Existing WordPress installation outside Docker. The project currently
    # supports REST API testing only on WAMP; GraphQL tests require the
    # provisioned Docker/CI environments.
    # ------------------------------------------------------------------
    "local": "http://localhost:8888/kwakiweb/graphql",
    # ------------------------------------------------------------------
    # Shared development environment
    #
    # Docker connects to WordPress running on the host machine.
    # ------------------------------------------------------------------
    "dev": "http://host.docker.internal:8888/kwakiweb/graphql",
    # ------------------------------------------------------------------
    # Shared staging environment
    # ------------------------------------------------------------------
    "staging": "https://staging.example.com/graphql",
    # ------------------------------------------------------------------
    # Production
    # ------------------------------------------------------------------
    "prod": "https://api.example.com/graphql",
    # ------------------------------------------------------------------
    # GitHub Actions
    #
    # Kept separate from "test" even though the current endpoint
    # is identical, because these represent different execution
    # contexts.
    # ------------------------------------------------------------------
    "ci": "http://localhost:8080/graphql",
}


def get_graphql_host() -> str:
    """
    Return the GraphQL endpoint for the active execution environment.

    GraphQL is served by the same WordPress site as the REST API. Host pytest
    must use the same published port for both, otherwise a run against a second
    worktree could send GraphQL requests to the first site's database. Inside
    the Docker runner, the endpoint is http://wordpress/graphql.
    """

    env = get_config().ENV.lower()

    if env not in GRAPHQL_HOSTS:
        raise RuntimeError(
            f"ENV='{env}' missing from GRAPHQL_HOSTS in config_graphql.py"
        )

    return local_stack_url(env, GRAPHQL_HOSTS[env])
