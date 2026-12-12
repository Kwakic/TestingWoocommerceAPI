"""One-legged OAuth1 header signing, independent of the sending library."""

from oauthlib.oauth1 import Client

from .base_auth import AuthStrategy


class OAuth1Auth(AuthStrategy):
    """Sign individual attempts with an OAuth1 consumer key and secret using OAuthLib.
    The strategy receives credentials from its caller so it can also exercise
    invalid and restricted keys independently of the functional identity.
    """

    def __init__(self, consumer_key: str, consumer_secret: str):
        self._signer = Client(consumer_key, client_secret=consumer_secret)

    def authorization(self, method, url, headers, body):
        """Sign the prepared URL and any form parameters and return the OAuth1 header.
        Only URL-encoded form bodies contribute parameters. JSON must remain outside
        the form signature. Calling sign for each attempt generates fresh signing data.
        """
        content_type = next(
            (v for k, v in headers.items() if k.lower() == "content-type"), ""
        )
        form = None
        if (
            content_type.partition(";")[0].strip().lower()
            == "application/x-www-form-urlencoded"
        ):
            form = body.decode("utf-8") if isinstance(body, bytes) else body or ""
        _, signed, _ = self._signer.sign(url, method, body=form, headers=dict(headers))
        return signed["Authorization"]
