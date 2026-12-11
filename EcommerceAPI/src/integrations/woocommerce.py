"""WooCommerce and WordPress identities and the admin REST readiness contract."""

from typing import TYPE_CHECKING

from EcommerceAPI.src.auth.base_auth import ServiceIdentity
from EcommerceAPI.src.configs.runtime_config import get_config
from EcommerceAPI.src.utils.credentials_utility import (
    get_wc_api_keys,
    get_wp_admin_credentials,
)

if TYPE_CHECKING:
    from EcommerceAPI.src.clients.api_client import APIClient


def service_identity(service: str) -> ServiceIdentity:
    """Resolve the configured rest or graphql method to its application credentials.
    Basic uses a WordPress user and Application Password; OAuth1 uses a WooCommerce
    consumer pair. Unknown services/methods raise ValueError and missing secrets
    raise MissingCredentialsError with configuration key names only.
    """
    cfg = get_config()
    if service == "rest":
        method = cfg.AUTH_TYPE
    elif service == "graphql":
        method = cfg.GRAPHQL_AUTH_TYPE
    else:
        raise ValueError("Unknown WooCommerce service identity")

    if method == "oauth1":
        creds = get_wc_api_keys()
        return ServiceIdentity(method, creds["wc_key"], creds["wc_secret"])
    if method == "basic":
        creds = get_wp_admin_credentials()
        return ServiceIdentity(
            method, creds["wp_admin_user"], creds["wp_admin_app_password"]
        )
    raise ValueError("Unsupported WooCommerce service authentication method")


def check_rest_readiness(client: "APIClient") -> None:
    """Require HTTP 200 from system_status for administrator-level fixture setup.
    Raise RuntimeError with the status on rejection. A direct, restricted client
    can test permissions without passing this functional-suite prerequisite.
    """
    status = client.get("system_status").status_code
    if status != 200:
        raise RuntimeError(
            f"WooCommerce REST readiness failed (system_status HTTP {status})"
        )
