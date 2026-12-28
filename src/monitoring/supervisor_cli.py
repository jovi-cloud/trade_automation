"""CLI entrypoint for supervised NIFTY 50 collector monitoring and recovery (L10.3).

M3/M4A data compliance: the collector keeps Kite bars in process memory only, so supervising it
needs no PostgreSQL target, DSN or database readiness probe. The DSN is never passed to the child.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from src.integrations.kite.auth import KiteAuthService
from src.integrations.kite.config import load_kite_config
from src.integrations.kite.storage import LocalTokenStore
from src.market_data.calendar import DEFAULT_CALENDAR_PATH, NseMarketCalendar
from src.monitoring.alerts import JsonlAlertSink, StructuredLogAlertSink
from src.monitoring.errors import DuplicateCollectorError
from src.monitoring.health import OperationalFeedMonitor, OperationalHealthThresholds
from src.monitoring.recovery import RecoveryPolicy, SupervisorStartRefused
from src.operations.alert_dedup import DedupAlertManager
from src.operations.auth_probe import CachedAuthProbe
from src.operations.clock import ClockJumpDetector
from src.operations.supervisor_runtime import (
    AtomicSingleInstanceLock,
    GracefulSubprocessCollectorRunner,
    ResilientCollectorRecoverySupervisor,
)


EXIT_OK = 0
EXIT_DUPLICATE = 1
EXIT_NOT_READY = 3


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m src.monitoring.supervisor_cli",
        description="Supervise NSE:NIFTY 50 live collector with bounded recovery.",
    )
    parser.add_argument("--calendar-path", default=str(DEFAULT_CALENDAR_PATH))
    parser.add_argument("--status-log-path", default="logs/nifty_collector_status.jsonl")
    parser.add_argument("--alert-log-path", default="logs/nifty_monitoring_alerts.jsonl")
    parser.add_argument("--lock-path", default="logs/nifty_collector_supervisor.lock")
    parser.add_argument("--poll-seconds", type=float, default=5.0)
    parser.add_argument("--max-restarts", type=int, default=5)
    parser.add_argument("--stale-seconds", type=int, default=15)
    parser.add_argument("--status-interval-seconds", type=int, default=5)
    parser.add_argument("--state-path", default="logs/nifty_collector_supervisor_state.json")
    parser.add_argument("--auth-valid-cache-seconds", type=float, default=300.0)
    parser.add_argument("--auth-invalid-cache-seconds", type=float, default=60.0)
    parser.add_argument("--alert-reminder-seconds", type=float, default=900.0)
    parser.add_argument("--collector-stop-timeout-seconds", type=float, default=20.0)
    args = parser.parse_args(argv)

    config = load_kite_config()
    secrets = tuple(s for s in (config.api_key, config.api_secret) if s)
    calendar = NseMarketCalendar.from_json_file(Path(args.calendar_path))
    token_store = LocalTokenStore(config.token_store_path)
    auth_service = KiteAuthService(config, token_store=token_store)

    # Cached and bounded: an expired session is not re-verified every poll, and a network error
    # does not masquerade as an expired session (which would force a collector restart).
    auth_probe = CachedAuthProbe(
        auth_service.verify_stored_session,
        valid_ttl_seconds=args.auth_valid_cache_seconds,
        invalid_ttl_seconds=args.auth_invalid_cache_seconds,
    )

    alerts = DedupAlertManager(
        sinks=(
            StructuredLogAlertSink(secrets=secrets),
            JsonlAlertSink(args.alert_log_path, secrets=secrets),
        ),
        reminder_seconds=args.alert_reminder_seconds,
        episode_gap_seconds=max(30.0, 6 * args.poll_seconds),
    )
    monitor = OperationalFeedMonitor(
        calendar=calendar,
        thresholds=OperationalHealthThresholds(tick_stale_after_seconds=args.stale_seconds),
        alert_manager=alerts,
        db_probe=None,
        auth_probe=auth_probe,
    )
    runner = GracefulSubprocessCollectorRunner(
        status_log_path=args.status_log_path,
        calendar_path=args.calendar_path,
        stale_seconds=args.stale_seconds,
        status_interval_seconds=args.status_interval_seconds,
        graceful_timeout_seconds=args.collector_stop_timeout_seconds,
    )
    lock = AtomicSingleInstanceLock(args.lock_path)
    supervisor = ResilientCollectorRecoverySupervisor(
        runner=runner,
        monitor=monitor,
        lock=lock,
        alert_manager=alerts,
        policy=RecoveryPolicy(max_restart_attempts=args.max_restarts),
        readiness=None,
        clock=ClockJumpDetector(expected_interval_seconds=args.poll_seconds),
        auth_probe=auth_probe,
        state_path=Path(args.state_path),
    )

    try:
        supervisor.run_forever(poll_interval_seconds=args.poll_seconds)
    except SupervisorStartRefused as exc:
        print(f"[SUPERVISOR] REFUSED {exc.reason_code}: no collector launched", flush=True)
        return EXIT_NOT_READY
    except DuplicateCollectorError as exc:
        print(f"[SUPERVISOR] Refusing duplicate instance: {exc}", flush=True)
        return EXIT_DUPLICATE
    except KeyboardInterrupt:
        print("[SUPERVISOR] Interrupted; clean shutdown complete.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
