"""Local HTTP peers shared by synchronous and asynchronous transport tests."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Event, Thread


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
