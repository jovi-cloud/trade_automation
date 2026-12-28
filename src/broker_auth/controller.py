"""Desktop-side Zerodha connection controller (M4.0).

Runs inside the desktop UI process. It never loads the Kite API secret, the .env file, the token store or
kiteconnect: every broker-session operation is delegated to the authentication helper process, and only validated,
masked protocol events are accepted back. Broker-session state is kept separate from market-data state.
"""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Protocol

from src.broker_auth import gates
from src.broker_auth import models as m
from src.broker_auth.protocol import EVENT_RESULT, EVENT_STATE, EVENT_STATUS, ProtocolViolation, decode_line

PROJECT_ROOT = Path(__file__).resolve().parents[2]
HELPER_MODULE = "src.broker_auth.helper"

OP_STATUS = "status"
OP_VERIFY = "verify"
OP_LOGIN = "login"
OP_DISCONNECT = "disconnect"

_UNCHANGED_SESSION_FAILURES = (m.CANCELLED, m.CALLBACK_TIMEOUT, m.CALLBACK_PORT_IN_USE, m.TOKEN_EXCHANGE_FAILED,
                               m.NETWORK_ERROR, m.PROFILE_FAILED, m.ACCOUNT_MISMATCH, m.NOT_ACKNOWLEDGED)


class HelperProcess(Protocol):
    def read_lines(self) -> list[str]: ...
    def returncode(self) -> int | None: ...
    def terminate(self) -> None: ...


class HelperLauncher(Protocol):
    live: bool

    def start(self, args: list[str]) -> HelperProcess: ...


class _SubprocessHelper:
    def __init__(self, popen: subprocess.Popen):
        self._p = popen
        self._q: queue.Queue[str] = queue.Queue()
        self._reader = threading.Thread(target=self._pump, name="broker-auth-helper-stdout", daemon=True)
        self._reader.start()
        self._stderr = threading.Thread(target=self._drain_stderr, name="broker-auth-helper-stderr", daemon=True)
        self._stderr.start()

    def _pump(self) -> None:
        for raw in self._p.stdout:
            self._q.put(raw.rstrip("\r\n"))

    def _drain_stderr(self) -> None:
        # Helper stderr carries only exception type names; it is drained and never shown in the UI.
        for _ in self._p.stderr:
            pass

    def read_lines(self) -> list[str]:
        out: list[str] = []
        while True:
            try:
                out.append(self._q.get_nowait())
            except queue.Empty:
                return out

    def returncode(self) -> int | None:
        rc = self._p.poll()
        if rc is not None and self._reader.is_alive():
            self._reader.join(timeout=1.0)
        return rc

    def terminate(self) -> None:
        if self._p.poll() is None:
            self._p.terminate()
        self.release()

    def release(self, timeout: float = 3.0) -> None:
        """Reap the process (killing it if it does not exit) and close its pipes."""
        try:
            self._p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self._p.kill()
            self._p.wait(timeout=timeout)
        self._reader.join(timeout=1.0)
        self._stderr.join(timeout=1.0)
        for stream in (self._p.stdout, self._p.stderr):
            if stream is not None:
                stream.close()


HELPER_ENV_ALLOWLIST = frozenset({
    "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "TEMP", "TMP", "USERPROFILE",
    "USERNAME", "USERDOMAIN", "HOMEDRIVE", "HOMEPATH", "HOME", "LOCALAPPDATA", "APPDATA", "PROGRAMDATA",
    "PROGRAMFILES", "PROGRAMFILES(X86)", "COMMONPROGRAMFILES", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
    "OS", "LANG", "LC_ALL", "TZ", "VIRTUAL_ENV", "PYTHONIOENCODING", "PYTHONUTF8", "PYTHONDONTWRITEBYTECODE",
    "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY",
})
HELPER_ENV_PREFIXES = ("KITE_",)


def helper_environment(source: Mapping[str, str] | None = None) -> dict[str, str]:
    """Minimal environment for the helper: OS essentials plus ``KITE_*``. Database DSNs, engine URLs and other
    application variables of the desktop process are never inherited."""
    src = os.environ if source is None else source
    return {k: v for k, v in src.items()
            if k.upper() in HELPER_ENV_ALLOWLIST or k.upper().startswith(HELPER_ENV_PREFIXES)}


class SubprocessHelperLauncher:
    """Launches the helper as a separate Python process. ``fixture_args`` selects synthetic mode (tests).

    ``env=None`` gives the helper :func:`helper_environment` of the current process, not a full inheritance.
    """

    def __init__(self, *, python: str | None = None, cwd: Path | None = None, fixture_args: tuple[str, ...] = (),
                 env: dict[str, str] | None = None):
        self.python = python or sys.executable
        self.cwd = Path(cwd) if cwd is not None else PROJECT_ROOT
        self.fixture_args = tuple(fixture_args)
        self.env = env
        self.live = not self.fixture_args

    def start(self, args: list[str]) -> HelperProcess:
        cmd = [self.python, "-m", HELPER_MODULE, *args, *self.fixture_args]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        popen = subprocess.Popen(cmd, cwd=str(self.cwd), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                 env=self.env if self.env is not None else helper_environment(),
                                 creationflags=flags)
        return _SubprocessHelper(popen)


@dataclass(frozen=True)
class AuthSnapshot:
    state: str
    state_text: str
    configured: bool | None
    masked_account: str | None
    broker: str | None
    expected_expiry: str | None
    seconds_to_expiry: int | None
    verified: bool
    verified_at: str | None
    busy: bool
    operation: str | None
    last_code: str | None
    message: str | None
    guidance: str | None
    live_auth_enabled: bool
    supervisor_notice: str = m.SUPERVISOR_NOTICE
    market_data_note: str = m.MARKET_DATA_INDEPENDENCE_NOTE


@dataclass(frozen=True)
class MarketDataStatus:
    """Collector/market-data status from collector evidence only; never derived from the broker session."""

    state: str = "NOT_REPORTED"
    as_of: str | None = None
    detail: str | None = None


@dataclass(frozen=True)
class CollectorStatus:
    """Collector/supervisor process status from supervisor evidence only; never derived from session or feed."""

    state: str = "NOT_REPORTED"
    supervisor_state: str | None = None
    detail: str | None = None


@dataclass(frozen=True)
class ConnectivityOverview:
    broker_session: AuthSnapshot
    market_data: MarketDataStatus
    collector: CollectorStatus = CollectorStatus()
    note: str = m.MARKET_DATA_INDEPENDENCE_NOTE


def compose_overview(auth: AuthSnapshot, market_data: MarketDataStatus | None,
                     collector: CollectorStatus | None = None) -> ConnectivityOverview:
    return ConnectivityOverview(broker_session=auth, market_data=market_data or MarketDataStatus(),
                                collector=collector or CollectorStatus())


class AuthController:
    def __init__(self, launcher: HelperLauncher, *, clock: Callable[[], float] = time.monotonic,
                 login_timeout_seconds: int = 180, helper_grace_seconds: float = 30.0,
                 short_op_timeout_seconds: float = 30.0):
        self._launcher = launcher
        self._clock = clock
        self.login_timeout_seconds = int(login_timeout_seconds)
        self._grace = float(helper_grace_seconds)
        self._short_timeout = float(short_op_timeout_seconds)
        self.state = m.UNKNOWN
        self.configured: bool | None = None
        self.session: m.SessionStatus | None = None
        self.last_code: str | None = None
        self.message: str | None = None
        self.guidance: str | None = None
        self._proc: HelperProcess | None = None
        self._op: str | None = None
        self._deadline: float | None = None
        self._got_result = False
        self._listeners: list[Callable[[AuthSnapshot], None]] = []

    # ---- public API -------------------------------------------------------------------------------------------
    @property
    def busy(self) -> bool:
        return self._proc is not None

    def add_listener(self, callback: Callable[[AuthSnapshot], None]) -> None:
        self._listeners.append(callback)

    def live_auth_enabled(self) -> bool:
        return (not self._launcher.live) or gates.live_broker_auth_enabled()

    def refresh_status(self) -> bool:
        return self._start(OP_STATUS, ["status"], self._short_timeout, gated=False)

    def verify(self) -> bool:
        return self._start(OP_VERIFY, ["verify"], self._short_timeout)

    def connect(self, *, acknowledged: bool, allow_account_change: bool = False) -> bool:
        if not self.live_auth_enabled():
            return self._reject_live()
        if not acknowledged:
            return self._reject(m.NOT_ACKNOWLEDGED, m.SUPERVISOR_NOTICE)
        args = ["login", "--acknowledge-collector-restart", "--timeout-seconds", str(self.login_timeout_seconds)]
        if allow_account_change:
            args.append("--allow-account-change")
        return self._start(OP_LOGIN, args, self.login_timeout_seconds + self._grace, busy_state=m.CONNECTING)

    def disconnect(self, *, acknowledged: bool) -> bool:
        if not self.live_auth_enabled():
            return self._reject_live()
        if not acknowledged:
            return self._reject(m.NOT_ACKNOWLEDGED, m.SUPERVISOR_NOTICE)
        return self._start(OP_DISCONNECT, ["disconnect", "--acknowledge-collector-restart"], self._short_timeout,
                           busy_state=m.DISCONNECTING)

    def cancel(self) -> None:
        if self._proc is None:
            return
        self._proc.terminate()
        self._finish(m.CANCELLED, "Connection cancelled; the helper was stopped before storing a session.")

    def pump(self) -> AuthSnapshot:
        """Process pending helper output, exit and timeout. Call periodically (e.g. from a UI timer)."""
        proc = self._proc
        if proc is None:
            return self.snapshot()
        for line in proc.read_lines():
            if not line.strip():
                continue
            try:
                event = decode_line(line)
            except ProtocolViolation:
                proc.terminate()
                self._finish(m.PROTOCOL_VIOLATION, "A helper message failed validation and was discarded.",
                             failed=True)
                return self.snapshot()
            self._apply(event)
            if self._proc is None:
                return self.snapshot()
        if proc.returncode() is not None:
            for line in proc.read_lines():
                if line.strip():
                    try:
                        self._apply(decode_line(line))
                    except ProtocolViolation:
                        self._finish(m.PROTOCOL_VIOLATION, "A helper message failed validation and was discarded.",
                                     failed=True)
                        return self.snapshot()
                    if self._proc is None:
                        return self.snapshot()
            self._finish(m.HELPER_CRASHED, "The authentication helper exited without a result.", failed=True)
        elif self._deadline is not None and self._clock() >= self._deadline:
            proc.terminate()
            self._finish(m.HELPER_TIMEOUT, "The authentication helper timed out and was stopped.", failed=True)
        return self.snapshot()

    def wait(self, timeout_seconds: float = 30.0, interval: float = 0.05) -> AuthSnapshot:
        end = time.monotonic() + timeout_seconds
        while self._proc is not None and time.monotonic() < end:
            self.pump()
            if self._proc is not None:
                time.sleep(interval)
        return self.pump()

    def snapshot(self) -> AuthSnapshot:
        s = self.session
        return AuthSnapshot(
            state=self.state, state_text=m.STATE_TEXT.get(self.state, self.state), configured=self.configured,
            masked_account=s.masked_account if s else None, broker=s.broker if s else None,
            expected_expiry=s.expected_expiry if s else None, seconds_to_expiry=s.seconds_to_expiry if s else None,
            verified=bool(s.verified) if s else False, verified_at=s.verified_at if s else None, busy=self.busy,
            operation=self._op, last_code=self.last_code, message=self.message, guidance=self.guidance,
            live_auth_enabled=self.live_auth_enabled())

    # ---- internals --------------------------------------------------------------------------------------------
    def _notify(self) -> None:
        snap = self.snapshot()
        for cb in list(self._listeners):
            cb(snap)

    def _reject(self, code: str, message: str) -> bool:
        self.last_code = code
        self.message = message
        self.guidance = m.RECOVERY_GUIDANCE.get(code, "")
        if code == m.LIVE_AUTH_NOT_AUTHORISED:
            self.state = m.LIVE_AUTH_NOT_AUTHORISED
        self._notify()
        return False

    def _reject_live(self) -> bool:
        return self._reject(m.LIVE_AUTH_NOT_AUTHORISED,
                            "Live Zerodha authentication from the desktop is disabled pending owner approval.")

    def _start(self, op: str, args: list[str], timeout: float, *, gated: bool = True,
               busy_state: str | None = None) -> bool:
        if self._proc is not None:
            self.last_code = m.BUSY
            self.guidance = m.RECOVERY_GUIDANCE[m.BUSY]
            self._notify()
            return False
        if gated and not self.live_auth_enabled():
            return self._reject_live()
        try:
            proc = self._launcher.start(args)
        except Exception:
            self.state = m.FAILED
            return self._reject(m.HELPER_CRASHED, "The authentication helper could not be started.")
        self._proc = proc
        self._op = op
        self._deadline = self._clock() + timeout
        self._got_result = False
        self.last_code = None
        self.message = None
        self.guidance = None
        if busy_state is not None:
            self.state = busy_state
        self._notify()
        return True

    def _apply(self, event: dict) -> None:
        kind = event["event"]
        if kind == EVENT_STATE:
            st = event.get("state")
            if st in m.HELPER_PROGRESS_STATES or st == m.DISCONNECTING:
                self.state = st
                self.message = event.get("message")
                self._notify()
            return
        if kind == EVENT_STATUS:
            self._absorb(event)
            return
        if kind == EVENT_RESULT:
            self._absorb(event)
            self._got_result = True
            code = event.get("code") or m.HELPER_CRASHED
            self._finish(code, event.get("message"), guidance=event.get("guidance"), ok=bool(event.get("ok")))

    def _absorb(self, event: dict) -> None:
        if event.get("configured") is not None:
            self.configured = bool(event["configured"])
        if isinstance(event.get("session"), dict):
            self.session = m.SessionStatus.from_dict(event["session"])

    def _finish(self, code: str, message: str | None, *, guidance: str | None = None, ok: bool = False,
                failed: bool = False) -> None:
        release = getattr(self._proc, "release", None)
        if callable(release):
            release()
        self._proc = None
        self._op = None
        self._deadline = None
        self.last_code = code
        self.message = message
        self.guidance = guidance if guidance is not None else m.RECOVERY_GUIDANCE.get(code, "")
        configured = self.configured if self.configured is not None else True
        if ok:
            self.state = m.state_for_session(self.session, configured)
        elif failed:
            self.state = m.FAILED
        elif code == m.LIVE_AUTH_NOT_AUTHORISED:
            self.state = m.LIVE_AUTH_NOT_AUTHORISED
        elif code == m.CONFIG_MISSING:
            self.state = m.NOT_CONFIGURED
        elif code == m.SESSION_INVALID and self.session is not None and self.session.validity == m.SESSION_PRESENT:
            self.state = m.EXPIRED
        elif code in _UNCHANGED_SESSION_FAILURES or code == m.SESSION_INVALID:
            self.state = m.state_for_session(self.session, configured) if self.session else m.UNKNOWN
        else:
            self.state = m.FAILED
        self._notify()
