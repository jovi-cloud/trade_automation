"""L10.4.5 B1-B3: collector supervision, duplicate-start prevention, crash recovery and shutdown.

Uses the real SingleInstanceCollectorLock, CollectorRecoverySupervisor, OperationalFeedMonitor and
the production NSE calendar. The collector process itself is replaced by a fake runner, so no
collector is ever started. Where a second process must hold the lock, a sleeping stand-in process
(not a collector) is spawned and killed in cleanup.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.desk_control.process import PROCESS_ALIVE, WindowsProcessInspector, host_name
from src.integrations.kite.feed_health import CONNECTION_DISCONNECTED
from src.market_data.calendar import DEFAULT_CALENDAR_PATH, NseMarketCalendar
from src.market_data.session import IST
from src.monitoring import paper_runner_cli
from src.monitoring.alerts import AlertManager, NullExternalAlertAdapter
from src.monitoring.errors import DuplicateCollectorError
from src.monitoring.health import OperationalFeedMonitor
from src.monitoring.lock import SingleInstanceCollectorLock
from src.monitoring.paper_collector_supervision import (
    DEFAULT_COLLECTOR_LOCK_PATH,
    REASON_LOCK_UNREADABLE,
    REASON_NO_LOCK,
    REASON_OWNER_IDENTITY_MISMATCH,
    REASON_OWNER_NOT_LIVE,
    REASON_OWNER_UNINSPECTABLE,
    REASON_ROLE_MISMATCH,
    REASON_SUPERVISED,
    SUPERVISOR_ROLE,
    verify_supervisor_ownership,
)
from src.monitoring.recovery import (
    RECOVERY_BACKOFF_WAIT,
    RECOVERY_FAILED,
    RECOVERY_MONITORING,
    CollectorRecoverySupervisor,
    RecoveryPolicy,
)
from src.monitoring.paper_health_providers import normalise_collector_summary
from tests.test_paper_health_providers import _FakeAuth, _FakeConnection, _production_shape

SESSION_START = datetime(2026, 12, 7, 10, 0, 0, tzinfo=IST)  # verified REGULAR session


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class FakeCollectorRunner:
    """Labelled test double for the collector process. Never starts a real collector."""

    def __init__(self) -> None:
        self.alive = False
        self.starts = 0
        self.stops = 0
        self.stop_error: Exception | None = None
        self.summary: dict | None = None

    def start(self) -> None:
        self.starts += 1
        self.alive = True

    def is_alive(self) -> bool:
        return self.alive

    def stop(self) -> None:
        self.stops += 1
        self.alive = False
        if self.stop_error is not None:
            raise self.stop_error

    def latest_status_summary(self) -> dict | None:
        return self.summary


class LaunchScopedCollectorRunner(FakeCollectorRunner):
    """Status records are appended with emit(). Only records appended after the latest start() are fresh
    launch evidence; latest_status_summary() still exposes the newest record of any age, as the real runner does."""

    def __init__(self) -> None:
        super().__init__()
        self.records: list[dict] = []
        self._launch_index = 0

    def emit(self, summary: dict) -> None:
        self.records.append(summary)
        self.summary = summary

    def start(self) -> None:
        super().start()
        self._launch_index = len(self.records)

    def fresh_status_summary(self) -> dict | None:
        return self.records[-1] if len(self.records) > self._launch_index else None


def _healthy_summary(now: datetime) -> dict:
    return normalise_collector_summary(_production_shape(now, caught_up=True))


def _supervisor(tmp: Path, runner: FakeCollectorRunner, *, now_fn=None, policy=None):
    calendar = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
    alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
    lock = SingleInstanceCollectorLock(tmp / "nifty_collector_supervisor.lock")
    monitor = OperationalFeedMonitor(calendar=calendar, alert_manager=alerts)
    return CollectorRecoverySupervisor(
        runner=runner,
        monitor=monitor,
        lock=lock,
        alert_manager=alerts,
        policy=policy or RecoveryPolicy(max_restart_attempts=2, base_backoff_seconds=5.0,
                                        max_backoff_seconds=20.0, backoff_multiplier=2.0),
        now_fn=now_fn,
    ), lock


def _write_lock(path: Path, *, pid: int, started_at: str, role: str = SUPERVISOR_ROLE,
                host: str | None = None) -> None:
    path.write_text(json.dumps({"host": host or host_name(), "pid": pid,
                                "started_at": started_at, "role": role}, sort_keys=True),
                    encoding="utf-8")


def _own_identity_iso() -> str:
    return WindowsProcessInspector().current().started_at.astimezone(
        timezone.utc).isoformat()


class SupervisorOwnershipVerifierTests(unittest.TestCase):
    """B1: the paper side verifies supervisor ownership without writing anything."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.lock_path = self.tmp / "nifty_collector_supervisor.lock"

    def test_live_supervisor_owner_is_supervised_and_verifier_writes_nothing(self):
        lock = SingleInstanceCollectorLock(self.lock_path)
        lock.acquire()
        self.addCleanup(lock.release)
        before = _sha256(self.lock_path)
        verdict = verify_supervisor_ownership(self.lock_path)
        self.assertTrue(verdict.supervised)
        self.assertEqual(verdict.reason_code, REASON_SUPERVISED)
        self.assertEqual(verdict.owner_pid, os.getpid())
        self.assertEqual(_sha256(self.lock_path), before)

    def test_default_role_matches_the_existing_lock_default(self):
        self.assertEqual(SingleInstanceCollectorLock(self.lock_path)._role, SUPERVISOR_ROLE)

    def test_missing_lock_means_no_supervisor(self):
        verdict = verify_supervisor_ownership(self.lock_path)
        self.assertFalse(verdict.supervised)
        self.assertEqual(verdict.reason_code, REASON_NO_LOCK)
        self.assertFalse(self.lock_path.exists())  # verifier never creates the lock

    def test_unreadable_or_malformed_lock_fails_closed(self):
        for content in ("not json", "[]", '{"pid": "x"}', '{"pid": 1, "host": "h", "started_at": "t"}'):
            with self.subTest(content=content):
                self.lock_path.write_text(content, encoding="utf-8")
                verdict = verify_supervisor_ownership(self.lock_path)
                self.assertFalse(verdict.supervised)
                self.assertEqual(verdict.reason_code, REASON_LOCK_UNREADABLE)

    def test_lock_held_under_another_role_is_refused(self):
        _write_lock(self.lock_path, pid=os.getpid(), started_at=_own_identity_iso(), role="paper_runner")
        verdict = verify_supervisor_ownership(self.lock_path)
        self.assertFalse(verdict.supervised)
        self.assertEqual(verdict.reason_code, REASON_ROLE_MISMATCH)

    def test_stale_lock_from_dead_supervisor_is_refused_not_reclaimed(self):
        _write_lock(self.lock_path, pid=9999999, started_at="2020-01-01T00:00:00+00:00")
        before = _sha256(self.lock_path)
        verdict = verify_supervisor_ownership(self.lock_path)
        self.assertFalse(verdict.supervised)
        self.assertEqual(verdict.reason_code, REASON_OWNER_NOT_LIVE)
        self.assertEqual(_sha256(self.lock_path), before)  # left for the supervisor to handle

    def test_reused_pid_with_different_start_time_is_refused(self):
        _write_lock(self.lock_path, pid=os.getpid(), started_at="2001-01-01T00:00:00+00:00")
        verdict = verify_supervisor_ownership(self.lock_path)
        self.assertFalse(verdict.supervised)
        self.assertEqual(verdict.reason_code, REASON_OWNER_IDENTITY_MISMATCH)

    def test_lock_from_another_host_fails_closed(self):
        _write_lock(self.lock_path, pid=os.getpid(), started_at=_own_identity_iso(),
                    host="some-other-host.example")
        verdict = verify_supervisor_ownership(self.lock_path)
        self.assertFalse(verdict.supervised)
        self.assertEqual(verdict.reason_code, REASON_OWNER_UNINSPECTABLE)

    def test_verifier_output_never_contains_host_or_lock_contents(self):
        _write_lock(self.lock_path, pid=9999999, started_at="2020-01-01T00:00:00+00:00")
        verdict = verify_supervisor_ownership(self.lock_path)
        rendered = repr(verdict)
        self.assertNotIn(host_name(), rendered)
        self.assertNotIn("started_at", rendered)


class DuplicateStartPreventionTests(unittest.TestCase):
    """B1/B3: a second supervisor cannot start while a live supervisor holds the lock."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def _spawn_stand_in_owner(self) -> subprocess.Popen:
        # A sleeping stand-in process that owns the lock. It is not a collector.
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        self.addCleanup(lambda: (proc.kill(), proc.wait(timeout=10)) if proc.poll() is None else None)
        return proc

    def test_second_supervisor_is_refused_and_starts_no_collector(self):
        owner = self._spawn_stand_in_owner()
        observed = WindowsProcessInspector().observe(host_name(), owner.pid)
        self.assertEqual(observed.state, PROCESS_ALIVE)
        lock_path = self.tmp / "nifty_collector_supervisor.lock"
        _write_lock(lock_path, pid=owner.pid,
                    started_at=observed.identity.started_at.astimezone(
                        timezone.utc).isoformat())

        runner = FakeCollectorRunner()
        sup, _ = _supervisor(self.tmp, runner)
        with self.assertRaises(DuplicateCollectorError):
            sup.start()
        self.assertEqual(runner.starts, 0)

        verdict = verify_supervisor_ownership(lock_path)
        self.assertTrue(verdict.supervised)
        self.assertEqual(verdict.owner_pid, owner.pid)

    def test_paper_startup_uses_the_live_owner_only_when_it_has_the_supervisor_role(self):
        owner = self._spawn_stand_in_owner()
        observed = WindowsProcessInspector().observe(host_name(), owner.pid)
        lock_path = self.tmp / "nifty_collector_supervisor.lock"
        _write_lock(lock_path, pid=owner.pid, started_at=observed.identity.started_at.astimezone(
            timezone.utc).isoformat(), role="paper_runner")
        self.assertEqual(verify_supervisor_ownership(lock_path).reason_code, REASON_ROLE_MISMATCH)


class CrashDetectionAndBoundedRecoveryTests(unittest.TestCase):
    """B2: real supervisor, real lock, real monitor, fake collector process."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def test_crash_is_detected_restarted_after_backoff_and_recovers(self):
        runner = LaunchScopedCollectorRunner()
        now = {"t": SESSION_START}
        sup, lock = _supervisor(self.tmp, runner, now_fn=lambda: now["t"])
        runner.emit(_healthy_summary(SESSION_START))  # written before the launch: stale for it
        sup.start()
        self.addCleanup(lock.release)
        self.assertEqual(runner.starts, 1)

        # Crash: the collector process exits -> backoff 5 s.
        runner.alive = False
        sup.step(now=SESSION_START)
        self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)
        # While the supervisor is alive, ownership still verifies (the supervisor, not the collector,
        # holds the lock). Feed health is what blocks the paper session.
        self.assertTrue(verify_supervisor_ownership(self.tmp / "nifty_collector_supervisor.lock").supervised)

        # One bounded restart after the backoff.
        later = SESSION_START + timedelta(seconds=5)
        sup.step(now=later)
        self.assertEqual(runner.starts, 2)
        self.assertIsNone(sup.status().last_recovery_at)

        # 1. Stale pre-restart healthy record: no reset, no recovery.
        for seconds in (1, 10):
            sup.step(now=later + timedelta(seconds=seconds))
            self.assertIsNone(runner.fresh_status_summary())
            self.assertEqual(sup.status().attempt_count, 1)
            self.assertIsNone(sup.status().last_recovery_at)

        # 2. First fresh healthy record starts confirmation; not recovered yet.
        t2 = later + timedelta(seconds=11)
        runner.emit(_healthy_summary(t2))
        sup.step(now=t2)
        self.assertEqual(sup.status().state, RECOVERY_MONITORING)
        self.assertEqual(sup.status().attempt_count, 1)
        self.assertIsNone(sup.status().last_recovery_at)

        # 3. 44 s of a 45 s window: still not recovered.
        t2b = t2 + timedelta(seconds=44)
        runner.emit(_healthy_summary(t2b))
        sup.step(now=t2b)
        self.assertEqual(sup.status().attempt_count, 1)
        self.assertIsNone(sup.status().last_recovery_at)

        # 4. Unhealthy sample during confirmation: escalates and discards the window.
        t3 = t2b + timedelta(seconds=1)
        runner.emit(dict(_healthy_summary(t3), connection_state=CONNECTION_DISCONNECTED, connected=False))
        sup.step(now=t3)
        self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)
        self.assertEqual(sup.status().attempt_count, 1)  # counted when the restart executes, not when scheduled
        retry = sup.status().next_retry_at
        self.assertIsNotNone(retry)
        sup.step(now=retry)  # restart #2 on its own launch
        self.assertEqual(runner.starts, 3)
        self.assertEqual(sup.status().attempt_count, 2)

        # 5. Old window does not carry over: 44 s of fresh health from the new launch is not enough.
        t4 = retry + timedelta(seconds=1)
        runner.emit(_healthy_summary(t4))
        sup.step(now=t4)
        t4b = t4 + timedelta(seconds=44)
        runner.emit(_healthy_summary(t4b))
        sup.step(now=t4b)
        self.assertEqual(sup.status().attempt_count, 2)
        self.assertIsNone(sup.status().last_recovery_at)

        # 6. Counters reset only after the complete window on fresh healthy evidence.
        t4c = t4 + timedelta(seconds=45)
        runner.emit(_healthy_summary(t4c))
        sup.step(now=t4c)
        self.assertEqual(sup.status().attempt_count, 0)
        self.assertEqual(sup.status().last_recovery_at, t4c)
        self.assertEqual(sup.status().state, RECOVERY_MONITORING)

    def test_restart_attempts_are_bounded_then_recovery_fails_and_stops_restarting(self):
        runner = FakeCollectorRunner()
        sup, lock = _supervisor(self.tmp, runner)
        self.addCleanup(lock.release)
        clock = SESSION_START
        runner.summary = _healthy_summary(SESSION_START)
        sup.start()

        for _ in range(40):  # the collector keeps crashing; far more steps than the limit
            runner.alive = False
            runner.summary = None
            sup.step(now=clock)
            clock = clock + timedelta(seconds=30)

        self.assertEqual(sup.status().state, RECOVERY_FAILED)
        self.assertLessEqual(runner.starts, 1 + 2)  # initial start plus max_restart_attempts=2
        starts_at_failure = runner.starts
        for _ in range(10):
            sup.step(now=clock)
            clock = clock + timedelta(seconds=30)
        self.assertEqual(runner.starts, starts_at_failure)  # no restarts after escalation

    def test_stale_status_refuses_paper_startup_even_with_a_live_supervisor(self):
        lock_path = self.tmp / "nifty_collector_supervisor.lock"
        lock = SingleInstanceCollectorLock(lock_path)
        lock.acquire()
        self.addCleanup(lock.release)

        status_path = self.tmp / "nifty_collector_status.jsonl"
        summary = _production_shape(SESSION_START, caught_up=True)
        status_path.write_text(json.dumps({"event": "status", "status": summary}) + "\n", encoding="utf-8")
        stale_mtime = (SESSION_START - timedelta(seconds=300)).timestamp()
        os.utime(status_path, (stale_mtime, stale_mtime))

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = paper_runner_cli.main(
                ["--check", "--status-log-path", str(status_path), "--collector-lock-path", str(lock_path)],
                config_loader=lambda: object(),
                connection_factory=lambda: _FakeConnection(result=(1,)),
                auth_service_factory=lambda config: _FakeAuth(ok=True),
                clock=lambda: SESSION_START,
            )
        self.assertEqual(code, 3)
        self.assertIn("REFUSED [HEALTH]", out.getvalue())


class StartupSupervisionGateTests(unittest.TestCase):
    """B1 end to end: an unsupervised but fresh collector status must not admit a paper startup."""

    def test_fresh_status_without_supervisor_lock_refuses_startup_exit_three(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            status_path = tmp_path / "nifty_collector_status.jsonl"
            summary = _production_shape(SESSION_START, caught_up=True)
            status_path.write_text(json.dumps({"event": "status", "status": summary}) + "\n", encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = paper_runner_cli.main(
                    ["--check", "--status-log-path", str(status_path),
                     "--collector-lock-path", str(tmp_path / "absent.lock")],
                    config_loader=lambda: object(),
                    connection_factory=lambda: _FakeConnection(result=(1,)),
                    auth_service_factory=lambda config: _FakeAuth(ok=True),
                    clock=lambda: SESSION_START,
                )
            self.assertEqual(code, 3)
            self.assertIn("REFUSED [HEALTH]", out.getvalue())
            self.assertIn("NO_SUPERVISOR_LOCK", out.getvalue())


class GracefulShutdownTests(unittest.TestCase):
    """B3: shutdown stops the collector, releases the lock, and allows a clean restart."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.lock_path = self.tmp / "nifty_collector_supervisor.lock"

    def test_stop_stops_the_collector_and_releases_the_lock(self):
        runner = FakeCollectorRunner()
        sup, _ = _supervisor(self.tmp, runner)
        sup.start()
        self.assertTrue(self.lock_path.exists())
        sup.stop()
        self.assertEqual(runner.stops, 1)
        self.assertFalse(self.lock_path.exists())
        verdict = verify_supervisor_ownership(self.lock_path)
        self.assertFalse(verdict.supervised)
        self.assertEqual(verdict.reason_code, REASON_NO_LOCK)

    def test_lock_is_released_even_if_the_collector_stop_fails(self):
        runner = FakeCollectorRunner()
        runner.stop_error = RuntimeError("stop failed")
        sup, _ = _supervisor(self.tmp, runner)
        sup.start()
        with self.assertRaises(RuntimeError):
            sup.stop()
        self.assertFalse(self.lock_path.exists())

    def test_run_forever_releases_lock_and_stops_the_collector_on_exit(self):
        runner = FakeCollectorRunner()
        runner.summary = _healthy_summary(SESSION_START)
        sup, _ = _supervisor(self.tmp, runner, now_fn=lambda: SESSION_START)
        sup.run_forever(poll_interval_seconds=0, max_cycles=1)
        self.assertEqual(runner.starts, 1)
        self.assertEqual(runner.stops, 1)
        self.assertFalse(self.lock_path.exists())

    def test_restart_after_clean_shutdown_is_allowed_and_supervised_again(self):
        runner = FakeCollectorRunner()
        sup, _ = _supervisor(self.tmp, runner)
        sup.start()
        sup.stop()
        sup2, _ = _supervisor(self.tmp, FakeCollectorRunner())
        sup2.start()
        self.addCleanup(sup2.stop)
        self.assertTrue(verify_supervisor_ownership(self.lock_path).supervised)


class DefaultLockPathTests(unittest.TestCase):
    def test_default_lock_path_matches_supervisor_cli_default(self):
        self.assertEqual(str(DEFAULT_COLLECTOR_LOCK_PATH).replace("\\", "/"),
                         "logs/nifty_collector_supervisor.lock")


if __name__ == "__main__":
    unittest.main()
