"""Read-only diagnosis of why PAPER_L11_TEST_DSN is refused. Opens NO connection.

Reports the first failing validation stage, using the same parser and rules as
src/monitoring/db_target.py. It prints only booleans, counts, lengths and parameter NAMES. It never
prints the DSN, a value, a password, or a parser error message (those can echo input).
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from psycopg.conninfo import conninfo_to_dict  # noqa: E402

from src.monitoring.db_target import (  # noqa: E402
    REQUIRED_DSN_KEYS,
    UNSUPPORTED_DSN_KEYS,
    _tokenised_keywords,
    DbTargetError,
)

NAME = "PAPER_L11_TEST_DSN"
TARGET = {"dbname": "paper_test", "host": "127.0.0.1", "port": "55432"}


def main() -> int:
    raw = os.environ.get(NAME)
    if not raw:
        print(f"{NAME}: MISSING in this shell. Set it in this same terminal first.")
        return 1

    print(f"{NAME}: SET (value not shown)")
    print(f"length (characters)       : {len(raw)}")
    print(f"leading/trailing whitespace: {raw != raw.strip()}")
    print(f"contains newline          : {('\n' in raw) or ('\r' in raw)}")
    quote_chars = ('"', "'")
    wrapped = raw[:1] in quote_chars and raw[-1:] == raw[:1]
    print(f"wrapped in quote chars    : {wrapped}")
    print(f"URI form (postgresql:// or postgres://): {raw.lower().startswith(('postgresql://', 'postgres://'))}")
    print(f"contains '=' pairs        : {'=' in raw}")

    stage = None
    try:
        parts = conninfo_to_dict(raw)
    except Exception as exc:  # noqa: BLE001 - class name only; messages may echo the input
        print(f"stage 2 conninfo_to_dict   : FAIL ({type(exc).__name__})")
        return 2
    print("stage 2 conninfo_to_dict   : ok")
    print(f"parameter names found      : {sorted(parts)}")

    try:
        keywords = _tokenised_keywords(raw, NAME)
    except DbTargetError:
        print("stage 3 tokeniser          : FAIL (unreadable text left over; not a keyword=value string)")
        return 3
    print("stage 3 tokeniser          : ok")

    repeated = sorted({k for k in keywords if keywords.count(k) > 1})
    if repeated:
        print(f"stage 4 duplicates         : FAIL (repeated names: {repeated})")
        return 4
    if set(keywords) != set(parts):
        print("stage 4 keyword agreement  : FAIL (parser and tokeniser disagree)")
        return 4
    print("stage 4 duplicates/agreement: ok")

    unsupported = sorted(UNSUPPORTED_DSN_KEYS & set(parts))
    if unsupported:
        print(f"stage 5 unsupported names  : FAIL ({unsupported})")
        return 5
    missing = [k for k in REQUIRED_DSN_KEYS if not parts.get(k)]
    if missing:
        print(f"stage 6 required names     : FAIL (missing or empty: {missing})")
        return 6
    print("stage 5-6 names             : ok (all required names present and non-empty)")

    for key, expected in TARGET.items():
        print(f"target {key:<6} matches      : {str(parts.get(key)) == expected}")
    if any(str(parts.get(k)) != v for k, v in TARGET.items()):
        print("stage 7 target             : FAIL (dbname/host/port do not equal the approved target)")
        return 7
    print("stage 7 target             : ok")
    print("RESULT: all DSN-format stages pass (no connection attempted)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
