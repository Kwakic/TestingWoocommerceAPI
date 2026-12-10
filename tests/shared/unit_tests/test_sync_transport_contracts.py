"""Stage 2 protocol, identity, evidence and ownership contracts."""

import base64
import json
import logging
import sys
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import urlsplit
from urllib.request import parse_http_list, parse_keqv_list

import pytest
import requests
from oauthlib.oauth1 import Client

from EcommerceAPI.plugins.api.shared_api import api_client
from EcommerceAPI.src.auth.auth_resolver import resolve_auth
from EcommerceAPI.src.auth.base_auth import ServiceIdentity
from EcommerceAPI.src.auth.basic_auth import BasicAuth
from EcommerceAPI.src.auth.oauth1_auth import OAuth1Auth
from EcommerceAPI.src.clients.api_client import APIClient
from EcommerceAPI.src.clients.graphql_client import GraphQLClient
from EcommerceAPI.src.core.http_client import HttpClient
from EcommerceAPI.src.core.http_response import HttpResponse
from EcommerceAPI.src.integrations import woocommerce
from EcommerceAPI.src.utils import custom_logger
from EcommerceAPI.src.utils.credentials_utility import MissingCredentialsError

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
URL = "https://example.test/api/"
AUTH = BasicAuth("example", "dummy")


@pytest.fixture
def wire(monkeypatch):
    """Capture Requests' final prepared request, after authentication and encoding."""
    calls = []

    def send(session, request, **kwargs):
        calls.append(request)
        response = requests.Response()
        response.request = request
        response.url = request.url
        response.status_code = 401
        response.headers["X-Test"] = "value"
        response._content = b"error-body-canary"
        response._content_consumed = True
        return response

    monkeypatch.setattr(requests.Session, "send", send)
    return calls


def test_prepared_oauth_and_response_contract(wire):
    with APIClient(URL, auth_strategy=OAuth1Auth("key", "secret")) as client:
        resp = client.request(
            "POST",
            "items?existing=1",
            params={"q": ["café +&", None, "x"], "force": True, "absent": None},
            payload={"name": "example"},
        )
        with pytest.warns(DeprecationWarning, match="request_raw"):
            raw, elapsed = client.request_raw("GET", "items")
    assert resp.status_code == 401 and resp.json is None
    assert resp.url == wire[0].url and resp.text == "error-body-canary"
    assert (
        resp.content == raw.content
        and resp.headers["X-Test"] == "value"
        and resp.elapsed >= 0
    )
    assert isinstance(raw, requests.Response) and elapsed >= 0
    assert urlsplit(resp.url).query == "existing=1&q=caf%C3%A9+%2B%26&q=x&force=True"
    assert json.loads(wire[0].body) == {"name": "example"}
    nonces = []
    for req in wire:
        value = req.headers["Authorization"]
        fields = parse_keqv_list(parse_http_list(value.removeprefix("OAuth ")))
        nonces.append(fields["oauth_nonce"])
        reference = Client(
            "key",
            client_secret="secret",
            nonce=fields["oauth_nonce"],
            timestamp=fields["oauth_timestamp"],
        )
        headers = dict(req.headers)
        del headers["Authorization"]
        assert (
            reference.sign(req.url, req.method, headers=headers)[1]["Authorization"]
            == value
        )
    assert len(set(nonces)) == 2


def test_service_auth_resolution(monkeypatch):
    monkeypatch.setattr(
        woocommerce,
        "get_config",
        lambda: SimpleNamespace(AUTH_TYPE="oauth1", GRAPHQL_AUTH_TYPE="basic"),
    )
    for name, value in {
        "WC_KEY": "wc",
        "WC_SECRET": "test",
        "WP_ADMIN_USER": "wp",
        "WP_ADMIN_APP_PASSWORD": "app",
    }.items():
        monkeypatch.setenv(name, value)
    assert isinstance(resolve_auth("rest"), OAuth1Auth)
    assert (
        resolve_auth("graphql").authorization("POST", URL, {}, None)
        == "Basic " + base64.b64encode(b"wp:app").decode()
    )
    monkeypatch.setenv("WC_SECRET", "   ")
    with pytest.raises(MissingCredentialsError):
        resolve_auth("rest")
    identity = ServiceIdentity("basic", "private-user", "private-secret")
    assert "private" not in repr(identity)
    assert isinstance(
        resolve_auth("another-app", identity_for=lambda _: identity), BasicAuth
    )


@pytest.mark.parametrize(
    "body,expected_data,ok",
    [
        ({"data": {"item": 1}}, {"item": 1}, True),
        (
            {"data": {"item": None}, "errors": [{"message": "private-error"}]},
            {"item": None},
            False,
        ),
        (None, None, True),
    ],
)
def test_graphql_uses_buffered_transport(body, expected_data, ok, caplog):
    sender = Mock()
    sender.send.return_value = HttpResponse(200, {}, body, "private-body", URL, 0.2)
    with GraphQLClient(URL, AUTH, transport=sender) as client:
        result = client.execute("query Item { item }", {"token": "private-variable"})
    ctx, auth, policy = sender.send.call_args.args
    assert auth is AUTH and ctx.method == "POST" and policy.max_attempts == 1
    assert result.data == expected_data and result.ok is ok and result.elapsed == 0.2
    assert "private" not in caplog.text
    sender.close.assert_not_called()
    with pytest.raises(RuntimeError, match="closed"):
        client.execute("{ item }")


def test_fixture_closes_on_readiness_failure(monkeypatch, wire):
    close = Mock()
    monkeypatch.setattr(requests.Session, "close", close)
    monkeypatch.setattr(
        "EcommerceAPI.plugins.api.shared_api.resolve_auth", lambda _: AUTH
    )
    with pytest.raises(
        pytest.exit.Exception, match="system_status HTTP 401"
    ) as failure:
        next(api_client.__wrapped__(URL))
    assert failure.value.returncode == 10 and "canary" not in str(failure.value)
    close.assert_called_once()


def test_pool_ownership(monkeypatch):
    close = Mock()
    monkeypatch.setattr(requests.Session, "close", close)
    sender = HttpClient()
    with APIClient(URL, auth_strategy=AUTH, transport=sender):
        pass
    close.assert_not_called()
    sender.close()
    with GraphQLClient(URL) as owned:
        owned.close()
    assert close.call_count == 2


def test_http_evidence_excludes_credentials(wire, caplog, monkeypatch):
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(custom_logger, "_INCLUDE_PAYLOADS", True)
    monkeypatch.setattr(custom_logger, "_REDACT_ENABLED", False)
    with APIClient(URL, auth_strategy=AUTH) as client:
        client.request(
            "POST",
            "items?secret=query-canary",
            headers={"Authorization": "header-canary"},
            payload={
                "items": [{"WP_ADMIN_APP_PASSWORD": "nested-canary"}],
                "name": "ordinary",
            },
        )
    record = next(
        r for r in caplog.records if getattr(r, "event", None) == "request.response"
    )
    structured = custom_logger.JSONFormatter().format(record)
    assert (
        "ordinary" in structured
        and "canary" not in structured
        and "canary" not in caplog.text
    )
    for header in [
        "Authorization: Basic header-canary",
        "Authorization: Bearer header-canary",
        'Authorization: OAuth oauth_signature="header-canary", oauth_nonce="n"',
        "Cookie: a=header-canary; b=header-canary",
    ]:
        assert "canary" not in custom_logger.redact_obj(header, force=True)


@pytest.mark.parametrize("cached", [False, True])
def test_console_exception_redaction(cached, monkeypatch):
    """Keep useful traceback context when a logging handler appends exception text."""
    monkeypatch.setattr(custom_logger, "_REDACT_ENABLED", True)
    credential = "trace-" + "canary"
    try:
        raise OSError("Authorization: Bearer " + credential)
    except OSError:
        record = logging.LogRecord(
            "transport", logging.ERROR, __file__, 1, "send failed", (), sys.exc_info()
        )
    if cached:
        logging.Formatter().format(record)
        assert credential in record.exc_text

    output = custom_logger.CustomFormatter().format(record)
    assert credential not in output
    assert "OSError" in output and "send failed" in output
