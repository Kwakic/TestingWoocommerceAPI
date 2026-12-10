"""Exercise replay decisions through the public REST client with no network I/O."""

from datetime import datetime, timezone
from unittest.mock import Mock

import pytest
import requests

from EcommerceAPI.src.auth.basic_auth import BasicAuth
from EcommerceAPI.src.clients.api_client import APIClient
from EcommerceAPI.src.core.retry import RetryPolicy

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


@pytest.fixture
def sending(monkeypatch):
    sender = Mock()
    sleep = Mock()
    monkeypatch.setattr(requests.Session, "request", sender)
    monkeypatch.setattr("EcommerceAPI.src.core.http_client.time.sleep", sleep)
    monkeypatch.setattr("EcommerceAPI.src.core.http_client.uniform", lambda *_: 0.0)
    with APIClient(
        "https://example.test", backoff=1, auth_strategy=BasicAuth("test", "test")
    ) as client:
        yield client, sender, sleep


def buffered(status, **headers):
    response = requests.Response()
    response.status_code = status
    response.headers.update(headers)
    response.url = "https://example.test/items"
    response._content = b"{}"
    response._content_consumed = True
    return response


def test_post_response_is_not_retried(sending):
    client, send, sleep = sending
    send.return_value = buffered(503)
    assert client.post("items", {}).status_code == 503
    send.assert_called_once()
    sleep.assert_not_called()


def test_post_network_error_is_not_retried(sending):
    client, send, sleep = sending
    send.side_effect = requests.ConnectionError("error containing a private URL")
    with pytest.raises(requests.ConnectionError) as error:
        client.post("items", {})
    assert "private URL" not in str(error.value)
    send.assert_called_once()
    sleep.assert_not_called()


def test_get_retries_429_after_retry_after_delay(sending):
    client, send, sleep = sending
    send.side_effect = [buffered(429, **{"Retry-After": "5"}), buffered(200)]
    assert client.get("items").status_code == 200
    assert send.call_count == 2
    sleep.assert_called_once_with(5.0)


@pytest.mark.parametrize(
    ("method", "status", "attempt", "value", "expected"),
    [
        ("GET", 503, 1, "Tue, 08 Dec 2026 10:00:06 GMT", 6),
        ("GET", 503, 1, "99999", None),
        ("GET", 503, 1, "invalid", 2),
        ("GET", 500, 1, "10", 2),
        ("GET", 401, 1, "5", None),
        ("DELETE", 429, 3, "5", None),
        ("PATCH", 503, 1, "5", None),
    ],
)
def test_retry_policy(method, status, attempt, value, expected):
    now = datetime(2026, 12, 8, 10, tzinfo=timezone.utc)
    assert (
        RetryPolicy().delay(
            method,
            attempt,
            status,
            {"retry-after": value},
            elapsed=0,
            jitter=0,
            now=now,
        )
        == expected
    )
