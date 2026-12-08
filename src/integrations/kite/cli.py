"""Command-line entrypoint for local Kite Connect v3 authentication."""

import argparse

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
    args = parser.parse_args(argv)

    try:
        config = load_kite_config()
        service = KiteAuthService(config)
        if args.verify_only:
            profile = service.verify_stored_session()
            print(f"Kite Connect session is valid. {format_profile_summary(profile)}")
            return 0
        result = service.authenticate(timeout_seconds=args.timeout_seconds)
        print(f"{result.message} {format_profile_summary(result.profile)}")
        return 0
    except KiteAuthError as error:
        print(f"Kite Connect authentication failed: {error}")
        return 1
