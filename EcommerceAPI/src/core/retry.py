"""Replay decisions shared by transports. The executor owns timing and waiting."""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


def retry_after_seconds(headers: Mapping[str, str], now: datetime) -> float | None:
    """Read Retry-After as seconds or an HTTP date relative to an aware UTC now.
    Past dates yield zero. Missing or unusable values leave backoff in control.
    """
    value = next((v for k, v in headers.items() if k.lower() == "retry-after"), None)
    if value is None:
        return None
    try:
        delay = float(value)
        return max(0.0, delay) if math.isfinite(delay) else None
    except (TypeError, ValueError):
        pass
    try:
        date = parsedate_to_datetime(value)
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        return max(0.0, (date - now).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None


@dataclass(frozen=True)
class RetryPolicy:
    """Decide whether an idempotent request can be replayed after an attempt.
    max_attempts includes the first send. retry_window limits when another
    attempt may start; the transport sets connect and read timeouts separately.
    """

    max_attempts: int = 3
    backoff: float = 2.0
    retry_window: float = 60.0

    def __post_init__(self):
        if self.max_attempts < 1:
            raise ValueError("At least one attempt is required")
        if not math.isfinite(self.backoff) or self.backoff < 0:
            raise ValueError("Backoff must be finite and nonnegative")
        if not math.isfinite(self.retry_window) or self.retry_window <= 0:
            raise ValueError("Retry window must be finite and positive")

    def delay(
        self,
        method: str,
        attempt: int,
        status: int | None,
        headers: Mapping[str, str],
        *,
        elapsed: float,
        jitter: float,
        now: datetime
    ) -> float | None:
        """Return the wait in seconds, or None to finish with the last result.
        attempt starts at one. Use status=None for a network failure. The caller
        supplies elapsed monotonic time, random jitter and the wall clock so that
        the decision is deterministic in tests and independent of how callers wait.
        """
        if method.upper() not in {"GET", "HEAD", "OPTIONS", "PUT", "DELETE"}:
            return None
        if attempt >= self.max_attempts or status not in {
            None,
            429,
            500,
            502,
            503,
            504,
        }:
            return None
        delay = self.backoff**attempt + jitter
        if status in {429, 503}:
            # A server-requested delay is a lower bound. If it exceeds the
            # scheduling window, end replay instead of sending prematurely.
            delay = max(delay, retry_after_seconds(headers, now) or 0)
        return delay if elapsed + delay < self.retry_window else None
