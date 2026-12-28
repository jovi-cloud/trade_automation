"""QORVEX M4.1 operational reliability tests (synthetic only; no real processes besides test children)."""

from __future__ import annotations

import ast
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest import mock

from tests import isolation

REPO = Path(__file__).resolve().parents[1]
IST = timezone(timedelta(hours=5, minutes=30))


def setUpModule() -> None:
    isolation.install()


from src.integrations.kite.errors import KiteNetworkError, KiteProfileError, KiteSessionExpiredError  # noqa: E402
from src.monitoring.alerts import AlertDeliveryResult  # noqa: E402
from src.monitoring.errors import DuplicateCollectorError  # noqa: E402
from src.monitoring.health import SubsystemHealthSnapshot  # noqa: E402
from src.monitoring.recovery import (  # noqa: E402
    RECOVERY_MONITORING,
    RECOVERY_WAITING_FOR_AUTH,
    RecoveryPolicy,
)
from src.operations import component_status as cs  # noqa: E402
from src.operations.alert_dedup import DedupAlertManager  # noqa: E402
from src.operations.auth_probe import (  # noqa: E402
    AUTH_INVALID,
    AUTH_UNKNOWN,
    AUTH_VALID,
    CachedAuthProbe,
    next_kite_session_expiry,
)
from src.operations.clock import JUMP_NONE, JUMP_RESUME, JUMP_WALL_CLOCK, ClockJumpDetector  # noqa: E402
from src.operations.collector_launcher import install_break_bridge  # noqa: E402
from src.operations.log_tail import JsonlFollower, read_tail_records  # noqa: E402
from src.operations.process_control import (  # noqa: E402
    IS_WINDOWS,
    NEW_PROCESS_GROUP_FLAGS,
    STOP_GRACEFUL,
    STOP_TERMINATED,
    KillOnCloseJob,
    graceful_stop,
)
from src.operations.supervisor_runtime import (  # noqa: E402
    COLLECTOR_LAUNCHER_MODULE,
    AtomicSingleInstanceLock,
    GracefulSubprocessCollectorRunner,
    ResilientCollectorRecoverySupervisor,
)
from src.operations.supervisor_state import (  # noqa: E402
    SCHEMA,
    SupervisorStateRecord,
    read_state,
    write_state_atomic,
)


class _Clock:
    def __init__(self, start: datetime) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


class _RecordingSink:
    def __init__(self) -> None:
        self.events = []

    def send(self, event):
        self.events.append(event)
        return AlertDeliveryResult("recording", True, "OK")


# ---------------------------------------------------------------- cached auth probe
class CachedAuthProbeTests(unittest.TestCase):
    def _probe(self, verify, clock, **kw):
        return CachedAuthProbe(verify, now_fn=clock, timeout_seconds=kw.pop("timeout_seconds", 2.0), **kw)

    def test_valid_result_is_cached_instead_of_verifying_every_poll(self):
        clock = _Clock(datetime(2026, 12, 23, 10, 0, tzinfo=IST))
        calls = []
        probe = self._probe(lambda: calls.append(1), clock, valid_ttl_seconds=300)
        for _ in range(60):  # 5 minutes of 5-second polls
            self.assertTrue(probe())
            clock.advance(5)
        self.assertEqual(len(calls), 1)
        self.assertTrue(probe())  # TTL elapsed -> one more real verification
        self.assertEqual(len(calls), 2)

    def test_valid_cache_never_extends_past_0600_ist_expiry(self):
        clock = _Clock(datetime(2026, 12, 24, 5, 58, tzinfo=IST))
        calls = []
        probe = self._probe(lambda: calls.append(1), clock, valid_ttl_seconds=3600)
        probe()
        clock.advance(180)  # 06:01 IST - the token has expired on the broker side
        probe()
        self.assertEqual(len(calls), 2)
        self.assertEqual(next_kite_session_expiry(datetime(2026, 12, 24, 5, 58, tzinfo=IST)),
                         datetime(2026, 12, 24, 6, 0, tzinfo=IST))
        self.assertEqual(next_kite_session_expiry(datetime(2026, 12, 24, 6, 0, tzinfo=IST)),
                         datetime(2026, 12, 25, 6, 0, tzinfo=IST))

    def test_expired_session_is_invalid_and_cached(self):
        clock = _Clock(datetime(2026, 12, 23, 10, 0, tzinfo=IST))
        calls = []

        def verify():
            calls.append(1)
            raise KiteSessionExpiredError("expired")

        probe = self._probe(verify, clock, invalid_ttl_seconds=60)
        for _ in range(12):
            self.assertFalse(probe())
            clock.advance(5)
        self.assertEqual(len(calls), 1)
        self.assertEqual(probe.last_result.state, AUTH_INVALID)

    def test_network_blip_after_valid_does_not_invalidate_within_grace(self):
        clock = _Clock(datetime(2026, 12, 23, 10, 0, tzinfo=IST))
        mode = {"fail": False}

        def verify():
            if mode["fail"]:
                raise KiteNetworkError("timeout")

        probe = self._probe(verify, clock, valid_ttl_seconds=60, network_grace_seconds=600)
        self.assertTrue(probe())
        mode["fail"] = True
        clock.advance(61)
        result = probe.probe()
        self.assertEqual(result.state, AUTH_UNKNOWN)
        self.assertTrue(result.valid)
        clock.advance(600)
        self.assertFalse(probe())  # grace exhausted -> fail closed

    def test_network_error_without_prior_valid_fails_closed(self):
        clock = _Clock(datetime(2026, 12, 23, 10, 0, tzinfo=IST))

        def verify():
            raise KiteNetworkError("down")

        probe = self._probe(verify, clock)
        self.assertFalse(probe())
        self.assertEqual(probe.last_result.state, AUTH_UNKNOWN)

    def test_hung_verification_times_out_as_unknown(self):
        clock = _Clock(datetime(2026, 12, 23, 10, 0, tzinfo=IST))
        probe = self._probe(lambda: time.sleep(2), clock, timeout_seconds=0.2)
        started = time.monotonic()
        self.assertFalse(probe())
        self.assertLess(time.monotonic() - started, 1.5)
        self.assertEqual(probe.last_result.detail, "verify_timeout")

    def test_profile_error_is_unknown_and_invalidate_forces_reverify(self):
        clock = _Clock(datetime(2026, 12, 23, 10, 0, tzinfo=IST))
        calls = []
        probe = self._probe(lambda: calls.append(1), clock)
        probe()
        probe.invalidate()
        probe()
        self.assertEqual(len(calls), 2)

        def bad():
            raise KiteProfileError("payload")

        self.assertEqual(self._probe(bad, clock).probe().state, AUTH_UNKNOWN)

    def test_result_detail_never_contains_exception_text(self):
        clock = _Clock(datetime(2026, 12, 23, 10, 0, tzinfo=IST))

        def verify():
            raise KiteSessionExpiredError("token=SECRET-TOKEN-VALUE")

        res = self._probe(verify, clock).probe()
        self.assertNotIn("SECRET", res.detail)
        self.assertEqual(res.detail, "KiteSessionExpiredError")


# ---------------------------------------------------------------- alert dedup
class DedupAlertTests(unittest.TestCase):
    def _mgr(self, **kw):
        sink = _RecordingSink()
        return DedupAlertManager((sink,), **kw), sink

    def test_condition_alert_once_per_episode_with_low_rate_reminders(self):
        mgr, sink = self._mgr(reminder_seconds=900, episode_gap_seconds=30)
        t0 = datetime(2026, 12, 23, 6, 0, tzinfo=IST)
        for i in range(720):  # one hour of 5 s polls
            mgr.emit(event_type="SESSION_EXPIRED", severity="CRITICAL", message="expired",
                     occurred_at=t0 + timedelta(seconds=5 * i))
        delivered = [e for e in sink.events if e.event_type == "SESSION_EXPIRED"]
        self.assertEqual(len(delivered), 4)  # start + reminders at 15, 30, 45 min
        self.assertEqual(delivered[0].details["episode"], "STARTED")
        self.assertEqual(delivered[1].details["episode"], "ONGOING_REMINDER")
        self.assertEqual(delivered[1].details["suppressed_since_last_delivery"], 179)
        self.assertEqual(mgr.suppressed_count, 716)

    def test_condition_lapse_starts_new_episode(self):
        mgr, sink = self._mgr(episode_gap_seconds=30)
        t0 = datetime(2026, 12, 23, 9, 30, tzinfo=IST)
        mgr.emit(event_type="FEED_DISCONNECTED", severity="CRITICAL", message="x", occurred_at=t0)
        mgr.emit(event_type="FEED_DISCONNECTED", severity="CRITICAL", message="x", occurred_at=t0 + timedelta(seconds=5))
        mgr.emit(event_type="FEED_DISCONNECTED", severity="CRITICAL", message="x", occurred_at=t0 + timedelta(seconds=120))
        self.assertEqual(len(sink.events), 2)

    def test_recovery_event_closes_episode_and_is_always_delivered(self):
        mgr, sink = self._mgr()
        t0 = datetime(2026, 12, 23, 9, 30, tzinfo=IST)
        mgr.emit(event_type="DATABASE_UNAVAILABLE", severity="CRITICAL", message="db", occurred_at=t0)
        mgr.emit(event_type="DATABASE_RECOVERED", severity="INFO", message="ok", occurred_at=t0 + timedelta(seconds=5))
        mgr.emit(event_type="DATABASE_UNAVAILABLE", severity="CRITICAL", message="db", occurred_at=t0 + timedelta(seconds=10))
        self.assertEqual([e.event_type for e in sink.events],
                         ["DATABASE_UNAVAILABLE", "DATABASE_RECOVERED", "DATABASE_UNAVAILABLE"])
        for _ in range(3):
            mgr.emit(event_type="COLLECTOR_RESTART_INITIATED", severity="WARNING", message="r", occurred_at=t0)
        self.assertEqual(sum(e.event_type == "COLLECTOR_RESTART_INITIATED" for e in sink.events), 3)
        self.assertIn("DATABASE_UNAVAILABLE", mgr.active_conditions())


# ---------------------------------------------------------------- clock jump
class ClockJumpTests(unittest.TestCase):
    def test_normal_resume_and_wall_step(self):
        mono = [0.0]
        wall = [datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc)]
        det = ClockJumpDetector(expected_interval_seconds=5, monotonic_fn=lambda: mono[0], wall_fn=lambda: wall[0])

        def tick(m, w):
            mono[0] += m
            wall[0] += timedelta(seconds=w)
            return det.observe()

        self.assertEqual(det.observe().kind, JUMP_NONE)
        self.assertEqual(tick(5, 5).kind, JUMP_NONE)
        obs = tick(3600, 3600)  # laptop slept an hour (Windows monotonic counts sleep)
        self.assertEqual(obs.kind, JUMP_RESUME)
        self.assertTrue(obs.jumped)
        self.assertEqual(tick(5, 125).kind, JUMP_WALL_CLOCK)


# ---------------------------------------------------------------- bounded log reading
class LogTailTests(unittest.TestCase):
    def test_tail_reads_only_bounded_window_and_skips_partial_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "alerts.jsonl"
            with p.open("w", encoding="utf-8") as fh:
                for i in range(20000):
                    fh.write(json.dumps({"i": i, "event_type": "FEED_STALE"}) + "\n")
                fh.write("not json\n")
            recs = read_tail_records(p, max_records=50, max_bytes=4096)
            self.assertEqual(len(recs), 50)
            self.assertEqual(recs[-1]["i"], 19999)
            recs_small = read_tail_records(p, max_records=1000, max_bytes=200)
            self.assertTrue(all("i" in r for r in recs_small))
            self.assertLess(len(recs_small), 10)
            self.assertEqual(read_tail_records(Path(tmp) / "missing.jsonl"), [])

    def test_follower_reads_appended_complete_lines_and_handles_truncation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "status.jsonl"
            p.write_text(json.dumps({"old": 1}) + "\n", encoding="utf-8")
            f = JsonlFollower(p)
            self.assertEqual(f.read_new(), [])
            with p.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"n": 1}) + "\n" + '{"n": 2')
            self.assertEqual(f.read_new(), [{"n": 1}])
            with p.open("a", encoding="utf-8") as fh:
                fh.write("}\n")
            self.assertEqual(f.read_new(), [{"n": 2}])
            p.write_text(json.dumps({"n": 3}) + "\n", encoding="utf-8")  # rotated / truncated
            self.assertEqual(f.read_new(), [{"n": 3}])


# ---------------------------------------------------------------- truthful status derivation
NOW = datetime(2026, 12, 23, 13, 40, tzinfo=IST)


def _derive(**kw):
    base = dict(now=NOW, supervisor_alive=True, status_age_seconds=5.0, last_status_kind="status",
                status_max_age_seconds=30.0, persistence_state="HEALTHY", alerts=[], state_file=None)
    base.update(kw)
    return cs.derive_operational_status(**base)


class ComponentStatusTests(unittest.TestCase):
    def test_supervisor_lock_alone_never_reports_collector_running(self):
        ops = _derive(status_age_seconds=86400.0,
                      alerts=[{"event_type": "SESSION_EXPIRED"}, {"event_type": "FEED_DISCONNECTED"}])
        self.assertEqual(ops.collector.state, cs.COLLECTOR_STOPPED)
        self.assertEqual(ops.supervisor.state, cs.SUPERVISOR_WAITING_FOR_AUTH)
        self.assertIn("WAITING_FOR_AUTH", ops.collector.detail)
        self.assertEqual(ops.database.state, cs.DB_UNKNOWN)

    def test_fresh_evidence_is_running_and_final_status_is_stopped(self):
        self.assertEqual(_derive().collector.state, cs.COLLECTOR_RUNNING)
        self.assertEqual(_derive().database.state, "HEALTHY")
        self.assertEqual(_derive(last_status_kind="final_status").collector.state, cs.COLLECTOR_STOPPED)
        self.assertEqual(_derive(status_age_seconds=90.0).collector.state, cs.COLLECTOR_STALE)
        self.assertEqual(_derive(status_age_seconds=None).collector.state, cs.COLLECTOR_UNKNOWN)

    def test_no_supervisor_and_recovery_failed(self):
        ops = _derive(supervisor_alive=False, status_age_seconds=900.0,
                      alerts=[{"event_type": "COLLECTOR_RESTART_INITIATED"}, {"event_type": "RECOVERY_FAILED"}])
        self.assertEqual(ops.supervisor.state, cs.SUPERVISOR_RECOVERY_FAILED)
        self.assertTrue(ops.recovery_failed)
        self.assertEqual(_derive(supervisor_alive=False, status_age_seconds=900.0).supervisor.state,
                         cs.SUPERVISOR_STOPPED)

    def test_auth_restart_clears_waiting_condition_and_db_recovery(self):
        ops = _derive(alerts=[{"event_type": "SESSION_EXPIRED"}, {"event_type": "COLLECTOR_RESTART_INITIATED"}])
        self.assertEqual(ops.supervisor.state, cs.SUPERVISOR_ACTIVE)
        self.assertEqual(ops.restart_count, 1)
        db = _derive(status_age_seconds=900.0, alerts=[{"event_type": "DATABASE_UNAVAILABLE"}])
        self.assertEqual((db.supervisor.state, db.database.state), (cs.SUPERVISOR_WAITING_FOR_DB, cs.DB_UNAVAILABLE))
        rec = _derive(alerts=[{"event_type": "DATABASE_UNAVAILABLE"}, {"event_type": "DATABASE_RECOVERED"}])
        self.assertEqual(rec.supervisor.state, cs.SUPERVISOR_ACTIVE)

    def test_fresh_state_file_is_authoritative(self):
        sf = {"schema": SCHEMA, "supervisor_state": "RECOVERY_WAITING_FOR_DB", "collector_running": False,
              "db_available": False, "restart_attempts": 2, "last_reason": "PostgreSQL unavailable",
              "updated_at": (NOW - timedelta(seconds=4)).isoformat()}
        ops = _derive(state_file=sf)  # status log looks fresh, but the supervisor says the child is down
        self.assertEqual(ops.supervisor.state, cs.SUPERVISOR_WAITING_FOR_DB)
        self.assertEqual(ops.collector.state, cs.COLLECTOR_STOPPED)
        self.assertEqual(ops.database.state, cs.DB_UNAVAILABLE)
        self.assertEqual(ops.restart_count, 2)
        stale = dict(sf, updated_at=(NOW - timedelta(minutes=10)).isoformat())
        self.assertEqual(_derive(state_file=stale).supervisor.source, "LOCK_AND_ALERT_LOG")
        self.assertEqual(_derive(state_file=sf, supervisor_alive=False).supervisor.state, cs.SUPERVISOR_STOPPED)


class SupervisorStateFileTests(unittest.TestCase):
    def test_atomic_roundtrip_and_schema_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "logs" / "state.json"
            rec = SupervisorStateRecord(
                supervisor_pid=123, supervisor_state="RECOVERY_MONITORING", collector_pid=456,
                collector_running=True, last_fresh_status_at=None, auth_state="VALID", auth_detail="verified",
                db_available=True, restart_attempts=0, last_reason=None, clock_event=None,
                updated_at=NOW.isoformat())
            self.assertTrue(write_state_atomic(p, rec))
            self.assertEqual(read_state(p)["collector_pid"], 456)
            self.assertEqual(list(p.parent.glob("*.tmp")), [])
            p.write_text(json.dumps({"schema": "other"}), encoding="utf-8")
            self.assertIsNone(read_state(p))
            p.write_text("{broken", encoding="utf-8")
            self.assertIsNone(read_state(p))


class DashboardBoundaryTests(unittest.TestCase):
    def _root(self, tmp: str) -> Path:
        import shutil

        root = Path(tmp)
        for d in ("config", "logs", "runtime"):
            (root / d).mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / "config" / "nse_calendar.json", root / "config" / "nse_calendar.json")
        return root

    def test_lock_with_day_old_status_reports_stopped_collector_and_waiting_supervisor(self):
        from src.desktop_app.boundary import LocalDeskEngineBoundary
        from tests.test_desk_ops import collector_status

        now = datetime(2026, 12, 23, 13, 40, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            status = root / "logs" / "nifty_collector_status.jsonl"
            status.write_text(json.dumps({"event": "status", "status": collector_status(
                connected=True, last_tick_at=(now - timedelta(days=1)).isoformat(), accepted_ticks=5)}) + "\n",
                encoding="utf-8")
            day_old = now.timestamp() - 86400
            os.utime(status, (day_old, day_old))
            alerts = root / "logs" / "nifty_monitoring_alerts.jsonl"
            with alerts.open("w", encoding="utf-8") as fh:
                for i in range(30000):  # ~4 MB: must be tail-read, not fully loaded
                    fh.write(json.dumps({"event_type": "SESSION_EXPIRED", "severity": "CRITICAL",
                                         "occurred_at": now.isoformat(), "message": f"expired {i}"}) + "\n")
            original_read_text = Path.read_text

            def guarded_read_text(path_self, *a, **k):
                if Path(path_self).name == alerts.name:
                    raise AssertionError("alert log must not be fully re-read")
                return original_read_text(path_self, *a, **k)

            with mock.patch("src.desktop_app.boundary.SingleInstanceCollectorLock.is_locked_by_other",
                            return_value=True), \
                    mock.patch.object(Path, "read_text", guarded_read_text):
                snap = LocalDeskEngineBoundary(project_root=root, now_fn=lambda: now).read_dashboard()
            self.assertEqual(snap.collector_process_state, "STOPPED")
            self.assertEqual(snap.supervisor_state, "WAITING_FOR_AUTH")
            self.assertEqual(snap.database_state, "UNKNOWN")
            self.assertEqual(snap.market_data_connection, "DISCONNECTED")
            self.assertNotIn("SUPERVISED COLLECTOR ACTIVE", snap.trading_engine_status)
            self.assertEqual(snap.recent_events[0].message, "expired 29999")

    def test_supervisor_state_file_drives_badges_when_fresh(self):
        from src.desktop_app.boundary import LocalDeskEngineBoundary

        now = datetime(2026, 12, 23, 13, 40, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            root = self._root(tmp)
            rec = SupervisorStateRecord(
                supervisor_pid=1, supervisor_state="RECOVERY_WAITING_FOR_DB", collector_pid=None,
                collector_running=False, last_fresh_status_at=None, auth_state="VALID", auth_detail="verified",
                db_available=False, restart_attempts=1, last_reason="PostgreSQL unavailable",
                clock_event=None, updated_at=(now - timedelta(seconds=3)).isoformat())
            write_state_atomic(root / "logs" / "nifty_collector_supervisor_state.json", rec)
            with mock.patch("src.desktop_app.boundary.SingleInstanceCollectorLock.is_locked_by_other",
                            return_value=True):
                snap = LocalDeskEngineBoundary(project_root=root, now_fn=lambda: now).read_dashboard()
            self.assertEqual(snap.supervisor_state, "WAITING_FOR_DB")
            self.assertEqual(snap.database_state, "UNAVAILABLE")
            self.assertEqual(snap.recovery_attempt_count, 1)


# ---------------------------------------------------------------- resilient supervisor
def _snap(now, *, auth=True, db=True, healthy=True, feed="HEALTHY", market_open=True, reasons=()):
    return SubsystemHealthSnapshot(
        symbol="NSE:NIFTY 50", assessed_at=now, session_type="NORMAL", is_market_open=market_open,
        collector_alive=True, websocket_connected=healthy, last_tick_at=now if healthy else None,
        tick_age_seconds=0.0 if healthy else None, auth_valid=auth, db_available=db,
        reconciliation_caught_up=True, reconciliation_session_expired=False, feed_overall_state=feed,
        is_operational_healthy=healthy, reasons=tuple(reasons))


class _FakeMonitor:
    def __init__(self, auth_probe):
        self.auth_probe = auth_probe
        self.feed_ok = True
        self.db_ok = True

    def assess(self, *, collector_summary, collector_alive, now, emit_alerts=True):
        auth = bool(self.auth_probe())
        healthy = auth and self.db_ok and self.feed_ok and collector_alive
        return _snap(now, auth=auth, db=self.db_ok, healthy=healthy,
                     feed="HEALTHY" if self.feed_ok else "FEED_STALE",
                     reasons=() if self.feed_ok else ("tick_stream_stale",))

    def emit_alerts_for(self, snap):
        pass


class _FakeRunner:
    def __init__(self):
        self.alive = False
        self.starts = 0
        self.stops = 0
        self.pid = 4242

    def start(self):
        self.alive = True
        self.starts += 1

    def stop(self):
        self.alive = False
        self.stops += 1

    def is_alive(self):
        return self.alive

    def latest_status_summary(self):
        return {"connected": True}

    def fresh_status_summary(self):
        return {"connected": True}


class _FakeLock:
    def acquire(self):
        pass

    def release(self):
        pass


class ResilientSupervisorTests(unittest.TestCase):
    def _build(self, tmp, verify):
        clock = _Clock(datetime(2026, 12, 23, 10, 0, tzinfo=IST))
        mono = {"t": 0.0}
        probe = CachedAuthProbe(verify, now_fn=clock, timeout_seconds=2.0, valid_ttl_seconds=300,
                                invalid_ttl_seconds=60)
        monitor = _FakeMonitor(probe)
        runner = _FakeRunner()
        sup = ResilientCollectorRecoverySupervisor(
            runner=runner, monitor=monitor, lock=_FakeLock(), now_fn=clock,
            policy=RecoveryPolicy(max_restart_attempts=3, healthy_confirmation_seconds=0),
            clock=ClockJumpDetector(expected_interval_seconds=5, monotonic_fn=lambda: mono["t"],
                                    wall_fn=clock),
            auth_probe=probe, state_path=Path(tmp) / "state.json", resume_grace_seconds=60)
        return sup, clock, mono, probe, monitor, runner

    def _step(self, sup, clock, mono, seconds=5.0):
        clock.advance(seconds)
        mono["t"] += seconds
        return sup.step()

    def test_auth_expiry_parks_then_renewal_restarts_collector_once(self):
        mode = {"expired": False}

        def verify():
            if mode["expired"]:
                raise KiteSessionExpiredError("x")

        with tempfile.TemporaryDirectory() as tmp:
            sup, clock, mono, probe, _, runner = self._build(tmp, verify)
            sup.start()
            self._step(sup, clock, mono)
            mode["expired"] = True
            probe.invalidate()
            self._step(sup, clock, mono)
            self.assertEqual(sup.status().state, RECOVERY_WAITING_FOR_AUTH)
            calls_before = probe.verify_calls
            for _ in range(10):  # 50 s parked: expired session re-verified at most once per 60 s
                self._step(sup, clock, mono)
            self.assertLessEqual(probe.verify_calls - calls_before, 1)
            mode["expired"] = False
            probe.invalidate()  # owner renewed the session
            self._step(sup, clock, mono)
            self.assertEqual(runner.starts, 2)  # initial start + one clean restart after renewal
            state = read_state(Path(tmp) / "state.json")
            self.assertEqual(state["collector_pid"], 4242)
            self.assertTrue(state["collector_running"])

    def test_network_blip_does_not_park_or_restart(self):
        mode = {"net": False}

        def verify():
            if mode["net"]:
                raise KiteNetworkError("blip")

        with tempfile.TemporaryDirectory() as tmp:
            sup, clock, mono, probe, _, runner = self._build(tmp, verify)
            sup.start()
            self._step(sup, clock, mono)
            mode["net"] = True
            probe.invalidate()
            self._step(sup, clock, mono)
            self.assertEqual(sup.status().state, RECOVERY_MONITORING)
            self.assertEqual(runner.starts, 1)
            self.assertEqual(read_state(Path(tmp) / "state.json")["auth_state"], AUTH_UNKNOWN)

    def test_resume_after_sleep_grants_reconnect_grace_and_rechecks_auth(self):
        with tempfile.TemporaryDirectory() as tmp:
            sup, clock, mono, probe, monitor, runner = self._build(tmp, lambda: None)
            sup.start()
            self._step(sup, clock, mono)
            calls = probe.verify_calls
            monitor.feed_ok = False  # WebSocket dropped while the laptop slept
            self._step(sup, clock, mono, seconds=3600)
            self.assertEqual(len(sup.clock_events), 1)
            self.assertGreater(probe.verify_calls, calls)  # cache invalidated on resume
            for _ in range(5):  # 25 s inside the 60 s grace: no restart burned
                self._step(sup, clock, mono)
            self.assertEqual(runner.starts, 1)
            self.assertIn("RESUME_AFTER_GAP", read_state(Path(tmp) / "state.json")["clock_event"])
            for _ in range(12):  # grace over and still stale -> normal bounded recovery
                self._step(sup, clock, mono)
            self.assertGreaterEqual(runner.starts, 2)

    def test_resume_within_grace_recovers_without_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            sup, clock, mono, _, monitor, runner = self._build(tmp, lambda: None)
            sup.start()
            self._step(sup, clock, mono)
            monitor.feed_ok = False
            self._step(sup, clock, mono, seconds=1800)
            self._step(sup, clock, mono)
            monitor.feed_ok = True  # kiteconnect reconnected by itself
            for _ in range(20):
                self._step(sup, clock, mono)
            self.assertEqual(runner.starts, 1)
            self.assertEqual(sup.status().state, RECOVERY_MONITORING)


# ---------------------------------------------------------------- graceful stop / orphan prevention
_CHILD = textwrap.dedent(
    """
    import signal, sys, time
    from pathlib import Path
    sys.path.insert(0, {repo!r})
    from src.operations.collector_launcher import install_break_bridge
    marker = Path({marker!r})
    stop = {{"flag": False}}
    def _h(signum, frame):
        stop["flag"] = True
    install_break_bridge()
    if {ignore!r}:
        signal.signal(signal.SIGINT, lambda *_: None)
        if hasattr(signal, "SIGBREAK"):
            signal.signal(signal.SIGBREAK, lambda *_: None)
    else:
        signal.signal(signal.SIGINT, _h)
        signal.signal(signal.SIGTERM, _h)
    marker.with_suffix(".ready").write_text("ready")
    deadline = time.time() + 60
    while not stop["flag"] and time.time() < deadline:
        time.sleep(0.05)
    marker.write_text("final_status flushed")
    """
)


class GracefulStopTests(unittest.TestCase):
    def _spawn(self, tmp: str, *, ignore: bool):
        marker = Path(tmp) / "final.txt"
        code = _CHILD.format(repo=str(REPO), marker=str(marker), ignore=ignore)
        proc = subprocess.Popen([sys.executable, "-c", code], creationflags=NEW_PROCESS_GROUP_FLAGS)
        ready = marker.with_suffix(".ready")
        deadline = time.time() + 60
        while not ready.exists() and time.time() < deadline:
            time.sleep(0.05)
        self.assertTrue(ready.exists(), "child did not start")
        return proc, marker

    def test_graceful_stop_lets_child_flush_final_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc, marker = self._spawn(tmp, ignore=False)
            try:
                outcome = graceful_stop(proc, graceful_timeout=20)
            finally:
                if proc.poll() is None:
                    proc.kill()
            if outcome.method != STOP_GRACEFUL and "stop_request_failed" in outcome.detail:
                self.skipTest(f"no console for CTRL_BREAK in this environment: {outcome.detail}")
            self.assertEqual(outcome.method, STOP_GRACEFUL)
            self.assertEqual(marker.read_text(), "final_status flushed")

    def test_unresponsive_child_is_terminated_within_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc, _ = self._spawn(tmp, ignore=True)
            started = time.monotonic()
            outcome = graceful_stop(proc, graceful_timeout=1.0, terminate_timeout=5.0)
            self.assertEqual(outcome.method, STOP_TERMINATED)
            self.assertIsNotNone(proc.poll())
            self.assertLess(time.monotonic() - started, 15)

    @unittest.skipUnless(IS_WINDOWS, "Windows Job Objects")
    def test_kill_on_close_job_reaps_child_when_supervisor_handle_closes(self):
        job = KillOnCloseJob()
        self.assertTrue(job.available)
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        try:
            self.assertTrue(job.assign(proc.pid))
            job.close()
            proc.wait(timeout=10)
            self.assertIsNotNone(proc.returncode)
        finally:
            if proc.poll() is None:
                proc.kill()

    def test_launcher_bridge_forwards_sigbreak_to_current_sigint_handler(self):
        import signal

        if not hasattr(signal, "SIGBREAK"):
            self.skipTest("SIGBREAK is Windows-only")
        previous_break = signal.getsignal(signal.SIGBREAK)
        previous_int = signal.getsignal(signal.SIGINT)
        seen = []
        try:
            signal.signal(signal.SIGINT, lambda s, f: seen.append(s))
            self.assertTrue(install_break_bridge())
            signal.getsignal(signal.SIGBREAK)(signal.SIGBREAK, None)
            self.assertEqual(seen, [signal.SIGBREAK])
        finally:
            signal.signal(signal.SIGBREAK, previous_break)
            signal.signal(signal.SIGINT, previous_int)


class GracefulRunnerTests(unittest.TestCase):
    def test_runner_uses_launcher_new_process_group_and_job(self):
        launched = {}

        class _P:
            pid = 999

            def poll(self):
                return None

        def fake_popen(cmd, **kw):
            launched.update(cmd=cmd, **kw)
            return _P()

        job = mock.Mock()
        job.assign.return_value = True
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch("src.monitoring.nifty_ops_connection.require_nifty_ops_dsn", return_value="x"), \
                mock.patch.dict(os.environ, {"NIFTY_OPS_DSN": "synthetic-placeholder"}):
            runner = GracefulSubprocessCollectorRunner(status_log_path=Path(tmp) / "s.jsonl", popen=fake_popen,
                                                       job=job)
            runner.start()
        self.assertEqual(launched["cmd"][1:3], ["-m", COLLECTOR_LAUNCHER_MODULE])
        self.assertNotIn("--persist", launched["cmd"])
        self.assertIn("--reconcile", launched["cmd"])
        self.assertNotIn("NIFTY_OPS_DSN", launched["env"])
        self.assertEqual(launched["creationflags"], NEW_PROCESS_GROUP_FLAGS)
        job.assign.assert_called_once_with(999)
        self.assertEqual(runner.pid, 999)
        self.assertTrue(runner.job_assigned)
        self.assertNotIn("synthetic-placeholder", " ".join(launched["cmd"]))


class AtomicLockTests(unittest.TestCase):
    def test_claim_serialises_acquisition_and_lock_is_written_atomically(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock_path = Path(tmp) / "sup.lock"
            lock = AtomicSingleInstanceLock(lock_path)
            claim = lock_path.with_name(lock_path.name + ".claim")
            claim.write_text("other supervisor acquiring")
            with self.assertRaises(DuplicateCollectorError):
                lock.acquire()
            old = time.time() - 120
            os.utime(claim, (old, old))  # crashed acquirer's stale claim is reclaimed
            record = lock.acquire()
            self.assertEqual(json.loads(lock_path.read_text(encoding="utf-8"))["pid"], record.pid)
            self.assertFalse(claim.exists())
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])
            lock.release()
            self.assertFalse(lock_path.exists())


# ---------------------------------------------------------------- collector boundary and wiring
def _closure(root: str) -> set[str]:
    def module_file(name):
        p = REPO.joinpath(*name.split("."))
        if (p / "__init__.py").exists():
            return p / "__init__.py"
        return p.with_suffix(".py") if p.with_suffix(".py").exists() else None

    seen, stack = set(), [root]
    while stack:
        name = stack.pop()
        if name in seen or module_file(name) is None:
            continue
        seen.add(name)
        f = module_file(name)
        pkg = name if f.name == "__init__.py" else name.rsplit(".", 1)[0]
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    parts = pkg.split(".")[: len(pkg.split(".")) - node.level + 1]
                    base = ".".join(parts + ([base] if base else []))
                mods = [base] + [f"{base}.{a.name}" for a in node.names]
            for m in mods:
                parts = m.split(".")
                for i in range(1, len(parts) + 1):
                    if parts[0] == "src":
                        stack.append(".".join(parts[:i]))
    return seen


class CollectorBoundaryTests(unittest.TestCase):
    def test_operations_package_is_outside_the_collector_import_closure(self):
        closure = _closure("src.integrations.kite.collector_cli")
        self.assertIn("src.monitoring.recovery", closure)  # sanity: the closure is being followed
        self.assertFalse({m for m in closure if m.startswith("src.operations")})
        self.assertFalse({m for m in closure if m.startswith(("src.execution", "src.broker_auth"))})

    def test_supervisor_cli_wires_m4_1_components(self):
        source = (REPO / "src" / "monitoring" / "supervisor_cli.py").read_text(encoding="utf-8")
        for name in ("CachedAuthProbe", "DedupAlertManager", "GracefulSubprocessCollectorRunner",
                     "ResilientCollectorRecoverySupervisor", "AtomicSingleInstanceLock", "ClockJumpDetector"):
            self.assertIn(name, source)
        self.assertNotIn("def _auth_probe", source)


if __name__ == "__main__":
    unittest.main()
