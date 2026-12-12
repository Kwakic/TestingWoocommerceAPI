"""Construct authentication from an already resolved identity."""

from .base_auth import AuthStrategy, ServiceIdentity
from .basic_auth import BasicAuth
from .oauth1_auth import OAuth1Auth


def build_auth(identity: ServiceIdentity) -> AuthStrategy:
    """Construct basic or oauth1 from resolved credentials without reading the environment.
    Raise ValueError for unsupported methods or blank inputs. Errors omit values.
    """
    if not identity.identifier.strip() or not identity.secret.strip():
        raise ValueError("Authentication requires a nonblank identifier and secret")
    match identity.method.lower():
        case "basic":
            return BasicAuth(identity.identifier, identity.secret)
        case "oauth1":
            return OAuth1Auth(identity.identifier, identity.secret)
        case _:
            raise ValueError("Unsupported authentication method")
