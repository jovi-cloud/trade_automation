"""Owner-run: inspect (default) or restrict the stored Kite session file to the current Windows account.

    .\\.venv\\Scripts\\python.exe scripts\\protect_broker_session.py            # report only
    .\\.venv\\Scripts\\python.exe scripts\\protect_broker_session.py --apply    # remove inherited ACEs, owner-only

Uses the configured token-store path (default ``.kite/session.json``). It changes only the
file's ACL; it never reads, prints, moves or rewrites the file's contents. New logins through the desktop helper
or the CLI apply the same protection automatically.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.broker_auth.file_protection import inspect_protection, restrict_to_current_user  # noqa: E402


def _token_store_path() -> Path:
    from src.integrations.kite.config import DEFAULT_TOKEN_STORE_PATH

    try:
        from src.integrations.kite.config import load_kite_config

        return Path(load_kite_config().token_store_path)
    except Exception:  # noqa: BLE001 - credentials may be absent; the default path still applies
        return Path(DEFAULT_TOKEN_STORE_PATH)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect or restrict the Kite session file ACL.")
    parser.add_argument("--apply", action="store_true", help="Apply owner-only protection.")
    parser.add_argument("--path", type=Path, default=None, help="Override the token-store path.")
    args = parser.parse_args(argv)
    path = args.path or _token_store_path()
    before = inspect_protection(path)
    print(f"session file: {path}")
    print(f"current protection: {before.status} ({before.detail})")
    if not args.apply:
        print("report only; re-run with --apply to restrict the file to your account")
        return 0 if before.status != "NOT_PROTECTED" else 1
    after = restrict_to_current_user(path)
    print(f"after --apply: {after.status} ({after.detail})")
    return 0 if after.status == "PROTECTED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
