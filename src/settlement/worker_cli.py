"""QORVEX settlement worker: verifies stored NIFTY candles against timed, read-only Kite historical fetches.

Separate process (not the collector, not the engine). Writes only the migration-012 tables, under a
PostgreSQL advisory lock so at most one worker runs. Starting it is an activation step that needs approval.

Exit codes: 0 completed, 2 Kite session expired/unavailable, 3 another worker holds the lock,
4 too many consecutive errors, 5 migration 012 not applied, 6 stop file present, 7 configuration error.

    python -m src.settlement.worker_cli --dry-run --once     # read-only: no database writes
    python -m src.settlement.worker_cli                      # production loop (after migration 012)
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, time as dtime
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

from src.settlement.policy import load_settlement_policy
from src.settlement.reconciliation import InMemorySettlementStore, SettlementReconciler, StoredBar
from src.settlement.verifier import SettlementFetchFatal

IST = ZoneInfo("Asia/Kolkata")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
POLICY_PATH = PROJECT_ROOT / "config" / "operator" / "settlement_policy.json"
DEFAULT_STOP_FILE = PROJECT_ROOT / "data" / "settlement_worker.STOP"

EXIT_OK, EXIT_SESSION, EXIT_LOCKED, EXIT_ERRORS, EXIT_SCHEMA, EXIT_STOPPED, EXIT_CONFIG = 0, 2, 3, 4, 5, 6, 7


def _emit(record: dict) -> None:
    print(json.dumps(record, default=str), flush=True)


def _wait(seconds: float, *, sleep: Callable[[float], None], stop_file: Path | None, step: float = 1.0) -> bool:
    """Sleep in short steps; True as soon as the stop file appears."""
    remaining = float(seconds)
    while remaining > 0:
        if stop_file is not None and stop_file.exists():
            return True
        chunk = min(step, remaining)
        sleep(chunk)
        remaining -= chunk
    return stop_file is not None and stop_file.exists()


def run_worker(
    reconciler: SettlementReconciler,
    *,
    clock: Callable[[], datetime],
    sleep: Callable[[float], None],
    interval_seconds: float = 30.0,
    eod_recheck_at: dtime = dtime(15, 50),
    stop_at: dtime = dtime(16, 15),
    max_consecutive_errors: int = 10,
    max_backoff_seconds: float = 300.0,
    stop_file: Path | None = None,
    emit: Callable[[dict], None] = _emit,
) -> int:
    from src.settlement.pg import SettlementLockLost

    errors = 0
    backoff = 0.0
    rechecked = False
    try:
        while True:
            now = clock().astimezone(IST)
            if stop_file is not None and stop_file.exists():
                emit({"event": "stop", "reason": "stop_file", "at": now})
                return EXIT_STOPPED
            if now.time() >= stop_at:
                emit({"event": "stop", "reason": "session_window_ended", "at": now})
                return EXIT_OK
            recheck = not rechecked and now.time() >= eod_recheck_at
            try:
                report = reconciler.run_cycle(recheck_settled=recheck)
            except SettlementFetchFatal as exc:
                emit({"event": "stop", "reason": "kite_session", "detail": str(exc), "at": clock()})
                return EXIT_SESSION
            except Exception as exc:  # noqa: BLE001 - counted; worker stops after repeated failures
                errors += 1
                emit({"event": "cycle_error", "error": type(exc).__name__, "consecutive": errors, "at": clock()})
                if errors >= max_consecutive_errors:
                    emit({"event": "stop", "reason": "consecutive_errors", "at": clock()})
                    return EXIT_ERRORS
                if _wait(min(max_backoff_seconds, interval_seconds * (2 ** errors)), sleep=sleep, stop_file=stop_file):
                    continue
                try:
                    if reconciler.recover():
                        emit({"event": "reconnected", "at": clock()})
                except SettlementLockLost as lost:
                    emit({"event": "stop", "reason": "lock_lost", "detail": str(lost), "at": clock()})
                    return EXIT_LOCKED
                except Exception as rexc:  # noqa: BLE001 - retried on the next error
                    emit({"event": "reconnect_failed", "error": type(rexc).__name__, "at": clock()})
                continue
            errors = 0
            rechecked = rechecked or recheck
            if report.backoff_requested:
                backoff = min(max_backoff_seconds, backoff * 2 if backoff else interval_seconds * 2)
            else:
                backoff = 0.0
            emit({"event": "cycle", **report.summary(), "next_delay_s": backoff or interval_seconds})
            _wait(backoff or interval_seconds, sleep=sleep, stop_file=stop_file)
    except KeyboardInterrupt:
        emit({"event": "stop", "reason": "interrupted", "at": clock()})
        return EXIT_STOPPED


class _ReadOnlyBarsStore(InMemorySettlementStore):
    """Dry run: reads market_bars through a read-only connection; everything else stays in memory."""

    def __init__(self, conn: Any) -> None:
        super().__init__()
        self._conn = conn

    def read_market_bars(self, symbol: str, timeframe: str, start: datetime, end: datetime) -> list[StoredBar]:
        from src.settlement.pg import read_market_bars

        return read_market_bars(self._conn, symbol, timeframe, start, end)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--once", action="store_true", help="run a single cycle and exit")
    parser.add_argument("--recheck", action="store_true", help="with --once: re-observe SETTLED candles")
    parser.add_argument("--dry-run", action="store_true", help="read-only: no database writes")
    parser.add_argument("--interval", type=float, default=30.0)
    parser.add_argument("--stop-file", type=Path, default=DEFAULT_STOP_FILE)
    args = parser.parse_args(argv)

    import time

    from src.monitoring.nifty_ops_connection import NiftyOpsTargetError, connect_nifty_ops
    from src.settlement.kite_fetcher import KiteHistoricalFetcher, build_kite_client
    from src.settlement.pg import PostgresSettlementStore, SettlementSchemaMissing

    policy_result = load_settlement_policy(POLICY_PATH)
    _emit({"event": "start", "dry_run": args.dry_run, "policy_status": policy_result.status,
           "policy_fingerprint": policy_result.fingerprint, "at": datetime.now(IST)})

    def clock() -> datetime:
        return datetime.now(IST)

    try:
        conn = connect_nifty_ops(autocommit=args.dry_run)
    except NiftyOpsTargetError as exc:
        _emit({"event": "stop", "reason": "configuration", "detail": str(exc)})
        return EXIT_CONFIG
    store: Any = None
    try:
        if args.dry_run:
            conn.execute("SET default_transaction_read_only = on")
            store = _ReadOnlyBarsStore(conn)
        else:
            store = PostgresSettlementStore(conn, connect_fn=lambda: connect_nifty_ops(autocommit=False))
            try:
                store.require_schema()
            except SettlementSchemaMissing as exc:
                _emit({"event": "stop", "reason": "schema_missing", "detail": str(exc)})
                return EXIT_SCHEMA
            if not store.try_lock():
                _emit({"event": "stop", "reason": "another_worker_holds_lock"})
                return EXIT_LOCKED
            _emit({"event": "schema", "canonical_versions": store.canonical_enabled})
        try:
            fetcher = KiteHistoricalFetcher(build_kite_client(), clock=clock)
        except SettlementFetchFatal as exc:
            _emit({"event": "stop", "reason": "kite_session", "detail": str(exc)})
            return EXIT_SESSION
        reconciler = SettlementReconciler(store=store, fetcher=fetcher, clock=clock, policy=policy_result.policy)
        if args.once:
            try:
                report = reconciler.run_cycle(recheck_settled=args.recheck)
            except SettlementFetchFatal as exc:
                _emit({"event": "stop", "reason": "kite_session", "detail": str(exc)})
                return EXIT_SESSION
            _emit({"event": "cycle", **report.summary(), "historical_calls": fetcher.calls})
            return EXIT_OK
        return run_worker(reconciler, clock=clock, sleep=time.sleep, interval_seconds=args.interval,
                          stop_file=args.stop_file)
    finally:
        if isinstance(store, PostgresSettlementStore):
            store.close()
        else:
            conn.close()


if __name__ == "__main__":
    sys.exit(main())
