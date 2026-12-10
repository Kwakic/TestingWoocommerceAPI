"""Resolve independent service identities through the same authentication factory."""

from collections.abc import Callable

from .auth_factory import build_auth
from .base_auth import AuthStrategy, ServiceIdentity


def resolve_auth(
    service: str = "rest",
    *,
    identity_for: Callable[[str], ServiceIdentity] | None = None
) -> AuthStrategy:
    # Preserve the default application for existing APIClient(base_url) callers.
    """Ask identity_for(service) for credentials and build the selected strategy.
    Omit the provider to use the current WooCommerce profile. Pass a callable
    for another application. Credential lookup and validation errors propagate.
    """
    if identity_for is None:
        from EcommerceAPI.src.integrations.woocommerce import service_identity

        identity_for = service_identity
    return build_auth(identity_for(service))
