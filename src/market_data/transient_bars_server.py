"""Loopback-only, authenticated, read-only HTTP view of the collector's in-memory bars, plus its client.

The collector owns the ``TransientBarStore``. The analysis engine reads completed bars from
it over 127.0.0.1 instead of from PostgreSQL, so Kite candles are never written to disk.
The server binds strictly to loopback, serves only GET with no request body, sends ``no-store``,
and authenticates every request with HMAC-SHA256 over method, path, query, timestamp and nonce
using a per-run secret held in an owner-only key file.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from src.market_data.data_policy import TRANSIENT_SOURCE_LABEL
from src.market_data.errors import MarketDataError
from src.market_data.models import MarketBar
from src.market_data.session import IST
from src.market_data.validation import validate_bars

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8766
TRANSIENT_BARS_URL_ENV = "QORVEX_TRANSIENT_BARS_URL"
TRANSIENT_BARS_TOKEN_FILE_ENV = "QORVEX_TRANSIENT_BARS_TOKEN_FILE"
DEFAULT_TOKEN_FILE = Path(__file__).resolve().parents[2] / "logs" / "transient_bars.key"

HEADER_TIMESTAMP = "X-Qorvex-Timestamp"
HEADER_NONCE = "X-Qorvex-Nonce"
HEADER_SIGNATURE = "X-Qorvex-Signature"

MAX_LIMIT = 2000
MAX_CLOCK_SKEW_SECONDS = 30.0
MAX_NONCE_ENTRIES = 4096
ALLOWED_TIMEFRAMES = frozenset({"1m", "5m"})
_SYMBOL_RE = re.compile(r"^[A-Z0-9._-]{1,32}$")
_NONCE_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
_MIN_TOKEN_LEN = 32


class TransientBarsUnavailable(RuntimeError):
    """The collector's loopback bars endpoint could not be read."""


def _require_loopback(host: str) -> None:
    name = str(host or "").strip().lower()
    if name == "localhost":
        return
    try:
        if ipaddress.ip_address(name).is_loopback:
            return
    except ValueError:
        pass
    raise ValueError(f"transient bars endpoint must bind/connect to loopback only (got {host!r})")


def _bar_to_json(bar: MarketBar) -> dict[str, Any]:
    return {
        "t": bar.timestamp.astimezone(IST).isoformat(), "o": str(bar.open), "h": str(bar.high),
        "l": str(bar.low), "c": str(bar.close), "v": int(bar.volume), "src": bar.source,
        "complete": bool(bar.is_complete), "vs": bar.volume_status, "x": bar.exchange,
    }


def _bar_from_json(row: dict[str, Any], *, symbol: str, timeframe: str) -> MarketBar:
    ts = datetime.fromisoformat(str(row["t"]))
    if ts.tzinfo is None:
        raise ValueError("bar timestamp must be timezone-aware")
    return MarketBar(
        symbol=symbol, exchange=str(row.get("x") or "NSE"), timeframe=timeframe,
        timestamp=ts.astimezone(IST),
        open=str(row["o"]), high=str(row["h"]), low=str(row["l"]), close=str(row["c"]),
        volume=int(row.get("v") or 0), source=str(row.get("src") or ""),
        is_complete=bool(row.get("complete")), volume_status=str(row.get("vs") or "AVAILABLE"),
    )


def _restrict_file_permissions(path: Path) -> None:
    if os.name == "nt":
        user = os.environ.get("USERNAME")
        if not user:
            return
        try:
            subprocess.run(
                ["icacls", str(path), "/inheritance:r", "/grant:r", f"{user}:(R,W)"],
                check=False, capture_output=True, timeout=5,
            )
        except OSError:
            pass
    else:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def write_token_file(path: Path, token: str) -> None:
    """Write the per-run authentication secret to an owner-only file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(token, encoding="utf-8")
    _restrict_file_permissions(tmp)
    os.replace(tmp, path)
    _restrict_file_permissions(path)


def default_token_file(environ: dict[str, str] | None = None) -> Path:
    source = os.environ if environ is None else environ
    raw = str(source.get(TRANSIENT_BARS_TOKEN_FILE_ENV) or "").strip()
    return Path(raw) if raw else DEFAULT_TOKEN_FILE


def read_token_file(path: Path | None = None) -> str:
    target = default_token_file() if path is None else Path(path)
    try:
        token = target.read_text(encoding="utf-8").strip()
    except OSError:
        raise TransientBarsUnavailable("transient bars authentication token unavailable") from None
    if len(token) < _MIN_TOKEN_LEN:
        raise TransientBarsUnavailable("transient bars authentication token invalid")
    return token


def _canonical_message(method: str, path_and_query: str, timestamp: str, nonce: str) -> bytes:
    return f"{method.upper()}\n{path_and_query}\n{timestamp}\n{nonce}".encode("utf-8")


def sign_request(method: str, path_and_query: str, token: str, *,
                 now: float | None = None, nonce: str | None = None) -> dict[str, str]:
    """Build HMAC-SHA256 authentication headers for a loopback bars request."""
    ts = str(int(time.time() if now is None else now))
    n = secrets.token_hex(16) if nonce is None else str(nonce)
    sig = hmac.new(token.encode("utf-8"), _canonical_message(method, path_and_query, ts, n),
                   hashlib.sha256).hexdigest()
    return {HEADER_TIMESTAMP: ts, HEADER_NONCE: n, HEADER_SIGNATURE: sig}


class _NonceCache:
    """Bounded replay cache for request nonces within the clock-skew window."""

    def __init__(self, ttl_seconds: float = MAX_CLOCK_SKEW_SECONDS * 2.0) -> None:
        self._ttl = float(ttl_seconds)
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    def check_and_record(self, nonce: str, now: float) -> bool:
        with self._lock:
            cutoff = now - self._ttl
            if len(self._seen) >= MAX_NONCE_ENTRIES:
                self._seen = {k: v for k, v in self._seen.items() if v > cutoff}
            if nonce in self._seen and self._seen[nonce] > cutoff:
                return False
            self._seen[nonce] = now
            return True


class _Handler(BaseHTTPRequestHandler):
    store: Any = None
    status_provider: Any = None
    auth_token: str = ""
    nonce_cache: Any = None
    clock: Any = None

    def log_message(self, *_args: Any) -> None:  # never log request lines, headers or tokens
        return None

    def _send(self, code: int, body: dict[str, Any]) -> None:
        data = json.dumps(body, separators=(",", ":")).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _reject_body(self) -> bool:
        raw_len = (self.headers.get("Content-Length") or "").strip()
        if raw_len:
            try:
                if int(raw_len) > 0:
                    self._send(400, {"error": "body_not_allowed"})
                    return True
            except ValueError:
                self._send(400, {"error": "invalid_content_length"})
                return True
        if self.headers.get("Transfer-Encoding"):
            self._send(400, {"error": "body_not_allowed"})
            return True
        return False

    def _authenticate(self, method: str) -> bool:
        token = self.auth_token
        if not token or len(token) < _MIN_TOKEN_LEN:
            self._send(401, {"error": "unauthorized"})
            return False
        ts_raw = (self.headers.get(HEADER_TIMESTAMP) or "").strip()
        nonce = (self.headers.get(HEADER_NONCE) or "").strip()
        sig = (self.headers.get(HEADER_SIGNATURE) or "").strip()
        if not ts_raw or not nonce or not sig or not _NONCE_RE.match(nonce):
            self._send(401, {"error": "unauthorized"})
            return False
        try:
            ts = float(ts_raw)
        except ValueError:
            self._send(401, {"error": "invalid_timestamp"})
            return False
        now = float(self.clock() if callable(self.clock) else time.time())
        if abs(now - ts) > MAX_CLOCK_SKEW_SECONDS:
            self._send(401, {"error": "timestamp_out_of_range"})
            return False
        expected = hmac.new(
            token.encode("utf-8"),
            _canonical_message(method, self.path, ts_raw, nonce),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, sig):
            self._send(401, {"error": "unauthorized"})
            return False
        if self.nonce_cache is not None and not self.nonce_cache.check_and_record(nonce, now):
            self._send(401, {"error": "replay_detected"})
            return False
        return True

    def do_GET(self) -> None:  # noqa: N802
        if not self._authenticate("GET"):
            return
        if self._reject_body():
            return
        parsed = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(parsed.query)
        if parsed.path == "/health":
            status = {}
            if callable(self.status_provider):
                try:
                    status = dict(self.status_provider())
                except Exception:  # noqa: BLE001
                    status = {"error": "status_unavailable"}
            self._send(200, {"status": "ok", "source": TRANSIENT_SOURCE_LABEL,
                             "counts": self.store.counts(), "collector": status})
            return
        if parsed.path != "/bars":
            self._send(404, {"error": "not_found"})
            return
        try:
            symbol = (query.get("symbol") or ["NIFTY"])[0].strip().upper()
            if not _SYMBOL_RE.match(symbol):
                raise ValueError("invalid symbol")
            timeframe = (query.get("timeframe") or ["1m"])[0].strip()
            if timeframe not in ALLOWED_TIMEFRAMES:
                raise ValueError("invalid timeframe")
            limit = int((query.get("limit") or ["240"])[0])
            if limit < 0 or limit > MAX_LIMIT:
                raise ValueError("invalid limit")
            before_raw = (query.get("before") or [""])[0].strip()
            before = datetime.fromisoformat(before_raw) if before_raw else None
            if before is not None and before.tzinfo is None:
                raise ValueError("before must be timezone-aware")
        except (ValueError, TypeError):
            self._send(400, {"error": "invalid_query"})
            return
        bars = self.store.completed_bars(symbol, timeframe, limit=limit, before=before)
        self._send(200, {"source": TRANSIENT_SOURCE_LABEL, "symbol": symbol, "timeframe": timeframe,
                         "bars": [_bar_to_json(b) for b in bars]})

    def _reject_method(self) -> None:
        self._send(405, {"error": "read_only"})

    do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = _reject_method


class TransientBarsServer:
    """Serves a ``TransientBarStore`` on a loopback port from a daemon thread."""

    def __init__(self, store: Any, *, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT,
                 status_provider: Any = None, auth_token: str | None = None,
                 token_file: Path | None = None, clock: Any = None) -> None:
        _require_loopback(host)
        token = secrets.token_hex(32) if auth_token is None else str(auth_token).strip()
        if len(token) < _MIN_TOKEN_LEN:
            raise ValueError("transient bars auth_token must be at least 32 characters")
        self._auth_token = token
        self._token_file = Path(token_file) if token_file is not None else None
        self._wrote_token_file = False
        provider = staticmethod(status_provider) if callable(status_provider) else None
        clock_fn = staticmethod(clock) if callable(clock) else None
        handler = type(
            "TransientBarsHandler",
            (_Handler,),
            {
                "store": store,
                "status_provider": provider,
                "auth_token": token,
                "nonce_cache": _NonceCache(),
                "clock": clock_fn,
            },
        )
        self._httpd = ThreadingHTTPServer((host, int(port)), handler)
        self._httpd.daemon_threads = True
        self._thread: threading.Thread | None = None

    @property
    def address(self) -> tuple[str, int]:
        host, port = self._httpd.server_address[:2]
        return str(host), int(port)

    @property
    def auth_token(self) -> str:
        return self._auth_token

    def start(self) -> None:
        if self._token_file is not None:
            write_token_file(self._token_file, self._auth_token)
            self._wrote_token_file = True
        self._thread = threading.Thread(target=self._httpd.serve_forever, name="transient-bars", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5.0)
        if self._wrote_token_file and self._token_file is not None:
            try:
                self._token_file.unlink(missing_ok=True)
            except OSError:
                pass
            self._wrote_token_file = False


def transient_bars_url(environ: dict[str, str] | None = None) -> str:
    source = os.environ if environ is None else environ
    url = str(source.get(TRANSIENT_BARS_URL_ENV) or f"http://{DEFAULT_HOST}:{DEFAULT_PORT}").rstrip("/")
    _require_loopback(urllib.parse.urlparse(url).hostname or "")
    return url


# Windows takes ~1-2 s to report a refused loopback connection; without this backoff every engine
# request would pay that cost while the collector is down.
UNREACHABLE_BACKOFF_SECONDS = 5.0
_unreachable_until: dict[str, float] = {}
_unreachable_lock = threading.Lock()


def fetch_transient_bars(*, symbol: str, timeframe: str, limit: int = 240, before: datetime | None = None,
                         base_url: str | None = None, timeout: float = 1.0,
                         opener: Any = None, auth_token: str | None = None,
                         token_file: Path | None = None) -> tuple[MarketBar, ...]:
    """Read completed bars from the collector's authenticated loopback endpoint."""
    url = base_url or transient_bars_url()
    _require_loopback(urllib.parse.urlparse(url).hostname or "")
    params = {"symbol": symbol, "timeframe": timeframe, "limit": str(int(limit))}
    if before is not None:
        params["before"] = before.astimezone(IST).isoformat()
    path_and_query = f"/bars?{urllib.parse.urlencode(params)}"
    full = f"{url}{path_and_query}"
    backoff = opener is None
    if backoff:
        with _unreachable_lock:
            if time.monotonic() < _unreachable_until.get(url, 0.0):
                raise TransientBarsUnavailable("transient bars endpoint unavailable: recently unreachable")
    if auth_token is not None:
        token = str(auth_token).strip()
        if len(token) < _MIN_TOKEN_LEN:
            raise TransientBarsUnavailable("transient bars authentication token invalid")
    elif opener is not None:
        token = ""
    else:
        token = read_token_file(token_file)
    headers = sign_request("GET", path_and_query, token) if token else {}
    req: Any = urllib.request.Request(full, headers=headers, method="GET") if headers else full
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        if backoff and not isinstance(exc, (urllib.error.HTTPError, ValueError)):
            with _unreachable_lock:
                _unreachable_until[url] = time.monotonic() + UNREACHABLE_BACKOFF_SECONDS
        raise TransientBarsUnavailable(f"transient bars endpoint unavailable: {type(exc).__name__}") from None
    if backoff:
        with _unreachable_lock:
            _unreachable_until.pop(url, None)
    rows = payload.get("bars") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise TransientBarsUnavailable("transient bars endpoint returned an invalid payload")
    try:
        bars = tuple(_bar_from_json(r, symbol=symbol, timeframe=timeframe) for r in rows)
    except (KeyError, TypeError, ValueError, MarketDataError) as exc:
        raise TransientBarsUnavailable(f"transient bars endpoint returned a malformed bar: {type(exc).__name__}") from None
    validation = validate_bars(bars)
    if not validation.is_valid:
        raise TransientBarsUnavailable(
            f"transient bars endpoint returned invalid bars: {validation.issues[0].code}")
    return bars


__all__ = [
    "ALLOWED_TIMEFRAMES",
    "DEFAULT_HOST",
    "DEFAULT_PORT",
    "DEFAULT_TOKEN_FILE",
    "HEADER_NONCE",
    "HEADER_SIGNATURE",
    "HEADER_TIMESTAMP",
    "MAX_CLOCK_SKEW_SECONDS",
    "TRANSIENT_BARS_TOKEN_FILE_ENV",
    "TRANSIENT_BARS_URL_ENV",
    "TransientBarsServer",
    "TransientBarsUnavailable",
    "default_token_file",
    "fetch_transient_bars",
    "read_token_file",
    "sign_request",
    "transient_bars_url",
    "write_token_file",
]
