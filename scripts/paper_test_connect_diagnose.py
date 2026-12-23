"""Read-only diagnosis of a failed paper_test connection. Performs the same connect call as the preflight.

Prints only: the exception class, the SQLSTATE, the libpq message with the password (and the whole DSN,
if it appears) redacted, the psycopg/libpq versions, and the NAMES of PostgreSQL environment variables that
are present (never their values). Runs a single SELECT on success. Writes nothing.
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psycopg  # noqa: E402
from psycopg.conninfo import conninfo_to_dict  # noqa: E402

from src.monitoring.paper_test_connection import (  # noqa: E402
    PAPER_TEST_DSN_ENV,
    PAPER_TEST_TARGET,
    check_dsn_target,
)
from src.monitoring.db_target import check_ambient_libpq_environment  # noqa: E402


def _redact(text: str, raw: str, password: str | None) -> str:
    if raw:
        text = text.replace(raw, "<DSN redacted>")
    if password:
        text = text.replace(password, "<password redacted>")
    return text


def main() -> int:
    raw = os.environ.get(PAPER_TEST_DSN_ENV)
    if not raw:
        print(f"{PAPER_TEST_DSN_ENV}: MISSING in this shell")
        return 1
    print(f"{PAPER_TEST_DSN_ENV}: SET (value not shown)")
    print(f"psycopg {psycopg.__version__}, libpq {psycopg.pq.version()}")
    pg_names = sorted(k for k in os.environ if k.upper().startswith("PG"))
    print(f"PostgreSQL environment variable NAMES present: {pg_names or 'none'}")

    try:
        check_dsn_target(raw)
    except Exception as exc:  # noqa: BLE001 - class only
        print(f"target check: FAIL ({type(exc).__name__})")
        return 2
    print("target check: ok (no connection yet)")

    password = None
    try:
        password = conninfo_to_dict(raw).get("password")
    except Exception:  # noqa: BLE001
        pass

    try:
        conn = psycopg.connect(raw, autocommit=True, connect_timeout=5)
    except psycopg.Error as exc:
        print(f"connect: FAIL class={type(exc).__name__} sqlstate={getattr(exc, 'sqlstate', None)}")
        message = str(exc).strip().splitlines()
        for line in message[:4]:
            print("  libpq: " + _redact(line, raw, password))
        return 3

    try:
        row = conn.execute(
            "SELECT current_database(), current_user, host(inet_server_addr()), inet_server_port()"
        ).fetchone()
        print(f"connect: ok database={row[0]} role={row[1]} address={row[2]} port={row[3]}")
        print("(read-only SELECT only; nothing written)")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
