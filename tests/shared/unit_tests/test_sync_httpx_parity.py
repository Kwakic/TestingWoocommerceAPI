"""Compare the transitional Requests sender and HTTPX against a local HTTP peer."""

import json
import os
import shutil
import ssl
import subprocess
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from types import SimpleNamespace

import pytest

from EcommerceAPI.src.auth.oauth1_auth import OAuth1Auth
from EcommerceAPI.src.core.http_client import HttpClient
from EcommerceAPI.src.core.request_context import RequestContext
from EcommerceAPI.src.core.retry import RetryPolicy
from EcommerceAPI.src.transports.httpx_sync import HttpxSyncTransport

pytestmark = [pytest.mark.unit, pytest.mark.shared, pytest.mark.pr]
ONCE = RetryPolicy(max_attempts=1)


@contextmanager
def peer(tls=None, redirect_target=None):
    """Echo request metadata using synthetic credentials and a kernel-assigned port."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path.startswith("/stall"):
                done.wait(3)
                return
            if self.path == "/transient" and not getattr(self.server, "retried", False):
                self.server.retried = True
                self.send_response(503)
                self.send_header("Retry-After", "3")
                self.end_headers()
                return
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", redirect_target or "/after")
                self.send_header("Set-Cookie", "visit=one; Path=/")
                self.end_headers()
                return
            data = json.dumps(
                [
                    self.path,
                    self.headers.get("Authorization"),
                    self.headers.get("Cookie"),
                ]
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            self.send_response(503)
            self.end_headers()

    done = Event()
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        if tls:
            server.socket = tls.wrap_socket(server.socket, server_side=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"{'https' if tls else 'http'}://127.0.0.1:{server.server_port}"
        finally:
            done.set()
            server.shutdown()
            thread.join()


def test_wire_parity(monkeypatch):
    """Compare final query, OAuth signature, redirect cookie and buffered results."""
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    auth = OAuth1Auth("key", "secret")
    auth._signer.nonce = "fixed"
    auth._signer.timestamp = "1234567890"
    with peer() as url:
        snapshots = []
        for adapter in (HttpClient, HttpxSyncTransport):
            with closing(adapter()) as pool:
                ctx = RequestContext(
                    "GET",
                    url + "/site/items?existing=1",
                    params={"q": ["café +", None, "x"], "force": True},
                )
                first = pool.send(ctx, auth, ONCE)
                redirect = pool.send(
                    RequestContext("GET", url + "/redirect"), None, ONCE
                )
                assert (
                    redirect.url == url + "/after" and redirect.json[2] == "visit=one"
                )
                assert (
                    first.headers["CONTENT-type"] == "application/json"
                    and first.elapsed >= 0
                )
                snapshots.append((first.url, first.status_code, first.json))
            with pytest.raises(RuntimeError, match="closed"):
                pool.send(ctx, None, ONCE)
        assert snapshots[0] == snapshots[1]


@pytest.mark.parametrize("adapter", [HttpClient, HttpxSyncTransport])
def test_read_timeout_and_redirect_boundary(adapter, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    with peer() as target, peer(redirect_target=target + "/after") as origin:
        with closing(adapter()) as pool:
            r = pool.send(
                RequestContext("GET", origin + "/redirect"),
                OAuth1Auth("key", "secret"),
                ONCE,
            )
            assert r.json[1] is None
        with closing(adapter(timeout=(1, 0.1))) as pool, pytest.raises(OSError) as exc:
            pool.send(
                RequestContext("GET", origin + "/stall?token=private-canary"),
                None,
                ONCE,
            )
        assert "private-canary" not in str(exc.value)


@pytest.mark.parametrize(
    "adapter,module",
    [
        (HttpClient, "EcommerceAPI.src.core.http_client"),
        (HttpxSyncTransport, "EcommerceAPI.src.transports.httpx_sync"),
    ],
)
def test_retry_elapsed_and_single_post(adapter, module, monkeypatch):
    """Advance only the executor clock so elapsed includes its server-directed wait."""
    clock = [0.0]
    monkeypatch.setattr(
        module + ".time",
        SimpleNamespace(
            perf_counter=lambda: clock[0],
            sleep=lambda seconds: clock.__setitem__(0, clock[0] + seconds),
        ),
    )
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    with peer() as url, closing(adapter()) as pool:
        result = pool.send(
            RequestContext("GET", url + "/transient"), None, RetryPolicy(backoff=0)
        )
        assert result.status_code == 200 and result.elapsed == 3
        result = pool.send(RequestContext("POST", url + "/graphql"), None, ONCE)
        assert result.status_code == 503 and result.elapsed == 0
    with closing(adapter(timeout=(1, 1))) as disconnected, pytest.raises(
        OSError
    ) as exc:
        disconnected.send(
            RequestContext("GET", url + "/?token=private-canary"), None, ONCE
        )
    assert "private-canary" not in str(exc.value)


@pytest.mark.parametrize("adapter", [HttpClient, HttpxSyncTransport])
def test_environment_proxy(adapter, monkeypatch):
    with peer() as proxy:
        for key in ("no_proxy", "NO_PROXY", "http_proxy", "HTTP_PROXY"):
            monkeypatch.delenv(key, raising=False)
        monkeypatch.setenv("http_proxy", proxy)
        with closing(adapter()) as pool:
            target = "http://parity.invalid/items"
            assert (
                pool.send(RequestContext("GET", target), None, ONCE).json[0] == target
            )


def test_tls_verification_and_private_ca(tmp_path, monkeypatch):
    """Both adapters reject an untrusted site and accept the configured CA."""
    openssl = shutil.which("openssl")
    if not openssl and os.name == "nt":
        exe = Path(os.environ["ProgramFiles"]) / "Git/usr/bin/openssl.exe"
        openssl = str(exe) if exe.is_file() else None
    if not openssl:
        pytest.skip("OpenSSL command required for ephemeral loopback certificate")
    key, cert = tmp_path / "local.key", tmp_path / "ca.pem"
    subprocess.run(
        [
            openssl,
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        capture_output=True,
        check=True,
    )
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    with peer(tls) as url:
        ctx = RequestContext("GET", url)
        for adapter in (HttpClient, HttpxSyncTransport):
            monkeypatch.delenv("REQUESTS_CA_BUNDLE", raising=False)
            with closing(adapter()) as untrusted, pytest.raises(OSError):
                untrusted.send(ctx, None, ONCE)
            monkeypatch.setenv("REQUESTS_CA_BUNDLE", str(cert))
            with closing(adapter()) as trusted:
                assert trusted.send(ctx, None, ONCE).status_code == 200
