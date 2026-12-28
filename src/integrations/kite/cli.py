"""Command-line entrypoint for local Kite Connect v3 authentication.

Login runs the same secure flow as the desktop helper (``src.broker_auth.helper.cmd_login``): a state-bound
callback on the exact registered path, token exchange, profile verification, session/expected/previous account
checks, and only then an atomic store followed by owner-only file protection. Verification is unchanged.
"""

import argparse
import os

from src.integrations.kite.auth import KiteAuthService
from src.integrations.kite.config import load_kite_config
from src.integrations.kite.errors import KiteAuthError


def format_profile_summary(profile):
    """Return non-sensitive profile summary lines (no secrets or tokens)."""
    exchanges = ", ".join(profile.exchanges) if profile.exchanges else "none"
    return (
        f"user_id={profile.user_id} "
        f"user_shortname={profile.user_shortname or 'N/A'} "
        f"broker={profile.broker or 'N/A'} "
        f"exchanges={exchanges}"
    )


def secure_login(*, timeout_seconds, allow_account_change=False, environ=None, out=print, fixture=None,
                 token_store=None):
    """Run the helper's verified login in-process and print masked, human-readable progress. Returns an exit code.

    ``fixture``/``token_store`` select the helper's synthetic mode (tests only: no network, temp storage).
    """
    from src.broker_auth import helper
    from src.broker_auth.protocol import EVENT_RESULT, EVENT_STATE, decode_line

    results = []

    def emit(line):
        event = decode_line(line)
        if event["event"] == EVENT_STATE:
            out(event["message"])
        elif event["event"] == EVENT_RESULT:
            results.append(event)

    argv = ["login", "--timeout-seconds", str(timeout_seconds), "--acknowledge-collector-restart"]
    if allow_account_change:
        argv.append("--allow-account-change")
    if fixture is not None:
        argv += ["--fixture", fixture, "--token-store", str(token_store)]
    args = helper.build_parser().parse_args(argv)
    ctx, early = helper._build_context(args, emit, os.environ if environ is None else environ)
    if ctx is None:
        out("Kite Connect authentication failed: configuration could not be prepared.")
        return 1
    if ctx.service is None:
        out("Kite Connect authentication failed: Kite API credentials are not configured.")
        return 1
    helper.cmd_login(ctx, timeout_seconds=timeout_seconds, allow_account_change=allow_account_change)
    result = results[-1] if results else {"ok": False, "message": "No result from the login flow."}
    session = result.get("session") or {}
    if result.get("ok"):
        out(f"Kite Connect authentication succeeded. account={session.get('masked_account') or '-'} "
            f"broker={session.get('broker') or '-'} expected_expiry={session.get('expected_expiry') or '-'} "
            f"file_protection={result.get('file_protection') or '-'}")
        return 0
    out(f"Kite Connect authentication failed ({result.get('code')}): {result.get('message')}")
    if result.get("guidance"):
        out(result["guidance"])
    return 1


def main(argv=None):
    """Authenticate locally or verify an existing session without printing secrets."""
    parser = argparse.ArgumentParser(
        prog="python -m src.integrations.kite",
        description="Authenticate with Zerodha Kite Connect v3 locally.",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify the locally stored access token without opening a browser.",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=int,
        default=180,
        help="Seconds to wait for the local OAuth callback (default 180).",
    )
    parser.add_argument(
        "--allow-account-change",
        action="store_true",
        help="Permit replacing a stored session that belongs to a different Zerodha account.",
    )
    args = parser.parse_args(argv)

    if not args.verify_only:
        return secure_login(timeout_seconds=args.timeout_seconds, allow_account_change=args.allow_account_change)
    try:
        config = load_kite_config()
        service = KiteAuthService(config)
        profile = service.verify_stored_session()
        print(f"Kite Connect session is valid. {format_profile_summary(profile)}")
        return 0
    except KiteAuthError as error:
        print(f"Kite Connect authentication failed: {error}")
        return 1
