"""P0.3 hardening: fresh health confirmation and single-flight probing. Pure fakes; no database, no .env,
no subprocess, no live collector. Do not import anything that reaches src.database.connection."""

from __future__ import annotations

import inspect
import json
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import psycopg

from src.market_data.session import IST
from src.monitoring.alerts import ALERT_COLLECTOR_RECOVERY_SUCCEEDED, AlertManager, NullExternalAlertAdapter
from src.monitoring.db_target import IDENTITY_SQL
from src.monitoring.paper_test_connection import PAPER_TEST_TARGET
from src.monitoring.recovery import (
    DEFAULT_STATUS_INTERVAL_SECONDS,
    RECOVERY_BACKOFF_WAIT,
    RECOVERY_FAILED,
    RECOVERY_MONITORING,
    RECOVERY_WAITING_FOR_DB,
    CollectorRecoverySupervisor,
    RecoveryPolicy,
    SubprocessCollectorRunner,
)
from src.monitoring.supervisor_readiness import (
    PROBE_THREAD_NAME,
    REASON_DB_UNAVAILABLE,
    REASON_PROBE_IN_FLIGHT,
    REASON_PROBE_TIMEOUT,
    REASON_READY,
    DatabaseReadiness,
    Readiness,
)

T0 = datetime(2099, 3, 2, 10, 0, 0, tzinfo=IST)
CONFIRM = 3 * DEFAULT_STATUS_INTERVAL_SECONDS  # 45 s


class _Lock:
    def acquire(self):
        pass

    def release(self):
        pass


class _Proc:
    """Stands in for a Popen object: ``exited`` makes the collector look dead."""

    def __init__(self):
        self.exited = False

    def poll(self):
        return 1 if self.exited else None

    def terminate(self):
        self.exited = True

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.exited = True


class _FileBackedRunner(SubprocessCollectorRunner):
    """Real status-file reader; start() records the launch offset but spawns no process."""

    def __init__(self, path):
        super().__init__(status_log_path=path, calendar_path="unused")
        self.starts = 0

    def start(self):
        self._mark_launch()
        self._proc = _Proc()
        self.starts += 1


class _Monitor:
    """Healthy means: alive, and the status it was given says connected."""

    def assess(self, *, collector_summary, collector_alive, now=None):
        healthy = bool(collector_alive and collector_summary is not None and collector_summary.get("connected") is True)
        return SimpleNamespace(auth_valid=True, reconciliation_session_expired=False, db_available=True,
                               is_operational_healthy=healthy, is_market_open=False,
                               feed_overall_state="MARKET_CLOSED")


def _append(path: Path, connected: bool, *, newline: bool = True) -> None:
    line = json.dumps({"event": "status", "status": {"connected": connected}})
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line + ("\n" if newline else ""))


def _build(path: Path, policy: RecoveryPolicy | None = None):
    runner = _FileBackedRunner(path)
    alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
    sup = CollectorRecoverySupervisor(
        runner=runner, monitor=_Monitor(), lock=_Lock(), alert_manager=alerts,
        policy=policy or RecoveryPolicy(max_restart_attempts=5),
    )
    return sup, runner, alerts


def _crash_and_restart(sup, runner, path, *, at):
    """Collector dies at ``at``; backoff elapses 5 s later and it is relaunched (attempt 1)."""
    sup.start()
    runner._proc.exited = True
    sup.step(now=at)
    sup.step(now=at + timedelta(seconds=5))
    assert sup.status().attempt_count == 1, sup.status()


class FreshEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "status.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def test_stale_healthy_record_immediately_after_restart_never_resets_counters(self):
        _append(self.path, True)                       # healthy record from before the restart
        sup, runner, _ = _build(self.path)
        _crash_and_restart(sup, runner, self.path, at=T0)
        sup.step(now=T0 + timedelta(seconds=6))        # the old record is still the newest line
        self.assertEqual(sup.status().attempt_count, 1)
        self.assertEqual(sup.status().state, RECOVERY_MONITORING)
        self.assertIsNone(runner.fresh_status_summary())

    def test_stale_healthy_record_does_not_reset_even_after_waiting_within_grace(self):
        _append(self.path, True)
        sup, runner, _ = _build(self.path)
        _crash_and_restart(sup, runner, self.path, at=T0)
        for seconds in (10, 20, 30, 40):
            sup.step(now=T0 + timedelta(seconds=5 + seconds))
            self.assertEqual(sup.status().attempt_count, 1)

    def test_no_fresh_record_within_the_grace_window_is_an_attempt_failure(self):
        _append(self.path, True)
        sup, runner, _ = _build(self.path)
        _crash_and_restart(sup, runner, self.path, at=T0)
        sup.step(now=T0 + timedelta(seconds=5 + CONFIRM + 1))
        self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)
        self.assertEqual(sup.status().last_reason, "no collector status evidence after launch")

    def test_fresh_healthy_record_after_restart_starts_confirmation_without_resetting(self):
        _append(self.path, True)
        sup, runner, _ = _build(self.path)
        _crash_and_restart(sup, runner, self.path, at=T0)
        _append(self.path, True)                        # evidence from the new launch
        sup.step(now=T0 + timedelta(seconds=6))
        self.assertEqual(sup.status().attempt_count, 1)
        self.assertEqual(sup.status().state, RECOVERY_MONITORING)

    def test_confirmation_completes_only_after_continuous_fresh_health(self):
        _append(self.path, True)
        sup, runner, alerts = _build(self.path)
        _crash_and_restart(sup, runner, self.path, at=T0)
        restart = T0 + timedelta(seconds=5)
        _append(self.path, True)
        sup.step(now=restart + timedelta(seconds=1))    # healthy_since = restart + 1 s
        _append(self.path, True)
        sup.step(now=restart + timedelta(seconds=1 + CONFIRM - 1))   # one second short
        self.assertEqual(sup.status().attempt_count, 1)
        _append(self.path, True)
        sup.step(now=restart + timedelta(seconds=1 + CONFIRM))       # window complete
        self.assertEqual(sup.status().attempt_count, 0)
        self.assertEqual(sup.status().state, RECOVERY_MONITORING)
        self.assertTrue(any(e.event_type == ALERT_COLLECTOR_RECOVERY_SUCCEEDED for e in alerts.history))

    def test_healthy_that_becomes_unhealthy_during_confirmation_restarts_the_window(self):
        _append(self.path, True)
        sup, runner, _ = _build(self.path)
        _crash_and_restart(sup, runner, self.path, at=T0)
        restart = T0 + timedelta(seconds=5)
        _append(self.path, True)
        sup.step(now=restart + timedelta(seconds=1))    # window starts
        _append(self.path, False)
        sup.step(now=restart + timedelta(seconds=20))   # unhealthy: window cleared
        _append(self.path, True)
        sup.step(now=restart + timedelta(seconds=30))   # new window starts here
        sup.step(now=restart + timedelta(seconds=30 + CONFIRM - 1))
        self.assertEqual(sup.status().attempt_count, 1)  # not reset: the old window does not count
        _append(self.path, True)
        sup.step(now=restart + timedelta(seconds=30 + CONFIRM))
        self.assertEqual(sup.status().attempt_count, 0)

    def test_collector_dying_during_confirmation_still_escalates_and_does_not_reset(self):
        _append(self.path, True)
        sup, runner, _ = _build(self.path)
        _crash_and_restart(sup, runner, self.path, at=T0)
        restart = T0 + timedelta(seconds=5)
        _append(self.path, True)
        sup.step(now=restart + timedelta(seconds=1))
        runner._proc.exited = True                       # dies inside the window
        sup.step(now=restart + timedelta(seconds=10))
        self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)
        self.assertEqual(sup.status().attempt_count, 1)  # no reset

    def test_a_partial_trailing_line_is_not_evidence(self):
        sup, runner, _ = _build(self.path)
        runner._mark_launch()
        _append(self.path, True, newline=False)
        self.assertIsNone(runner.fresh_status_summary())
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write("\n")
        self.assertEqual(runner.fresh_status_summary(), {"connected": True})

    def test_latest_status_summary_for_other_readers_is_unchanged(self):
        _append(self.path, True)
        runner = _FileBackedRunner(self.path)            # never launched: the paper reader still sees the file
        self.assertEqual(runner.latest_status_summary(), {"connected": True})
        self.assertIsNone(runner.fresh_status_summary())

    def test_records_written_before_a_launch_are_never_evidence_for_it(self):
        _append(self.path, True)
        runner = _FileBackedRunner(self.path)
        runner._mark_launch()
        self.assertIsNone(runner.fresh_status_summary())
        _append(self.path, False)
        self.assertEqual(runner.fresh_status_summary(), {"connected": False})


class DefaultConfigurationTests(unittest.TestCase):
    def test_default_confirmation_is_three_status_intervals(self):
        self.assertEqual(RecoveryPolicy().healthy_confirmation_seconds, 3 * DEFAULT_STATUS_INTERVAL_SECONDS)
        self.assertEqual(RecoveryPolicy().healthy_confirmation_seconds, 45.0)

    def test_default_matches_the_collector_status_cadence_the_runner_uses(self):
        default = inspect.signature(SubprocessCollectorRunner.__init__).parameters["status_interval_seconds"].default
        self.assertEqual(default, DEFAULT_STATUS_INTERVAL_SECONDS)

    def test_default_evidence_grace_is_three_status_intervals(self):
        self.assertEqual(RecoveryPolicy().status_evidence_grace_seconds, 45.0)

    def test_default_policy_requires_confirmation_without_any_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "status.jsonl"
            _append(path, True)
            sup, runner, _ = _build(path, policy=RecoveryPolicy(max_restart_attempts=5))
            _crash_and_restart(sup, runner, path, at=T0)
            restart = T0 + timedelta(seconds=5)
            _append(path, True)
            sup.step(now=restart + timedelta(seconds=1))
            sup.step(now=restart + timedelta(seconds=2))
            self.assertEqual(sup.status().attempt_count, 1)


class ProbeConcurrencyTests(unittest.TestCase):
    def setUp(self):
        self.release = threading.Event()
        self.calls = []
        self.probes = []

    def tearDown(self):
        self.release.set()
        for probe in self.probes:
            _drain(probe)

    def _probe(self, connect, timeout=0.5):
        probe = DatabaseReadiness(target=PAPER_TEST_TARGET, connect=connect, timeout_seconds=timeout)
        self.probes.append(probe)
        return probe

    def test_repeated_timeouts_keep_one_connector_thread(self):
        def hang():
            self.calls.append(1)
            self.release.wait(10)
            raise psycopg.OperationalError("released")

        probe = self._probe(hang)
        results = [probe.check().reason_code for _ in range(6)]
        self.assertEqual(results[0], REASON_PROBE_TIMEOUT)
        self.assertEqual(results[1:], [REASON_PROBE_IN_FLIGHT] * 5)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(probe.outstanding_probe_threads(), 1)
        self.assertLessEqual(sum(t.name == PROBE_THREAD_NAME for t in threading.enumerate()), 1)

    def test_a_late_success_from_a_timed_out_probe_never_marks_a_later_attempt_ready(self):
        state = {"n": 0}

        def connect():
            state["n"] += 1
            if state["n"] == 1:
                self.release.wait(10)
                return _Conn()                           # late success on the abandoned attempt
            raise psycopg.OperationalError("database down")

        probe = self._probe(connect)
        first = probe.check()
        during = probe.check()
        self.release.set()
        _drain(probe)                                    # the late success lands, and is discarded
        later = probe.check()
        self.assertEqual(first.reason_code, REASON_PROBE_TIMEOUT)
        self.assertEqual(during.reason_code, REASON_PROBE_IN_FLIGHT)
        self.assertFalse(during.ready)
        self.assertFalse(later.ready)
        self.assertEqual(later.reason_code, REASON_DB_UNAVAILABLE)
        self.assertEqual(state["n"], 2)

    def test_a_new_attempt_after_the_abandoned_one_returns_is_judged_on_its_own_result(self):
        state = {"n": 0}

        def connect():
            state["n"] += 1
            if state["n"] == 1:
                self.release.wait(10)
                raise psycopg.OperationalError("late failure")
            return _Conn()

        probe = self._probe(connect)
        self.assertEqual(probe.check().reason_code, REASON_PROBE_TIMEOUT)
        self.release.set()
        _drain(probe)
        result = probe.check()
        self.assertTrue(result.ready)
        self.assertEqual(result.reason_code, REASON_READY)
        self.assertEqual(state["n"], 2)

    def test_supervisor_keeps_reporting_timeouts_and_escalates_under_repeated_timeouts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "status.jsonl"
            _append(path, True)
            ready = {"value": Readiness(True, REASON_READY, "")}
            probe = self._probe(lambda: self._hang_then_fail())
            sup, runner, alerts = _build(path, policy=RecoveryPolicy(max_restart_attempts=2))
            sup._readiness = lambda: ready["value"] if ready["value"].ready else probe.check()
            sup.start()
            _append(path, True)
            runner._proc.exited = True
            sup.step(now=T0)                             # collector died: backoff 5 s
            ready["value"] = Readiness(False, REASON_DB_UNAVAILABLE, "")  # restart must consult the probe
            sup.step(now=T0 + timedelta(seconds=5))     # relaunch blocked: probe times out
            self.assertEqual(runner.starts, 1)
            self.assertEqual(sup.status().state, RECOVERY_WAITING_FOR_DB)
            self.assertIn(REASON_PROBE_TIMEOUT, sup.status().last_reason)
            sup.step(now=T0 + timedelta(seconds=10))    # re-check: probe still outstanding
            self.assertEqual(sup.status().attempt_count, 1)
            self.assertIn(REASON_PROBE_IN_FLIGHT, sup.status().last_reason)
            sup.step(now=T0 + timedelta(seconds=20))   # re-check #2 fails -> escalate
            self.assertEqual(sup.status().state, RECOVERY_FAILED)
            self.assertTrue(sup.status().escalated)
            self.assertEqual(runner.starts, 1)
            self.assertLessEqual(probe.outstanding_probe_threads(), 1)

    def _hang_then_fail(self):
        self.calls.append(1)
        self.release.wait(10)
        raise psycopg.OperationalError("released")


class _Conn:
    def __init__(self):
        self._last = None

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self._last = sql

    def fetchone(self):
        return ("paper_test", "127.0.0.1", 55432) if self._last == IDENTITY_SQL else (1,)

    def close(self):
        pass


def _drain(probe: DatabaseReadiness, seconds: float = 5.0) -> None:
    deadline = time.monotonic() + seconds
    while probe.outstanding_probe_threads() and time.monotonic() < deadline:
        time.sleep(0.01)


class _LatestOnlyRunner:
    """Exposes only latest_status_summary(), like a runner with no launch-scoped reader. Its record can predate the launch."""

    def __init__(self):
        self.alive = False
        self.starts = 0
        self.summary = None

    def start(self):
        self.starts += 1
        self.alive = True

    def is_alive(self):
        return self.alive

    def stop(self):
        self.alive = False

    def latest_status_summary(self):
        return self.summary


class _LaunchScopedRunner(_LatestOnlyRunner):
    """Adds fresh_status_summary(): only records appended after the latest start() count."""

    def __init__(self):
        super().__init__()
        self.records = []
        self._launch_index = 0

    def emit(self, summary):
        self.records.append(summary)
        self.summary = summary

    def start(self):
        super().start()
        self._launch_index = len(self.records)

    def fresh_status_summary(self):
        return self.records[-1] if len(self.records) > self._launch_index else None


def _sup_for(runner):
    alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
    tmp = tempfile.TemporaryDirectory()
    lock_path = Path(tmp.name) / "sup.lock"
    from src.monitoring.lock import SingleInstanceCollectorLock
    lock = SingleInstanceCollectorLock(lock_path)
    sup = CollectorRecoverySupervisor(
        runner=runner, monitor=_Monitor(), lock=lock, alert_manager=alerts,
        policy=RecoveryPolicy(max_restart_attempts=5),
    )
    return sup, alerts, tmp


def _healthy():
    return {"connected": True}


class FailClosedEvidenceTests(unittest.TestCase):
    def _recovered(self, alerts):
        return [e for e in alerts.history if e.event_type == ALERT_COLLECTOR_RECOVERY_SUCCEEDED]

    def test_runner_with_only_latest_summary_cannot_satisfy_confirmation(self):
        runner = _LatestOnlyRunner()
        sup, alerts, tmp = _sup_for(runner)
        self.addCleanup(tmp.cleanup)
        runner.summary = _healthy()                     # healthy, and never reset by a launch
        sup.start()
        runner.alive = False
        sup.step(now=T0)                                # crash -> backoff 5 s
        sup.step(now=T0 + timedelta(seconds=5))         # restart: attempt 1
        self.assertEqual(sup.status().attempt_count, 1)
        for seconds in (6, 20, 40, 44, 45):             # inside the 45 s evidence grace
            sup.step(now=T0 + timedelta(seconds=seconds))
            self.assertEqual(sup.status().attempt_count, 1)
            self.assertIsNone(sup.status().last_recovery_at)
            self.assertEqual(self._recovered(alerts), [])
        sup.step(now=T0 + timedelta(seconds=60))       # grace elapsed on the stale record: escalate, do not recover
        self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)
        self.assertEqual(sup.status().attempt_count, 1)
        self.assertIsNone(sup.status().last_recovery_at)
        self.assertEqual(self._recovered(alerts), [])
        self.assertEqual(sup.status().last_reason, "no collector status evidence after launch")

    def test_runner_with_fresh_summary_satisfies_confirmation_from_fresh_records(self):
        runner = _LaunchScopedRunner()
        sup, alerts, tmp = _sup_for(runner)
        self.addCleanup(tmp.cleanup)
        runner.emit(_healthy())                         # pre-launch: not evidence
        sup.start()
        runner.alive = False
        sup.step(now=T0)
        sup.step(now=T0 + timedelta(seconds=5))         # restart: attempt 1
        start = T0 + timedelta(seconds=6)
        runner.emit(_healthy())
        sup.step(now=start)
        t44 = start + timedelta(seconds=44)
        runner.emit(_healthy())
        sup.step(now=t44)
        self.assertEqual(sup.status().attempt_count, 1)  # 44 s of a 45 s window
        self.assertEqual(self._recovered(alerts), [])
        t45 = start + timedelta(seconds=45)
        runner.emit(_healthy())
        sup.step(now=t45)
        self.assertEqual(sup.status().attempt_count, 0)
        self.assertEqual(sup.status().last_recovery_at, t45)
        self.assertEqual(len(self._recovered(alerts)), 1)

    def test_missing_fresh_evidence_does_not_reset_or_complete_recovery(self):
        runner = _LaunchScopedRunner()
        sup, alerts, tmp = _sup_for(runner)
        self.addCleanup(tmp.cleanup)
        runner.emit(_healthy())                         # the only healthy record predates the launch
        sup.start()
        runner.alive = False
        sup.step(now=T0)
        sup.step(now=T0 + timedelta(seconds=5))         # restart: attempt 1
        for seconds in (10, 30, 49):                    # inside the 45 s evidence grace
            sup.step(now=T0 + timedelta(seconds=seconds))
            self.assertEqual(sup.status().attempt_count, 1)
            self.assertIsNone(sup.status().last_recovery_at)
            self.assertEqual(self._recovered(alerts), [])
        sup.step(now=T0 + timedelta(seconds=5 + 45))    # grace elapsed without evidence: escalate, no reset
        self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)
        self.assertEqual(sup.status().attempt_count, 1)
        self.assertIsNone(sup.status().last_recovery_at)
        self.assertEqual(self._recovered(alerts), [])
        self.assertEqual(sup.status().last_reason, "no collector status evidence after launch")


if __name__ == "__main__":
    unittest.main()
