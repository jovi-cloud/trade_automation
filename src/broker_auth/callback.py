"""State-bound localhost callback for the Zerodha login (helper side).

Extends the shared ``KiteCallbackServer`` (imported, not modified: it is in the collector's import closure)
with two protections the shared server lacks:

* only the exact registered callback path is served (the shared server also accepts ``/``);
* every redirect must carry the per-login ``state`` nonce. Kite echoes the login URL's ``redirect_params``
  back on the redirect (https://kite.trade/docs/connect/v3/user/#login-flow), so the helper sends
  ``redirect_params=state=<nonce>`` and refuses any callback whose state does not match.

A refused callback does not end the wait: a forged or stray request cannot pre-empt the real redirect.
After ``MAX_REJECTED_CALLBACKS`` refusals the login fails closed.
"""

from __future__ import annotations

import hmac
import secrets
import threading
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, quote, urlencode, urlparse

from src.integrations.kite.callback import (
    _CANCELLED_HTML,
    _NOT_FOUND_HTML,
    _SUCCESS_HTML,
    CallbackResult,
    KiteCallbackServer,
    _ExclusiveHTTPServer,
)
from src.integrations.kite.errors import KiteCallbackError

STATE_PARAM = "state"
MAX_REJECTED_CALLBACKS = 5
REASON_STATE_MISMATCH = "state_mismatch"

_STATE_REJECTED_HTML = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>Kite Connect Authorization</title></head>
<body>
  <h1>Authorization Not Accepted</h1>
  <p>This redirect does not belong to the login started by QORVEX. No session was created.</p>
</body>
</html>
"""


def new_state() -> str:
    return secrets.token_urlsafe(24)


def login_url_with_state(login_url: str, state: str) -> str:
    """Append ``redirect_params`` carrying the state nonce to the Kite login URL."""
    params = quote(urlencode({STATE_PARAM: state}), safe="")
    separator = "&" if "?" in login_url else "?"
    return f"{login_url}{separator}redirect_params={params}"


def _make_handler(expected_path: str, expected_state: str, accept, reject):
    class _StateBoundHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path != expected_path:
                self._send(404, _NOT_FOUND_HTML)
                return
            params = parse_qs(parsed.query, keep_blank_values=False)
            state = (params.get(STATE_PARAM) or [""])[0]
            if not state or not hmac.compare_digest(state.encode("utf-8"), expected_state.encode("utf-8")):
                reject()
                self._send(400, _STATE_REJECTED_HTML)
                return
            status = (params.get("status") or [""])[0].strip().lower()
            token = (params.get("request_token") or [""])[0].strip()
            errors = params.get("error", ()) or params.get("error_type", ())
            if status == "success" and token:
                accept(CallbackResult(status="success", request_token=token, reason="action=login"))
                self._send(200, _SUCCESS_HTML)
                return
            if status in ("cancelled", "canceled") or errors:
                accept(CallbackResult(status="cancelled", reason=errors[0].strip() if errors else "authorization_cancelled"))
            else:
                accept(CallbackResult(status="failed", reason=f"status={status}" if status else "missing_request_token"))
            self._send(400, _CANCELLED_HTML)

        def _send(self, code, body):
            encoded = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, format, *args):
            return

    return _StateBoundHandler


class StateBoundCallbackServer(KiteCallbackServer):
    """``KiteCallbackServer`` that serves only the exact path and requires the login's state nonce."""

    def __init__(self, *, state: str, **kwargs):
        super().__init__(**kwargs)
        if not isinstance(state, str) or len(state) < 16:
            raise KiteCallbackError("state nonce must be at least 16 characters")
        self.state = state
        self.rejected = 0

    def _reject(self) -> None:
        with self._lock:
            self.rejected += 1
            limit_reached = self.rejected >= MAX_REJECTED_CALLBACKS
        if limit_reached:
            self._accept(CallbackResult(status="failed", reason=REASON_STATE_MISMATCH))

    def start(self):
        if self._server is not None:
            return
        handler_cls = _make_handler(self.callback_path, self.state, self._accept, self._reject)
        try:
            self._server = _ExclusiveHTTPServer((self.host, self.port), handler_cls)
        except OSError as error:
            raise KiteCallbackError(
                f"Could not bind local callback server on {self.host}:{self.port}: {error}"
            ) from error
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, name="qorvex-oauth-callback", daemon=True)
        self._thread.start()
