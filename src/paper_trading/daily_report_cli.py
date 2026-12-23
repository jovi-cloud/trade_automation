"""Command-line entry point for the L10.4.3 daily report.

P0.2 fail-closed: no operational database target is approved, so this CLI never reads the environment
for a database, never connects, and never persists. ``--persist-final`` is refused before any database
access. A caller that already holds a verified connection may pass it to ``main`` (test seam); the CLI
itself cannot select a target. The report never places orders, registers signals, or advances the runner.

    python -m src.paper_trading.daily_report_cli --session 2026-12-07
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date

import psycopg

from src.paper_trading.daily_report import build_report, format_report


def main(argv: list[str] | None = None, connection: psycopg.Connection | None = None) -> int:
    parser = argparse.ArgumentParser(description="NIFTY index-point shadow paper daily report (read-only).")
    parser.add_argument("--session", required=True, type=date.fromisoformat, help="session date, YYYY-MM-DD")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--persist-final", action="store_true",
                        help="refused until an operational database target is approved")
    args = parser.parse_args(argv)

    if args.persist_final:
        print("persistence REFUSED: no operational database target is approved; nothing was written",
              file=sys.stderr)
        return 2
    if connection is None:
        print("report REFUSED: no operational database target is approved; this CLI does not connect",
              file=sys.stderr)
        return 2
    report = build_report(connection, args.session)
    if args.json:
        print(json.dumps(report.to_payload(), indent=2, sort_keys=True))
    else:
        print(format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
