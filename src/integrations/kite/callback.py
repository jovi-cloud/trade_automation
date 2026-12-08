"""Temporary localhost-only HTTP callback server for Kite Connect OAuth."""

from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
import socket
import threading
from urllib.parse import parse_qs, urlparse

from src.integrations.kite.config import DEFAULT_CALLBACK_PATH, DEFAULT_CALLBACK_PORT, LOCALHOST_IP
from src.integrations.kite.errors import KiteCallbackError

_SUCCESS_HTML = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Kite Connect Authorization</title></head>
<body>
  <h1>Authorization Received</h1>
  <p>Zerodha Kite Connect authorization was received. You may close this browser tab and return to the terminal.</p>
</body>
</html>
"""

_CANCELLED_HTML = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Kite Connect Authorization</title></head>
<body>
  <h1>Authorization Cancelled or Incomplete</h1>
  <p>No session was created. You may close this browser tab and check the terminal.</p>
</body>
</html>
"""

_NOT_FOUND_HTML = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Not Found</title></head>
<body>
  <h1>Not Found</h1>
  <p>This temporary callback listener only handles the registered Kite Connect redirect path.</p>
</body>
</html>
"""


@dataclass(frozen=True)
class CallbackResult:
    """Result captured from the local OAuth redirect."""

    status: str
    request_token: str | None = field(default=None, repr=False)
    reason: str | None = None

    def __str__(self):
        return f"CallbackResult(status={self.status!r}, reason={self.reason!r})"


class _ExclusiveHTTPServer(HTTPServer):
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def _make_handler(expected_path, accept_callback):
    accepted_paths = frozenset((expected_path, "/"))

    class _KiteCallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path not in accepted_paths:
                self._send_html(404, _NOT_FOUND_HTML)
                return

            params = parse_qs(parsed.query, keep_blank_values=False)
            status_values = params.get("status", ())
            action_values = params.get("action", ())
            token_values = params.get("request_token", ())
            error_values = params.get("error", ()) or params.get("error_type", ())

            status = status_values[0].strip().lower() if status_values else ""
            action = action_values[0].strip().lower() if action_values else ""
            request_token = token_values[0].strip() if token_values else ""

            if status == "success" and request_token:
                accept_callback(
                    CallbackResult(
                        status="success",
                        request_token=request_token,
                        reason=f"action={action or 'login'}",
                    )
                )
                self._send_html(200, _SUCCESS_HTML)
                return

            if status in ("cancelled", "canceled") or error_values:
                reason = error_values[0].strip() if error_values else "authorization_cancelled"
                accept_callback(CallbackResult(status="cancelled", reason=reason))
                self._send_html(400, _CANCELLED_HTML)
                return

            reason = f"status={status}" if status else "missing_request_token"
            accept_callback(CallbackResult(status="failed", reason=reason))
            self._send_html(400, _CANCELLED_HTML)

        def _send_html(self, code, body):
            encoded = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, format, *args):
            # Never log raw request lines or query strings (which contain request_token).
            return

    return _KiteCallbackHandler


class KiteCallbackServer:
    """Short-lived HTTP server bound exclusively to 127.0.0.1."""

    def __init__(
        self,
        host=LOCALHOST_IP,
        port=DEFAULT_CALLBACK_PORT,
        callback_path=DEFAULT_CALLBACK_PATH,
    ):
        if host != LOCALHOST_IP:
            raise KiteCallbackError(
                f"Callback server must bind exclusively to {LOCALHOST_IP}"
            )
        if not isinstance(callback_path, str) or not callback_path.startswith("/"):
            raise KiteCallbackError("callback_path must start with '/'")
        self.host = host
        self.port = port
        self.callback_path = callback_path
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._result = None
        self._server = None
        self._thread = None

    @property
    def server_address(self):
        if self._server is None:
            return (self.host, self.port)
        return self._server.server_address

    def _accept(self, result):
        with self._lock:
            if self._result is None:
                self._result = result
                self._event.set()

    def start(self):
        """Bind to 127.0.0.1 and start serving in a daemon thread."""
        if self._server is not None:
            return
        handler_cls = _make_handler(self.callback_path, self._accept)
        try:
            self._server = _ExclusiveHTTPServer((self.host, self.port), handler_cls)
        except OSError as error:
            raise KiteCallbackError(
                f"Could not bind local callback server on {self.host}:{self.port}: {error}"
            ) from error
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="kite-oauth-callback",
            daemon=True,
        )
        self._thread.start()

    def wait_for_callback(self, timeout_seconds=180):
        """Block until the redirect arrives or timeout expires."""
        if self._server is None:
            raise KiteCallbackError("Callback server has not been started")
        if not self._event.wait(timeout=timeout_seconds):
            raise KiteCallbackError(
                f"Timed out after {timeout_seconds}s waiting for Kite Connect callback"
            )
        with self._lock:
            return self._result

    def close(self):
        """Shut down and release the local socket."""
        server = self._server
        thread = self._thread
        self._server = None
        self._thread = None
        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None:
            thread.join(timeout=2)

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
