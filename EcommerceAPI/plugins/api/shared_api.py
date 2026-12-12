"""Worker-scoped WooCommerce functional client and capability check."""

import pytest

from EcommerceAPI.src.auth.auth_resolver import resolve_auth
from EcommerceAPI.src.clients.api_client import APIClient
from EcommerceAPI.src.integrations.woocommerce import check_rest_readiness
from EcommerceAPI.src.shared.helpers.cleanup_helpers import set_default_api_client
from EcommerceAPI.src.utils.credentials_utility import MissingCredentialsError


@pytest.fixture(scope="session")
def api_client(api_base_url: str):
    """Yield one authenticated functional REST client per pytest worker session.
    Resolve credentials and probe WooCommerce before exposing the client to
    fixtures. Setup failure exits with code 10. Keep the compatibility cleanup
    client available through dependent teardown, then clear it and close the pool.
    """
    try:
        auth = resolve_auth("rest")
    except (MissingCredentialsError, ValueError) as exc:
        pytest.exit(f"REST service identity unavailable: {exc}", returncode=10)

    with APIClient(api_base_url, auth_strategy=auth) as client:
        try:
            check_rest_readiness(client)
        except OSError as exc:
            pytest.exit(
                f"WooCommerce REST readiness failed ({type(exc).__name__})",
                returncode=10,
            )
        except RuntimeError as exc:
            pytest.exit(str(exc), returncode=10)
        set_default_api_client(client)
        try:
            yield client
        finally:
            set_default_api_client(None)
