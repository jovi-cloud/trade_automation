"""P0.3 supervisor readiness and bounded recovery: pure fakes only.

No database, no .env, no subprocess, no live feed. This module must not import anything that reaches
src.database.connection (that module loads .env at import time).
"""

from __future__ import annotations

import contextlib
import io
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import psycopg

from src.market_data.session import IST
from src.monitoring import supervisor_cli
from src.monitoring.alerts import ALERT_RECOVERY_FAILED, AlertManager, NullExternalAlertAdapter
from src.monitoring.db_target import IDENTITY_SQL
from src.monitoring.lock import SingleInstanceCollectorLock
from src.monitoring.nifty_ops_connection import NIFTY_OPS_DSN_ENV, NIFTY_OPS_TARGET
from src.monitoring.paper_test_connection import PAPER_TEST_TARGET
from src.monitoring.recovery import (
    RECOVERY_BACKOFF_WAIT,
    RECOVERY_FAILED,
    RECOVERY_MONITORING,
    RECOVERY_WAITING_FOR_DB,
    CollectorRecoverySupervisor,
    RecoveryPolicy,
    SupervisorStartRefused,
)
from src.monitoring.supervisor_readiness import (
    REASON_DB_UNAVAILABLE,
    REASON_IDENTITY_REFUSED,
    REASON_MISSING_OPS_DSN,
    REASON_NO_APPROVED_TARGET,
    REASON_NOT_CONNECTABLE,
    REASON_PROBE_TIMEOUT,
    REASON_READY,
    DatabaseReadiness,
    Readiness,
    operational_target,
)

PAPER_TEST = ("paper_test", "127.0.0.1", 55432)
TRADING_DESK = ("trading_desk", "127.0.0.1", 5432)
T0 = datetime(2099, 3, 2, 10, 0, 0, tzinfo=IST)  # a day with no market session in these fakes


class _Conn:
    """A fake psycopg connection: records statements and close(); never touches a network."""

    def __init__(self, identity=PAPER_TEST, select_rows=True):
        self.identity = identity
        self.select_rows = select_rows
        self.statements: list[str] = []
        self.closed = False

    def cursor(self):
        return _Cursor(self)

    def close(self):
        self.closed = True


class _Cursor:
    def __init__(self, conn):
        self.conn = conn
        self._last = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.conn.statements.append(sql)
        self._last = sql

    def fetchone(self):
        if self._last == IDENTITY_SQL:
            return self.conn.identity
        return (1,) if self.conn.select_rows else None


class _Lock:
    def __init__(self):
        self.acquires = 0
        self.releases = 0

    def acquire(self):
        self.acquires += 1

    def release(self):
        self.releases += 1


class _Runner:
    """Collector process fake. ``events`` records launches and stops in order."""

    def __init__(self, events=None):
        self.alive = False
        self.starts = 0
        self.stops = 0
        self.summary = {}
        self.events = events if events is not None else []

    def start(self):
        self.starts += 1
        self.alive = True
        self.events.append("launch")

    def is_alive(self):
        return self.alive

    def stop(self):
        self.stops += 1
        self.alive = False

    def fresh_status_summary(self):
        # These tests use a single current summary; it is treated as launch-scoped evidence.
        return self.summary

    def latest_status_summary(self):
        return self.summary


class _Monitor:
    """Health fake: database availability and operational health are set by the test."""

    def __init__(self):
        self.db = True
        self.healthy = True

    def assess(self, *, collector_summary, collector_alive, now=None):
        return SimpleNamespace(
            auth_valid=True,
            reconciliation_session_expired=False,
            db_available=self.db,
            is_operational_healthy=bool(self.healthy and self.db and collector_alive),
            is_market_open=False,
            feed_overall_state="MARKET_CLOSED",
        )


class _Ready:
    """Readiness callable whose answer the test controls."""

    def __init__(self, ready=True, code=REASON_READY):
        self.ready = ready
        self.code = code
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return Readiness(self.ready, self.code, "")


def _supervisor(*, readiness=None, policy=None, events=None):
    runner = _Runner(events)
    monitor = _Monitor()
    lock = _Lock()
    alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
    sup = CollectorRecoverySupervisor(
        runner=runner,
        monitor=monitor,
        lock=lock,
        alert_manager=alerts,
        policy=policy or RecoveryPolicy(max_restart_attempts=2, base_backoff_seconds=5.0,
                                        max_backoff_seconds=120.0, backoff_multiplier=2.0),
        readiness=readiness,
    )
    return sup, runner, monitor, lock, alerts


class ReadinessProbeTests(unittest.TestCase):
    def test_operational_target_is_nifty_market_ops(self):
        self.assertIs(operational_target(), NIFTY_OPS_TARGET)
        self.assertEqual(operational_target().dbname, "nifty_market_ops")
        self.assertEqual(operational_target().user, "nifty_collector")

    def test_no_approved_target_refuses_and_never_connects(self):
        connect = mock.Mock()
        result = DatabaseReadiness(target=None, connect=connect).check()
        self.assertFalse(result.ready)
        self.assertEqual(result.reason_code, REASON_NO_APPROVED_TARGET)
        connect.assert_not_called()

    def test_approved_target_without_a_connector_is_not_connectable(self):
        result = DatabaseReadiness(target=PAPER_TEST_TARGET, connect=None).check()
        self.assertEqual(result.reason_code, REASON_NOT_CONNECTABLE)
        self.assertFalse(result.ready)

    def test_identity_mismatch_is_refused_and_the_connection_is_closed(self):
        conn = _Conn(identity=TRADING_DESK)
        result = DatabaseReadiness(target=PAPER_TEST_TARGET, connect=lambda: conn).check()
        self.assertEqual(result.reason_code, REASON_IDENTITY_REFUSED)
        self.assertFalse(result.ready)
        self.assertTrue(conn.closed)

    def test_database_unavailable_is_reported_as_an_outage(self):
        def _down():
            raise psycopg.OperationalError("simulated outage")

        result = DatabaseReadiness(target=PAPER_TEST_TARGET, connect=_down).check()
        self.assertEqual(result.reason_code, REASON_DB_UNAVAILABLE)
        self.assertFalse(result.ready)

    def test_probe_wait_is_bounded_when_the_connector_hangs(self):
        release = threading.Event()

        def _hang():
            release.wait(10)
            raise psycopg.OperationalError("released")

        try:
            started = time.monotonic()
            result = DatabaseReadiness(target=PAPER_TEST_TARGET, connect=_hang, timeout_seconds=0.5).check()
            elapsed = time.monotonic() - started
        finally:
            release.set()
        self.assertEqual(result.reason_code, REASON_PROBE_TIMEOUT)
        self.assertFalse(result.ready)
        self.assertLess(elapsed, 3.0)

    def test_successful_probe_verifies_identity_then_selects_and_closes(self):
        conn = _Conn()
        result = DatabaseReadiness(target=PAPER_TEST_TARGET, connect=lambda: conn).check()
        self.assertTrue(result.ready)
        self.assertEqual(result.reason_code, REASON_READY)
        self.assertEqual(conn.statements, [IDENTITY_SQL, "SELECT 1"])
        self.assertTrue(conn.closed)

    def test_probe_timeout_must_be_a_bounded_number(self):
        for bad in (0, 0.1, 61, True, "5"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                DatabaseReadiness(target=PAPER_TEST_TARGET, connect=None, timeout_seconds=bad)


class SupervisorStartupTests(unittest.TestCase):
    def test_start_refuses_without_readiness_and_launches_nothing(self):
        ready = _Ready(ready=False, code=REASON_NO_APPROVED_TARGET)
        sup, runner, _, lock, _ = _supervisor(readiness=ready)
        with self.assertRaises(SupervisorStartRefused) as ctx:
            sup.start()
        self.assertEqual(ctx.exception.reason_code, REASON_NO_APPROVED_TARGET)
        self.assertEqual(runner.starts, 0)
        self.assertEqual(lock.acquires, 0)
        self.assertEqual(sup.status().state, "RECOVERY_IDLE")

    def test_readiness_is_established_before_the_collector_is_launched(self):
        events: list[str] = []

        def _probe():
            events.append("probe")
            return Readiness(True, REASON_READY, "")

        sup, runner, _, _, _ = _supervisor(readiness=_probe, events=events)
        sup.start()
        self.assertEqual(events, ["probe", "launch"])
        self.assertEqual(runner.starts, 1)

    def test_ready_start_launches_the_collector_once(self):
        ready = _Ready(ready=True)
        sup, runner, _, lock, _ = _supervisor(readiness=ready)
        sup.start()
        self.assertEqual(runner.starts, 1)
        self.assertEqual(lock.acquires, 1)
        self.assertEqual(sup.status().state, RECOVERY_MONITORING)

    def test_start_without_a_readiness_gate_keeps_the_previous_behaviour(self):
        sup, runner, _, _, _ = _supervisor(readiness=None)
        sup.start()
        self.assertEqual(runner.starts, 1)


class OutageRecoveryTests(unittest.TestCase):
    def test_outage_stops_a_live_collector_and_it_is_not_relaunched_during_the_outage(self):
        sup, runner, monitor, _, _ = _supervisor(readiness=_Ready(True))
        sup.start()
        monitor.db = False
        sup.step(now=T0)
        self.assertEqual(sup.status().state, RECOVERY_WAITING_FOR_DB)
        self.assertFalse(runner.alive)
        self.assertEqual(runner.stops, 1)
        starts_before = runner.starts
        sup.step(now=T0 + timedelta(seconds=1))
        sup.step(now=T0 + timedelta(seconds=2))
        self.assertEqual(runner.starts, starts_before)

    def test_collector_exiting_during_an_outage_is_not_restarted_until_readiness_returns(self):
        sup, runner, monitor, _, _ = _supervisor(readiness=_Ready(True))
        sup.start()
        monitor.db = False
        sup.step(now=T0)
        runner.alive = False  # it exits during the outage
        sup.step(now=T0 + timedelta(seconds=1))
        self.assertEqual(runner.starts, 1)
        self.assertEqual(sup.status().state, RECOVERY_WAITING_FOR_DB)

    def test_failed_rechecks_count_as_attempts_and_escalate_when_exhausted(self):
        sup2, runner2, monitor2, _, alerts2 = _supervisor(readiness=None)
        sup2.start()
        monitor2.db = False
        sup2.step(now=T0)                                    # enter outage; first re-check at +5s
        self.assertEqual(sup2.status().state, RECOVERY_WAITING_FOR_DB)
        sup2.step(now=T0 + timedelta(seconds=5))             # re-check #1 fails -> attempt 1, next at +15s
        self.assertEqual(sup2.status().attempt_count, 1)
        self.assertEqual(sup2.status().state, RECOVERY_WAITING_FOR_DB)
        sup2.step(now=T0 + timedelta(seconds=15))            # re-check #2 fails -> attempt 2 = max -> escalate
        self.assertEqual(sup2.status().attempt_count, 2)
        self.assertEqual(sup2.status().state, RECOVERY_FAILED)
        self.assertTrue(sup2.status().escalated)
        self.assertTrue(any(e.event_type == ALERT_RECOVERY_FAILED for e in alerts2.history))
        self.assertEqual(runner2.starts, 1)  # no launch at any point during the outage

    def test_recovery_restarts_once_after_readiness_and_resets_only_on_health(self):
        sup, runner, monitor, _, _ = _supervisor(readiness=_Ready(True))
        sup.start()
        monitor.db = False
        sup.step(now=T0)
        monitor.db = True
        sup.step(now=T0 + timedelta(seconds=10))            # DB back: one restart
        self.assertEqual(runner.starts, 2)
        self.assertEqual(sup.status().attempt_count, 1)
        sup.step(now=T0 + timedelta(seconds=11))           # healthy, not yet confirmed
        self.assertEqual(sup.status().attempt_count, 1)
        sup.step(now=T0 + timedelta(seconds=56))           # confirmation window (45 s) elapsed
        self.assertEqual(sup.status().attempt_count, 0)
        self.assertEqual(sup.status().state, RECOVERY_MONITORING)

    def test_launch_is_blocked_when_readiness_fails_at_restart_time(self):
        ready = _Ready(True)
        sup, runner, monitor, _, _ = _supervisor(readiness=ready)
        sup.start()
        runner.alive = False
        sup.step(now=T0)                                    # collector crash: backoff 5s
        self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)
        ready.ready, ready.code = False, REASON_DB_UNAVAILABLE
        sup.step(now=T0 + timedelta(seconds=5))            # backoff elapsed, but readiness fails
        self.assertEqual(runner.starts, 1)                  # no launch without readiness
        self.assertEqual(sup.status().state, RECOVERY_WAITING_FOR_DB)
        ready.ready, ready.code = True, REASON_READY
        sup.step(now=T0 + timedelta(seconds=15))           # readiness back: launch
        self.assertEqual(runner.starts, 2)


class RetryCounterTests(unittest.TestCase):
    def test_counter_is_not_reset_by_a_healthy_observation_inside_the_confirmation_window(self):
        policy = RecoveryPolicy(max_restart_attempts=5, base_backoff_seconds=5.0,
                                max_backoff_seconds=120.0, backoff_multiplier=2.0,
                                healthy_confirmation_seconds=60.0)
        sup, runner, _, _, _ = _supervisor(readiness=None, policy=policy)
        sup.start()
        runner.alive = False
        sup.step(now=T0)
        sup.step(now=T0 + timedelta(seconds=5))            # restart: attempt 1, last restart at +5s
        self.assertEqual(sup.status().attempt_count, 1)
        sup.step(now=T0 + timedelta(seconds=6))           # healthy, but inside the window
        self.assertEqual(sup.status().attempt_count, 1)
        sup.step(now=T0 + timedelta(seconds=66))          # healthy, window elapsed
        self.assertEqual(sup.status().attempt_count, 0)

    def test_negative_confirmation_window_is_refused(self):
        with self.assertRaises(ValueError):
            RecoveryPolicy(healthy_confirmation_seconds=-1.0)


class SupervisorCliWithoutDatabaseTests(unittest.TestCase):
    """M4A: the collector keeps Kite bars in memory only, so the supervisor needs no DSN or DB readiness."""

    def _run_cli(self, environ):
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(__import__("os").environ, environ, clear=True), \
                mock.patch.object(supervisor_cli, "load_kite_config",
                                  return_value=SimpleNamespace(api_key="k", api_secret="s",
                                                               token_store_path=str(Path(tmp) / "t.json"))), \
                mock.patch.object(supervisor_cli, "LocalTokenStore"), \
                mock.patch.object(supervisor_cli, "KiteAuthService"), \
                mock.patch.object(supervisor_cli, "NseMarketCalendar"), \
                mock.patch.object(supervisor_cli, "ResilientCollectorRecoverySupervisor") as sup_cls, \
                mock.patch.object(psycopg, "connect", side_effect=AssertionError("no database connection allowed")), \
                contextlib.redirect_stdout(out):
            rc = supervisor_cli.main([
                "--lock-path", str(Path(tmp) / "sup.lock"),
                "--status-log-path", str(Path(tmp) / "status.jsonl"),
                "--alert-log-path", str(Path(tmp) / "alerts.jsonl"),
                "--state-path", str(Path(tmp) / "state.json"),
            ])
        return rc, out.getvalue(), sup_cls

    def test_cli_starts_supervision_without_ops_dsn_and_without_db_readiness(self):
        scrubbed = {k: v for k, v in __import__("os").environ.items()
                    if k not in (NIFTY_OPS_DSN_ENV, "DATABASE_URL")}
        rc, text, sup_cls = self._run_cli(scrubbed)
        self.assertEqual(rc, supervisor_cli.EXIT_OK)
        self.assertNotIn(REASON_MISSING_OPS_DSN, text)
        sup_cls.assert_called_once()
        kwargs = sup_cls.call_args.kwargs
        self.assertIsNone(kwargs["readiness"])
        self.assertIsNone(kwargs["monitor"]._db_probe)
        sup_cls.return_value.run_forever.assert_called_once()
        cmd = kwargs["runner"].build_command()
        self.assertNotIn("--persist", cmd)
        self.assertIn("--reconcile", cmd)

    def test_dsn_in_supervisor_env_is_never_used_or_passed_to_the_collector(self):
        env = dict(__import__("os").environ)
        env[NIFTY_OPS_DSN_ENV] = "dbname=nifty_market_ops host=127.0.0.1 user=nifty_collector"
        rc, text, sup_cls = self._run_cli(env)
        self.assertEqual(rc, supervisor_cli.EXIT_OK)
        self.assertNotIn("dbname=", text)
        runner = sup_cls.call_args.kwargs["runner"]
        self.assertNotIn("--persist", runner.build_command())
        with mock.patch.dict(__import__("os").environ, env, clear=True):
            from src.monitoring.recovery import collector_child_env

            self.assertNotIn(NIFTY_OPS_DSN_ENV, collector_child_env())

    def test_cli_has_no_database_or_persistence_options(self):
        import ast
        source = Path(supervisor_cli.__file__).read_text(encoding="utf-8")
        imported = {node.module for node in ast.walk(ast.parse(source))
                    if isinstance(node, ast.ImportFrom) and node.module}
        self.assertNotIn("src.monitoring.nifty_ops_connection", imported)
        self.assertNotIn("src.monitoring.supervisor_readiness", imported)
        for flag in ("--db-probe-timeout-seconds", "--persist", "--dsn"):
            self.assertNotIn(flag, source)

    def test_cli_module_no_longer_imports_the_database_connection(self):
        import ast
        source = Path(supervisor_cli.__file__).read_text(encoding="utf-8")
        imported = {node.module for node in ast.walk(ast.parse(source))
                    if isinstance(node, ast.ImportFrom) and node.module}
        self.assertNotIn("src.database.connection", imported)


if __name__ == "__main__":
    unittest.main()
