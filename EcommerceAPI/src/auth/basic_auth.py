"""HTTP Basic authentication with caller-supplied credentials."""

from base64 import b64encode

from .base_auth import AuthStrategy


class BasicAuth(AuthStrategy):
    """Encode the supplied username and password using the existing Latin-1 convention.
    The header is reusable and reversible; protect it like the original password.
    """

    def __init__(self, username: str, password: str):
        # Preserve the framework’s Latin-1 encoding for existing Basic credentials.
        credentials = f"{username}:{password}".encode("latin-1")
        self._value = "Basic " + b64encode(credentials).decode("ascii")

    def authorization(self, method, url, headers, body):
        """Return the Basic header value derived from the supplied service credentials."""
        return self._value
