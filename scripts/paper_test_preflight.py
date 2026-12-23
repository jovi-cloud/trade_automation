"""Read-only preflight for the approved disposable database ``paper_test`` (127.0.0.1:55432).

Uses the existing fail-closed mechanism (``PAPER_L11_TEST_DSN`` via ``src.monitoring.paper_test_connection``).
Only SELECT statements run, in a read-only session. Writes nothing and applies no migration.
Prints only verified identity fields and schema presence. Never prints the DSN, a password or any credential.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.monitoring.db_target import DbTargetError  # noqa: E402
from src.monitoring.paper_test_connection import (  # noqa: E402
    PAPER_TEST_DSN_ENV,
    PaperTestTargetError,
    connect_paper_test,
)

EXPECTED_ROLE = "paper_test_admin"
EXPECTED_DATABASE = "paper_test"
EXPECTED_HOST = "127.0.0.1"
EXPECTED_PORT = 55432
OPTIONS_OBJECTS = ("options_candidates", "options_paper_trades", "options_trade_events", "options_trade_number_seq")

# Server-side address check. PostgreSQL's inet text form carries a netmask (for example "127.0.0.1/32"),
# so the address is normalised here: strip a single /32 (IPv4) or /128 (IPv6) host suffix, then require the
# exact expected address. Any other address, any other prefix length, or no address is refused.
_HOST_SUFFIXES = ("/32", "/128")


def server_address_is_expected(value) -> bool:
    """True only for exactly 127.0.0.1, optionally written with a host-length suffix (/32)."""
    if not isinstance(value, str):
        return False
    text = value.strip()
    for suffix in _HOST_SUFFIXES:
        if text.endswith(suffix):
            text = text[: -len(suffix)]
            break
    if "/" in text:
        return False
    try:
        import ipaddress

        return ipaddress.ip_address(text) == ipaddress.ip_address(EXPECTED_HOST)
    except ValueError:
        return False


def main() -> int:
    failures = []
    try:
        conn = connect_paper_test()
    except PaperTestTargetError as exc:
        print(f"PREFLIGHT FAILED (target): {exc}")
        return 1
    except DbTargetError as exc:
        print(f"PREFLIGHT FAILED (connection): {exc}")
        return 1
    except Exception as exc:  # noqa: BLE001 - report only the exception class, never the message
        print(f"PREFLIGHT FAILED (unexpected {type(exc).__name__}); no details printed")
        return 1

    try:
        conn.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        database, role, address, port, version = conn.execute(
            "SELECT current_database(), current_user, host(inet_server_addr()), inet_server_port(), version()"
        ).fetchone()

        print(f"{PAPER_TEST_DSN_ENV}: SET (value not shown)")
        print(f"database      : {database}")
        print(f"role          : {role}")
        print(f"server address: {address}")
        print(f"server port   : {port}")
        print(f"server version: {version.split(',')[0]}")

        if database != EXPECTED_DATABASE:
            failures.append("database is not paper_test")
        if role != EXPECTED_ROLE:
            failures.append(f"role is not {EXPECTED_ROLE}")
        if not server_address_is_expected(address) or int(port) != EXPECTED_PORT:
            failures.append("server address/port do not match 127.0.0.1:55432")

        present = [
            row[0] for row in conn.execute(
                "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relname = ANY(%s)",
                (list(OPTIONS_OBJECTS[:3]),),
            ).fetchall()
        ]
        seq_present = conn.execute("SELECT to_regclass('public.options_trade_number_seq') IS NOT NULL").fetchone()[0]
        print("options tables present:", ", ".join(sorted(present)) if present else "none")
        print("options sequence present:", "yes" if seq_present else "no")
        if present or seq_present:
            failures.append("migration 010 objects already exist; do not apply over them")

        table_count = conn.execute(
            "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relkind = 'r'"
        ).fetchone()[0]
        print(f"public base tables: {table_count} (names not listed here)")
    except Exception as exc:  # noqa: BLE001 - report only the exception class
        failures.append(f"read-only preflight query failed ({type(exc).__name__})")
    finally:
        conn.close()

    if failures:
        print("PREFLIGHT RESULT: FAILED")
        for item in failures:
            print(f" - {item}")
        return 1
    print("PREFLIGHT RESULT: PASSED (read-only; nothing written; migration 010 not applied)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
