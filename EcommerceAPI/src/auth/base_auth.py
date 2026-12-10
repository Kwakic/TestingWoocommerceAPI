"""HTTP-independent service credentials and prepared-request signing contract."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ServiceIdentity:
    """Credentials selected for one service before constructing its strategy.
    identifier and secret are private inputs. Only the mechanism is shown in repr.
    """

    method: str
    identifier: str = field(repr=False)
    secret: str = field(repr=False)


class AuthStrategy(ABC):
    """Supply the Authorization header for one prepared attempt on either protocol.
    Implementations receive ordinary Python values, with credential lookup and
    connection ownership handled by the integration and transport respectively.
    """

    @abstractmethod
    def authorization(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str],
        body: bytes | str | None,
    ) -> str:
        """Return a header value for the exact method, encoded URL, headers and body.
        The adapter installs the returned value on that attempt. Never log the result.
        """
