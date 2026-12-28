"""Secure Zerodha authentication helper process (M4.0).

Run as ``python -m src.broker_auth.helper <command>``. This process is the only place the Kite API secret is loaded;
the desktop UI launches it and reads masked JSON-lines events from stdout. It reuses the existing CLI auth
components (KiteAuthService, KiteCallbackServer, LocalTokenStore) by import only.

Order of a login: localhost callback -> browser -> single-use token exchange -> profile verification -> account
identity check -> atomic store. The session is persisted only after the profile is verified and the account matches,
so a half-verified token never reaches the shared session file that the collector supervisor watches.

Live (non-fixture) login, verification and disconnect are disabled until a separate owner approval: they change the
shared session file or contact Zerodha, and a valid stored session can trigger collector recovery.
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from src.broker_auth import gates
from src.broker_auth import models as m
from src.broker_auth.callback import REASON_STATE_MISMATCH, StateBoundCallbackServer, login_url_with_state, new_state
from src.broker_auth.file_protection import PROTECTED, ProtectionResult, restrict_to_current_user
from src.broker_auth.protocol import EVENT_RESULT, EVENT_STATE, EVENT_STATUS, ProtocolViolation, encode_event

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
EXIT_NOT_AUTHORISED = 4
EXIT_NOT_ACKNOWLEDGED = 5

COMMANDS = ("status", "verify", "login", "disconnect")
MUTATING_COMMANDS = ("login", "disconnect")
EXPECTED_ACCOUNT_ENV = "KITE_EXPECTED_USER_ID"


@dataclass
class HelperContext:
    token_store: object
    service: object | None
    callback_server_factory: Callable | None
    browser_opener: Callable | None
    emit_line: Callable[[str], None]
    config: object | None = None
    secrets: tuple[str, ...] = ()
    expected_user_id: str | None = None
    now: Callable[[], datetime] = field(default=lambda: datetime.now(timezone.utc))
    protect_file: Callable[[Path], ProtectionResult] = field(default=restrict_to_current_user)

    def emit(self, event: dict) -> None:
        try:
            line = encode_event(event, self.secrets)
        except ProtocolViolation:
            line = encode_event({"event": EVENT_RESULT, "ok": False, "code": m.PROTOCOL_VIOLATION,
                                 "message": "An internal message was suppressed by the secret filter.",
                                 "guidance": m.RECOVERY_GUIDANCE[m.PROTOCOL_VIOLATION]})
        self.emit_line(line)

    def state(self, state: str) -> None:
        self.emit({"event": EVENT_STATE, "state": state, "message": m.STATE_TEXT[state]})

    def result(self, code: str, *, message: str | None = None, session: m.SessionStatus | None = None,
               configured: bool | None = None, file_protection: str | None = None,
               remote_revoked: bool | None = None) -> int:
        ok = code == m.OK
        event = {"event": EVENT_RESULT, "ok": ok, "code": code,
                 "message": message or ("Completed." if ok else "Operation failed."),
                 "guidance": m.RECOVERY_GUIDANCE.get(code, "")}
        if session is not None:
            event["session"] = session.to_dict()
        if configured is not None:
            event["configured"] = configured
        if file_protection is not None:
            event["file_protection"] = file_protection
        if remote_revoked is not None:
            event["remote_revoked"] = remote_revoked
        self.emit(event)
        return EXIT_OK if ok else EXIT_FAILED


def _error_code(exc: BaseException) -> str:
    # Classified by class name so a reloaded src.integrations.kite.errors module cannot defeat isinstance checks.
    names = {cls.__name__ for cls in type(exc).__mro__}
    if "KiteConfigError" in names:
        return m.CONFIG_MISSING
    if "KiteCallbackError" in names:
        text = str(exc)
        if "Could not bind" in text:
            return m.CALLBACK_PORT_IN_USE
        if "Timed out" in text:
            return m.CALLBACK_TIMEOUT
        return m.CANCELLED
    if "KiteTokenExchangeError" in names:
        return m.TOKEN_EXCHANGE_FAILED
    if "KiteNetworkError" in names:
        return m.NETWORK_ERROR
    if "KiteSessionExpiredError" in names:
        return m.SESSION_INVALID
    if "KiteProfileError" in names:
        return m.PROFILE_FAILED
    return m.STORE_ERROR


def _read_session_status(ctx: HelperContext) -> m.SessionStatus:
    """Offline status from token-store metadata. The token value never leaves this function."""
    try:
        session = ctx.token_store.load()
    except Exception:
        return m.SessionStatus(validity=m.SESSION_CORRUPT)
    if session is None:
        return m.SessionStatus(validity=m.SESSION_MISSING)
    return m.SessionStatus.from_metadata(user_id=session.user_id, broker=session.broker,
                                         created_at=session.created_at, api_key_hint=session.api_key_hint,
                                         now=ctx.now())


def cmd_status(ctx: HelperContext) -> int:
    status = _read_session_status(ctx)
    configured = ctx.config is not None
    ctx.emit({"event": EVENT_STATUS, "configured": configured, "session": status.to_dict(),
              "state": m.state_for_session(status, configured)})
    return ctx.result(m.OK, session=status, configured=configured, message="Status read from local session metadata.")


def cmd_verify(ctx: HelperContext) -> int:
    if ctx.service is None:
        return ctx.result(m.CONFIG_MISSING, configured=False)
    status = _read_session_status(ctx)
    if status.validity != m.SESSION_PRESENT:
        code = m.STORE_ERROR if status.validity == m.SESSION_CORRUPT else m.SESSION_INVALID
        return ctx.result(code, session=status, configured=True)
    ctx.state(m.VERIFYING)
    try:
        session = ctx.token_store.load()
        profile = ctx.service.verify_profile(session.access_token)
    except Exception as exc:
        return ctx.result(_error_code(exc), session=status, configured=True)
    if session.user_id and profile.user_id != session.user_id:
        return ctx.result(m.ACCOUNT_MISMATCH, session=status, configured=True)
    verified = replace(status, verified=True, verified_at=ctx.now().astimezone(m.IST).isoformat(timespec="seconds"))
    return ctx.result(m.OK, session=verified, configured=True, message="Zerodha account profile verified.")


def cmd_login(ctx: HelperContext, *, timeout_seconds: int, allow_account_change: bool) -> int:
    if ctx.service is None or ctx.config is None:
        return ctx.result(m.CONFIG_MISSING, configured=False)
    previous = _read_session_status(ctx)
    try:
        previous_session = ctx.token_store.load()
    except Exception:
        previous_session = None
    previous_user = previous_session.user_id if previous_session is not None else None
    cfg = ctx.config
    state = new_state()
    ctx.secrets = ctx.secrets + (state,)
    try:
        server = ctx.callback_server_factory(host=cfg.callback_host, port=cfg.callback_port,
                                             callback_path=cfg.callback_path, state=state)
        with server:
            login_url = login_url_with_state(ctx.service.get_login_url(), state)
            ctx.state(m.AWAITING_BROWSER)
            ctx.browser_opener(login_url)
            callback = server.wait_for_callback(timeout_seconds=timeout_seconds)
        if callback is None or callback.status != "success" or not callback.request_token:
            message = ("The browser redirect did not carry this login's state; session not stored."
                       if callback is not None and callback.reason == REASON_STATE_MISMATCH else None)
            return ctx.result(m.CANCELLED, session=previous, configured=True, message=message)
        ctx.state(m.EXCHANGING)
        session = ctx.service.exchange_request_token(callback.request_token)
        ctx.secrets = ctx.secrets + (session.access_token,)
        ctx.state(m.VERIFYING)
        profile = ctx.service.verify_profile(session.access_token)
    except Exception as exc:
        return ctx.result(_error_code(exc), session=previous, configured=True)

    if session.user_id and profile.user_id != session.user_id:
        return ctx.result(m.ACCOUNT_MISMATCH, session=previous, configured=True,
                          message="Profile account differs from the session account; session not stored.")
    if ctx.expected_user_id and profile.user_id != ctx.expected_user_id:
        return ctx.result(m.ACCOUNT_MISMATCH, session=previous, configured=True,
                          message="Account is not the one expected for this desk; session not stored.")
    if previous_user and previous_user != profile.user_id and not allow_account_change:
        return ctx.result(m.ACCOUNT_MISMATCH, session=previous, configured=True,
                          message="A session for a different account is stored; account change not confirmed.")
    ctx.state(m.STORING)
    try:
        ctx.token_store.save(session)
    except Exception:
        return ctx.result(m.STORE_ERROR, session=previous, configured=True)
    protection = ctx.protect_file(ctx.token_store.path)
    stored = m.SessionStatus.from_metadata(user_id=profile.user_id, broker=session.broker or profile.broker,
                                           created_at=session.created_at, api_key_hint=session.api_key_hint,
                                           now=ctx.now())
    stored = replace(stored, verified=True, verified_at=ctx.now().astimezone(m.IST).isoformat(timespec="seconds"))
    note = "" if protection.status == PROTECTED else (
        " Warning: the session file could not be restricted to your Windows account; see the recovery guide.")
    return ctx.result(m.OK, session=stored, configured=True, file_protection=protection.status,
                      message="Connected to Zerodha. Market-data status is reported separately by the collector."
                              + note)


def _revoke_remote(ctx: HelperContext, session) -> bool:
    """DELETE /session/token for the stored access token. True only when Zerodha confirms."""
    if ctx.service is None or ctx.config is None or session is None:
        return False
    try:
        kite = ctx.service._kite_factory(ctx.config.api_key)
        kite.set_access_token(session.access_token)
        return bool(kite.invalidate_access_token(session.access_token))
    except Exception:
        return False


def cmd_disconnect(ctx: HelperContext) -> int:
    ctx.state(m.DISCONNECTING)
    try:
        session = ctx.token_store.load()
    except Exception:
        session = None
    if session is not None:
        ctx.secrets = ctx.secrets + (session.access_token,)
    revoked = _revoke_remote(ctx, session)
    try:
        ctx.token_store.clear()
    except Exception:
        return ctx.result(m.STORE_ERROR, configured=ctx.config is not None, remote_revoked=revoked)
    if session is None:
        message = "No local Zerodha session was stored; nothing to revoke."
    elif revoked:
        message = "Zerodha confirmed the API session was revoked and the local session was removed."
    else:
        message = ("Local Zerodha session removed, but Zerodha did not confirm revocation; the API session may stay "
                   "valid until the next daily expiry. Log out from Kite web to end it now.")
    return ctx.result(m.OK, session=m.SessionStatus(validity=m.SESSION_MISSING), configured=ctx.config is not None,
                      message=message, remote_revoked=revoked)


def _expected_user_id(environ) -> str | None:
    value = environ.get(EXPECTED_ACCOUNT_ENV)
    if value:
        return value.strip() or None
    try:
        from dotenv import dotenv_values
        from src.integrations.kite.config import DEFAULT_ENV_PATH
        if DEFAULT_ENV_PATH.is_file():
            return (dotenv_values(DEFAULT_ENV_PATH).get(EXPECTED_ACCOUNT_ENV) or "").strip() or None
    except Exception:
        return None
    return None


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m src.broker_auth.helper",
                                description="Secure Zerodha authentication helper (emits masked JSON lines).")
    p.add_argument("command", choices=COMMANDS)
    p.add_argument("--timeout-seconds", type=int, default=180)
    p.add_argument("--acknowledge-collector-restart", action="store_true",
                   help="Required for login/disconnect: the supervisor may start or restart the collector.")
    p.add_argument("--allow-account-change", action="store_true")
    p.add_argument("--fixture", choices=None, default=None, help="Synthetic scenario (no network, temp storage).")
    p.add_argument("--token-store", default=None, help="Fixture mode only: temporary token-store path.")
    return p


def _build_context(args, emit_line: Callable[[str], None], environ) -> tuple[HelperContext | None, int | None]:
    from src.integrations.kite.auth import KiteAuthService
    from src.integrations.kite.config import KiteAuthConfig, load_kite_config
    from src.integrations.kite.storage import LocalTokenStore

    if args.fixture is not None:
        from src.broker_auth import fixtures as fx
        if args.fixture not in fx.SCENARIOS or not args.token_store:
            return None, EXIT_USAGE
        store_path = Path(args.token_store)
        probe = HelperContext(token_store=None, service=None, callback_server_factory=None, browser_opener=None,
                              emit_line=emit_line)
        if not fx.is_safe_fixture_path(store_path):
            return None, probe.result(m.FIXTURE_PATH_REFUSED)
        port = fx.free_local_port()
        config = KiteAuthConfig(api_key=fx.FIXTURE_API_KEY, api_secret=fx.FIXTURE_API_SECRET, callback_port=port,
                                token_store_path=store_path)
        store = LocalTokenStore(store_path)
        service = KiteAuthService(config, token_store=store,
                                  kite_factory=fx.kite_factory(args.fixture, config.redirect_url))
        return HelperContext(token_store=store, service=service, callback_server_factory=StateBoundCallbackServer,
                             browser_opener=fx.browser_opener(args.fixture, config.redirect_url),
                             emit_line=emit_line, config=config,
                             secrets=(fx.FIXTURE_API_SECRET, fx.FIXTURE_REQUEST_TOKEN),
                             expected_user_id=environ.get(EXPECTED_ACCOUNT_ENV) or None), None

    if args.token_store:
        return None, EXIT_USAGE
    from src.integrations.kite.config import DEFAULT_TOKEN_STORE_PATH
    try:
        config = load_kite_config()
    except Exception:
        config = None
    store = LocalTokenStore(config.token_store_path if config is not None else DEFAULT_TOKEN_STORE_PATH)
    if config is None:
        return HelperContext(token_store=store, service=None, callback_server_factory=None, browser_opener=None,
                             emit_line=emit_line), None
    import webbrowser
    return HelperContext(token_store=store, service=KiteAuthService(config, token_store=store),
                         callback_server_factory=StateBoundCallbackServer, browser_opener=webbrowser.open,
                         emit_line=emit_line, config=config, secrets=(config.api_secret,),
                         expected_user_id=_expected_user_id(environ)), None


def main(argv: list[str] | None = None, *, emit_line: Callable[[str], None] | None = None,
         environ=None) -> int:
    environ = os.environ if environ is None else environ
    if emit_line is None:
        def emit_line(line: str) -> None:
            sys.stdout.write(line + "\n")
            sys.stdout.flush()
    try:
        args = build_parser().parse_args(argv)
    except SystemExit:
        return EXIT_USAGE
    gate = HelperContext(token_store=None, service=None, callback_server_factory=None, browser_opener=None,
                         emit_line=emit_line)
    live = args.fixture is None
    if live and args.command != "status" and not gates.live_broker_auth_enabled():
        gate.result(m.LIVE_AUTH_NOT_AUTHORISED,
                    message="Live Zerodha authentication from the desktop is disabled pending owner approval.")
        return EXIT_NOT_AUTHORISED
    if args.command in MUTATING_COMMANDS and not args.acknowledge_collector_restart:
        gate.result(m.NOT_ACKNOWLEDGED, message=m.SUPERVISOR_NOTICE)
        return EXIT_NOT_ACKNOWLEDGED

    ctx, early = _build_context(args, emit_line, environ)
    if ctx is None:
        return early if early is not None else EXIT_USAGE
    try:
        if args.command == "status":
            return cmd_status(ctx)
        if args.command == "verify":
            return cmd_verify(ctx)
        if args.command == "login":
            return cmd_login(ctx, timeout_seconds=args.timeout_seconds, allow_account_change=args.allow_account_change)
        return cmd_disconnect(ctx)
    except Exception as exc:
        sys.stderr.write(f"[broker_auth.helper] unexpected {type(exc).__name__}\n")
        return ctx.result(m.HELPER_CRASHED)


if __name__ == "__main__":
    raise SystemExit(main())
