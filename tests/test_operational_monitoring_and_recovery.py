"""Deterministic tests for L10.3 Operational Monitoring, Feed Health & Recovery."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest
import uuid
from zoneinfo import ZoneInfo

from src.database.connection import get_connection
from src.integrations.kite.feed_health import (
    CONNECTION_CONNECTED,
    CONNECTION_DISCONNECTED,
    HEALTH_FEED_DISCONNECTED,
    HEALTH_FEED_STALE,
    HEALTH_HEALTHY,
    HEALTH_MARKET_CLOSED,
    HEALTH_MARKET_HOLIDAY,
)
from src.market_data.calendar import (
    SESSION_TYPE_HOLIDAY,
    SESSION_TYPE_REGULAR,
    VERIFICATION_VERIFIED,
    CalendarEntry,
    NseMarketCalendar,
)
from src.monitoring import (
    ALERT_COLLECTOR_RECOVERY_SUCCEEDED,
    ALERT_COLLECTOR_RESTART_INITIATED,
    ALERT_DATABASE_RECOVERED,
    ALERT_DATABASE_UNAVAILABLE,
    ALERT_FEED_DISCONNECTED,
    ALERT_FEED_STALE,
    ALERT_MARKET_SESSION_CLOSED,
    ALERT_MARKET_SESSION_OPENED,
    ALERT_RECOVERY_FAILED,
    ALERT_SESSION_EXPIRED,
    MONITORING_AUTH_INVALID,
    MONITORING_DATA_STALE,
    MONITORING_DB_UNAVAILABLE,
    MONITORING_FEED_UNHEALTHY,
    MONITORING_RECONCILIATION_INCOMPLETE,
    RECOVERY_BACKOFF_WAIT,
    RECOVERY_FAILED,
    RECOVERY_MONITORING,
    RECOVERY_WAITING_FOR_AUTH,
    RECOVERY_WAITING_FOR_DB,
    AlertManager,
    CollectorRecoverySupervisor,
    DuplicateCollectorError,
    JsonlAlertSink,
    NullExternalAlertAdapter,
    OperationalFeedMonitor,
    OperationalHealthThresholds,
    RecoveryPolicy,
    RiskMonitoringGate,
    SingleInstanceCollectorLock,
)
from src.operational_risk import (
    EntryAuthorizationRequest,
    InstrumentSizingRegistry,
    PersistentOperationalRiskGuard,
    TradableInstrumentSpec,
)
from src.risk.config import TradeCosts

IST = ZoneInfo("Asia/Kolkata")
TEST_DAY = date(2099, 3, 2)
TEST_HOLIDAY = date(2099, 3, 3)


def _test_calendar() -> NseMarketCalendar:
    return NseMarketCalendar(
        entries=(
            CalendarEntry(
                trading_date=TEST_DAY,
                session_type=SESSION_TYPE_REGULAR,
                open_time=time(9, 15),
                close_time=time(15, 30),
                source="L10.3 test",
                verification_status=VERIFICATION_VERIFIED,
            ),
            CalendarEntry(
                trading_date=TEST_HOLIDAY,
                session_type=SESSION_TYPE_HOLIDAY,
                source="L10.3 test",
                verification_status=VERIFICATION_VERIFIED,
            ),
        ),
        verified_date_ranges=((TEST_DAY, TEST_HOLIDAY),),
    )


def _healthy_summary(now: datetime, *, tick_age_seconds: int = 2) -> dict:
    last_tick = (now - timedelta(seconds=tick_age_seconds)).isoformat()
    last_1m = (now.replace(second=0, microsecond=0) - timedelta(minutes=1)).isoformat()
    last_5m = (now.replace(minute=(now.minute // 5) * 5, second=0, microsecond=0) - timedelta(minutes=5)).isoformat()
    return {
        "connection_state": CONNECTION_CONNECTED,
        "connected": True,
        "last_tick_at": last_tick,
        "accepted_ticks": 120,
        "rejected_ticks": 0,
        "late_ticks": 0,
        "dropped_ticks": 0,
        "disconnect_count": 0,
        "reconnect_attempts": 0,
        "stale_feed_events": 0,
        "latest_1m_timestamp": last_1m,
        "latest_5m_timestamp": last_5m,
        # Flat keys exactly as live_feed.status_summary() writes them, plus the nested dicts that
        # paper_health_providers.normalise_collector_summary() adds for the paper pipeline's bridge.
        "persistence": {"enabled": True, "unpersisted_candles": 0, "persisted_candles": 10},
        "reconciliation": {"enabled": True, "caught_up": True, "session_expired": False},
        "persistence_enabled": True,
        "persistence_healthy": True,
        "unpersisted_candles": 0,
        "persisted_candles": 10,
        "overflow_events": 0,
        "capacity_exhausted": False,
        "last_persistence_error": None,
        "reconciliation_enabled": True,
        "reconcile_healthy": True,
        "session_expired": False,
        "caught_up": True,
        "pending_windows": 0,
        "retry_pending_windows": 0,
        "failed_windows": 0,
        "reconcile_errors": 0,
        "historical_api_calls_failed": 0,
        "unresolved_gap_windows": 0,
        "unresolved_missing_bars": 0,
        "exhausted_gap_windows": 0,
        "calendar_coverage_unknown": False,
    }


class FakeCollectorRunner:
    """Deterministic fake CollectorProcessRunner for recovery state-machine tests."""

    def __init__(self) -> None:
        self.alive = False
        self.starts = 0
        self.stops = 0
        self.summary: dict | None = None

    def start(self) -> None:
        self.starts += 1
        self.alive = True

    def is_alive(self) -> bool:
        return self.alive

    def stop(self) -> None:
        self.stops += 1
        self.alive = False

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


class TestFeedHealthAndAlerts(unittest.TestCase):
    """Tests for feed health, off-hours handling, session transitions, and alerts."""

    def test_fresh_stale_off_hours_holiday_and_session_boundary_alerts(self) -> None:
        cal = _test_calendar()
        alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
        monitor = OperationalFeedMonitor(
            calendar=cal,
            thresholds=OperationalHealthThresholds(tick_stale_after_seconds=15),
            alert_manager=alerts,
        )

        # 1. Before market hours (09:10 IST): no ticks is MARKET_CLOSED, NOT a feed failure
        pre_open = datetime(2099, 3, 2, 9, 10, tzinfo=IST)
        snap_pre = monitor.assess(
            collector_summary={"connection_state": CONNECTION_DISCONNECTED, "connected": False,
                                 "persistence_enabled": False, "reconciliation_enabled": False},
            collector_alive=False,
            now=pre_open,
        )
        self.assertEqual(snap_pre.feed_overall_state, HEALTH_MARKET_CLOSED)
        self.assertTrue(snap_pre.is_operational_healthy)

        # 2. Session opens (09:20 IST) with fresh tick -> MARKET_SESSION_OPENED alert + HEALTHY
        open_time = datetime(2099, 3, 2, 9, 20, 10, tzinfo=IST)
        snap_fresh = monitor.assess(
            collector_summary=_healthy_summary(open_time, tick_age_seconds=3),
            collector_alive=True,
            now=open_time,
        )
        self.assertEqual(snap_fresh.feed_overall_state, HEALTH_HEALTHY)
        self.assertTrue(snap_fresh.is_operational_healthy)
        self.assertTrue(any(e.event_type == ALERT_MARKET_SESSION_OPENED for e in alerts.history))

        # 3. Stale tick (25s > 15s) during active session -> FEED_STALE + alert
        snap_stale = monitor.assess(
            collector_summary=_healthy_summary(open_time, tick_age_seconds=25),
            collector_alive=True,
            now=open_time,
        )
        self.assertEqual(snap_stale.feed_overall_state, HEALTH_FEED_STALE)
        self.assertFalse(snap_stale.is_operational_healthy)
        self.assertTrue(any(e.event_type == ALERT_FEED_STALE for e in alerts.history))

        # 4. Session closes (15:35 IST) -> MARKET_SESSION_CLOSED + MARKET_CLOSED
        post_close = datetime(2099, 3, 2, 15, 35, tzinfo=IST)
        snap_post = monitor.assess(
            collector_summary={"connection_state": CONNECTION_DISCONNECTED, "connected": False,
                                 "persistence_enabled": False, "reconciliation_enabled": False},
            collector_alive=False,
            now=post_close,
        )
        self.assertEqual(snap_post.feed_overall_state, HEALTH_MARKET_CLOSED)
        self.assertTrue(snap_post.is_operational_healthy)
        self.assertTrue(any(e.event_type == ALERT_MARKET_SESSION_CLOSED for e in alerts.history))

        # 5. Holiday -> MARKET_HOLIDAY, operational_healthy=True
        holiday_dt = datetime(2099, 3, 3, 11, 0, tzinfo=IST)
        snap_holiday = monitor.assess(
            collector_summary={"connection_state": CONNECTION_DISCONNECTED, "connected": False,
                                 "persistence_enabled": False, "reconciliation_enabled": False},
            collector_alive=False,
            now=holiday_dt,
        )
        self.assertEqual(snap_holiday.feed_overall_state, HEALTH_MARKET_HOLIDAY)
        self.assertTrue(snap_holiday.is_operational_healthy)

    def test_jsonl_alert_sink_redacts_secrets_and_null_adapter_never_fakes_delivery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "alerts.jsonl"
            sink_jsonl = JsonlAlertSink(log_path, secrets=("super-secret-token",))
            sink_ext = NullExternalAlertAdapter()
            manager = AlertManager(sinks=(sink_jsonl, sink_ext))
            _, results = manager.emit(
                event_type=ALERT_FEED_DISCONNECTED,
                severity="CRITICAL",
                message="Disconnected with token super-secret-token",
                occurred_at=datetime(2099, 3, 2, 10, 0, tzinfo=IST),
            )
            self.assertTrue(results[0].delivered)
            self.assertFalse(results[1].delivered)
            self.assertEqual(results[1].reason, "NO_EXTERNAL_PROVIDER_CONFIGURED")
            content = log_path.read_text(encoding="utf-8")
            self.assertNotIn("super-secret-token", content)
            self.assertIn("[REDACTED]", content)


class TestRecoverySupervisor(unittest.TestCase):
    """Tests for bounded exponential backoff, single-instance lock, auth/DB recovery."""

    def test_duplicate_collector_prevented_and_stale_lock_reclaimed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lock_path = Path(tmp) / "collector.lock"
            # Write a fake lock owned by a different PID that does not exist (9999999)
            lock_path.write_text(
                '{"host": "localhost", "pid": 9999999, "started_at": "2020-01-01T00:00:00+00:00", "role": "test"}',
                encoding="utf-8",
            )
            lock1 = SingleInstanceCollectorLock(lock_path)
            # Dead/other-host uninspectable lock fails closed only if uninspectable; let's test same-host dead PID
            from src.desk_control.process import host_name

            lock_path.write_text(
                f'{{"host": "{host_name()}", "pid": 9999999, "started_at": "2020-01-01T00:00:00+00:00", "role": "test"}}',
                encoding="utf-8",
            )
            lock1.acquire()  # Reclaims dead PID lock cleanly

            # Simulate another live process holding the lock by inspecting current PID via a second lock with mocked different pid check
            from unittest.mock import patch

            lock2 = SingleInstanceCollectorLock(lock_path)
            with patch("src.monitoring.lock.os.getpid", return_value=-1):
                with self.assertRaises(DuplicateCollectorError):
                    lock2.acquire()
            lock1.release()

    def test_disconnect_exit_exponential_backoff_retry_limit_and_recovery_success(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cal = _test_calendar()
            alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
            runner = LaunchScopedCollectorRunner()
            monitor = OperationalFeedMonitor(calendar=cal, alert_manager=alerts)
            lock = SingleInstanceCollectorLock(Path(tmp) / "sup.lock")
            policy = RecoveryPolicy(
                max_restart_attempts=3,
                base_backoff_seconds=5.0,
                max_backoff_seconds=20.0,
                backoff_multiplier=2.0,
            )
            self.assertEqual(policy.healthy_confirmation_seconds, 45.0)  # the default, not overridden here
            sup = CollectorRecoverySupervisor(
                runner=runner,
                monitor=monitor,
                lock=lock,
                alert_manager=alerts,
                policy=policy,
            )

            def disconnected(now: datetime) -> dict:
                return {
                    "connection_state": CONNECTION_DISCONNECTED,
                    "connected": False,
                    "reconciliation": {"caught_up": True, "session_expired": False},
                }

            def recovered_alerts() -> list:
                return [e for e in alerts.history if e.event_type == ALERT_COLLECTOR_RECOVERY_SUCCEEDED]

            t0 = datetime(2099, 3, 2, 10, 0, 10, tzinfo=IST)
            runner.emit(_healthy_summary(t0, tick_age_seconds=2))  # written before the launch: stale for it
            sup.start()
            self.assertEqual(runner.starts, 1)

            # Collector crash -> backoff 5 s
            runner.alive = False
            sup.step(now=t0)
            self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)
            self.assertEqual(sup.status().next_retry_at, t0 + timedelta(seconds=5))

            # Restart #1 at t1
            t1 = t0 + timedelta(seconds=5)
            sup.step(now=t1)
            self.assertEqual(runner.starts, 2)
            self.assertEqual(sup.status().attempt_count, 1)

            # 1. The stale pre-launch healthy record neither resets counters nor confirms recovery.
            for seconds in (1, 2, 10):
                sup.step(now=t1 + timedelta(seconds=seconds))
                self.assertIsNone(runner.fresh_status_summary())
                self.assertEqual(sup.status().attempt_count, 1)
                self.assertEqual(recovered_alerts(), [])

            # 2. First fresh healthy record after the launch starts confirmation; recovery not yet marked.
            t2 = t1 + timedelta(seconds=2)
            runner.emit(_healthy_summary(t2, tick_age_seconds=1))
            sup.step(now=t2)
            self.assertEqual(sup.status().state, RECOVERY_MONITORING)
            self.assertEqual(sup.status().attempt_count, 1)
            self.assertEqual(recovered_alerts(), [])

            # 3. Healthy for 44 s of a 45 s window: still not recovered.
            t2b = t2 + timedelta(seconds=44)
            runner.emit(_healthy_summary(t2b, tick_age_seconds=1))
            sup.step(now=t2b)
            self.assertEqual(sup.status().attempt_count, 1)
            self.assertEqual(recovered_alerts(), [])

            # 4. Unhealthy sample during confirmation: escalates and discards the window.
            t3 = t2b + timedelta(seconds=1)
            runner.emit(disconnected(t3))
            sup.step(now=t3)
            self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)
            self.assertEqual(sup.status().attempt_count, 1)  # counted when the restart executes, not when scheduled
            retry = sup.status().next_retry_at
            self.assertIsNotNone(retry)
            sup.step(now=retry)  # restart #2 on its own launch
            self.assertEqual(runner.starts, 3)
            self.assertEqual(sup.status().attempt_count, 2)

            # 5. The old window (started at t2) must not carry over: 44 s of fresh health from the new
            #    launch, which is already past t2 + 45 s, must still not reset the counters.
            t4 = retry + timedelta(seconds=1)
            runner.emit(_healthy_summary(t4, tick_age_seconds=1))
            sup.step(now=t4)
            self.assertEqual(sup.status().attempt_count, 2)
            t4b = t4 + timedelta(seconds=44)
            runner.emit(_healthy_summary(t4b, tick_age_seconds=1))
            sup.step(now=t4b)
            self.assertEqual(sup.status().attempt_count, 2)
            self.assertEqual(recovered_alerts(), [])

            # 6. Counters reset only once the complete window has elapsed on fresh healthy evidence.
            t4c = t4 + timedelta(seconds=45)
            runner.emit(_healthy_summary(t4c, tick_age_seconds=1))
            sup.step(now=t4c)
            self.assertEqual(sup.status().state, RECOVERY_MONITORING)
            self.assertEqual(sup.status().attempt_count, 0)
            self.assertEqual(sup.status().last_recovery_at, t4c)
            self.assertEqual(len(recovered_alerts()), 1)

            # Exhaust max_restart_attempts=3 via repeated disconnects: backoff 5, 10, 20, then FAILED.
            cursor = t4c
            for expected_delay in (5, 10, 20):
                runner.emit(disconnected(cursor))
                sup.step(now=cursor)
                self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)
                self.assertEqual(
                    sup.status().next_retry_at, cursor + timedelta(seconds=expected_delay)
                )
                cursor = cursor + timedelta(seconds=expected_delay)
                sup.step(now=cursor)
                cursor = cursor + timedelta(seconds=1)

            # 4th failure exhausts max_restart_attempts=3 -> RECOVERY_FAILED + escalated
            runner.emit(disconnected(cursor))
            sup.step(now=cursor)
            self.assertEqual(sup.status().state, RECOVERY_FAILED)
            self.assertTrue(sup.status().escalated)
            self.assertTrue(any(e.event_type == ALERT_RECOVERY_FAILED for e in alerts.history))
            sup.stop()

    def test_session_expiry_and_db_outage_park_then_recover_on_restoration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cal = _test_calendar()
            alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
            runner = LaunchScopedCollectorRunner()
            state = {"auth": True, "db": True}
            monitor = OperationalFeedMonitor(
                calendar=cal,
                alert_manager=alerts,
                auth_probe=lambda: state["auth"],
                db_probe=lambda: state["db"],
            )
            lock = SingleInstanceCollectorLock(Path(tmp) / "sup2.lock")
            sup = CollectorRecoverySupervisor(
                runner=runner,
                monitor=monitor,
                lock=lock,
                alert_manager=alerts,
            )

            # Healthy evidence is fresh only when emitted after the current launch.
            t0 = datetime(2099, 3, 2, 11, 0, 10, tzinfo=IST)
            sup.start()
            runner.emit(_healthy_summary(t0, tick_age_seconds=1))
            sup.step(now=t0)
            self.assertEqual(sup.status().state, RECOVERY_MONITORING)

            # 1. Session expires -> parks in RECOVERY_WAITING_FOR_AUTH without spin-restarting
            state["auth"] = False
            sup.step(now=t0 + timedelta(seconds=5))
            sup.step(now=t0 + timedelta(seconds=10))
            self.assertEqual(sup.status().state, RECOVERY_WAITING_FOR_AUTH)
            self.assertEqual(runner.starts, 1)  # did not spin-restart while expired
            self.assertTrue(any(e.event_type == ALERT_SESSION_EXPIRED for e in alerts.history))

            # 2. User renews session -> supervisor restarts collector cleanly (start #2)
            state["auth"] = True
            t_renew = t0 + timedelta(seconds=15)
            sup.step(now=t_renew)
            self.assertEqual(runner.starts, 2)
            self.assertTrue(
                any(e.event_type == ALERT_COLLECTOR_RESTART_INITIATED for e in alerts.history)
            )
            # Fresh evidence from the new launch (emitted after start #2).
            runner.emit(_healthy_summary(t_renew + timedelta(seconds=1), tick_age_seconds=1))
            sup.step(now=t_renew + timedelta(seconds=1))
            self.assertEqual(sup.status().state, RECOVERY_MONITORING)

            # 3. Database outage -> parks in RECOVERY_WAITING_FOR_DB, emits ALERT_DATABASE_UNAVAILABLE
            state["db"] = False
            sup.step(now=t_renew + timedelta(seconds=5))
            self.assertEqual(sup.status().state, RECOVERY_WAITING_FOR_DB)
            self.assertTrue(
                any(e.event_type == ALERT_DATABASE_UNAVAILABLE for e in alerts.history)
            )

            # 4. DB restored -> emits ALERT_DATABASE_RECOVERED and restarts collector (start #3)
            state["db"] = True
            t_db_ok = t_renew + timedelta(seconds=10)
            runner.emit(_healthy_summary(t_db_ok, tick_age_seconds=1))
            sup.step(now=t_db_ok)
            self.assertEqual(runner.starts, 3)
            self.assertTrue(
                any(e.event_type == ALERT_DATABASE_RECOVERED for e in alerts.history)
            )
            # Return to monitoring is only on valid fresh evidence from start #3, after the confirmation window.
            runner.emit(_healthy_summary(t_db_ok + timedelta(seconds=1), tick_age_seconds=1))
            sup.step(now=t_db_ok + timedelta(seconds=1))
            self.assertEqual(sup.status().state, RECOVERY_MONITORING)
            self.assertGreater(sup.status().attempt_count, 0)  # not reset before the 45 s window
            sup.stop()

class TestRiskMonitoringGate(unittest.TestCase):
    """Tests that unhealthy monitoring blocks new paper entries and preserves risk state."""

    test_symbol: str
    calendar: NseMarketCalendar
    registry: InstrumentSizingRegistry

    @classmethod
    def setUpClass(cls) -> None:
        cls.test_symbol = f"TEST:MON_{uuid.uuid4().hex[:10]}"
        cls.calendar = _test_calendar()
        cls.registry = InstrumentSizingRegistry(
            {
                cls.test_symbol: TradableInstrumentSpec(
                    symbol=cls.test_symbol,
                    lot_size=1,
                    contract_multiplier=Decimal("1"),
                    is_verified=True,
                )
            }
        )
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO instruments (symbol, exchange, instrument_type, is_fno, is_active)
                VALUES (%s, 'NSE', 'EQUITY', FALSE, TRUE)
                ON CONFLICT (symbol) DO NOTHING
                """,
                (cls.test_symbol,),
            )
            conn.commit()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._cleanup(cls.test_symbol)
        with get_connection() as conn:
            conn.execute("DELETE FROM instruments WHERE symbol = %s", (cls.test_symbol,))
            conn.commit()

    @staticmethod
    def _cleanup(symbol: str) -> None:
        with get_connection() as conn:
            conn.execute("DELETE FROM risk_decision_log WHERE session_date = %s", (TEST_DAY,))
            conn.execute("DELETE FROM daily_risk_state WHERE session_date = %s", (TEST_DAY,))
            conn.execute(
                "DELETE FROM trade_events WHERE trade_id IN (SELECT trade_id FROM trades WHERE symbol = %s)",
                (symbol,),
            )
            conn.execute("DELETE FROM trades WHERE symbol = %s", (symbol,))
            conn.commit()

    def setUp(self) -> None:
        self._cleanup(self.test_symbol)

    def _make_req(self, idx: int) -> EntryAuthorizationRequest:
        return EntryAuthorizationRequest(
            request_id=f"mon-req-{idx}-{uuid.uuid4().hex[:6]}",
            client_trade_id=f"mon-trade-{idx}-{uuid.uuid4().hex[:6]}",
            symbol=self.test_symbol,
            direction="LONG",
            quantity=10,
            entry_price=Decimal("100.00"),
            stop_price=Decimal("92.00"),
            target_price=Decimal("116.00"),
            estimated_costs=TradeCosts(Decimal("8.00"), Decimal("2.00")),
            timestamp=datetime(2099, 3, 2, 10, 0, tzinfo=IST),
            data_age_seconds=2,
            signal_age_seconds=3,
        )

    def test_unhealthy_monitoring_blocks_entry_and_preserves_persisted_state(self) -> None:
        guard = PersistentOperationalRiskGuard(
            connection_factory=get_connection,
            calendar=self.calendar,
            sizing_registry=self.registry,
        )
        now = datetime(2099, 3, 2, 10, 0, 10, tzinfo=IST)
        cal = self.calendar
        flags = {"auth": True, "db": True, "reconciled": True, "tick_age": 2, "connected": True}

        def _snap_provider():
            monitor = OperationalFeedMonitor(
                calendar=cal,
                auth_probe=lambda: flags["auth"],
                db_probe=lambda: flags["db"],
            )
            summary = _healthy_summary(now, tick_age_seconds=flags["tick_age"])
            summary["connected"] = flags["connected"]
            summary["connection_state"] = (
                CONNECTION_CONNECTED if flags["connected"] else CONNECTION_DISCONNECTED
            )
            summary["reconciliation"] = {
                "enabled": True,
                "caught_up": flags["reconciled"],
                "session_expired": not flags["auth"],
            }
            summary["caught_up"] = flags["reconciled"]  # flat keys: what the monitor reads
            summary["session_expired"] = not flags["auth"]
            return monitor.assess(collector_summary=summary, collector_alive=True, now=now)

        gate = RiskMonitoringGate(risk_guard=guard, health_provider=_snap_provider)

        # 1. Open one healthy trade so persisted risk state has entries_count=1, open_positions_count=1
        d1, t1 = gate.authorize_and_open_paper_trade(self._make_req(1))
        self.assertTrue(d1.approved, msg=d1.reason_detail)
        self.assertIsNotNone(t1)

        # 2. Unhealthy monitoring scenarios all deny entry without resetting persisted risk state
        flags["tick_age"] = 30
        d_stale = gate.authorize_entry(self._make_req(2))
        self.assertFalse(d_stale.approved)
        self.assertEqual(d_stale.reason_code, MONITORING_DATA_STALE)
        flags["tick_age"] = 2

        flags["connected"] = False
        d_disc = gate.authorize_entry(self._make_req(3))
        self.assertFalse(d_disc.approved)
        self.assertEqual(d_disc.reason_code, MONITORING_FEED_UNHEALTHY)
        flags["connected"] = True

        flags["reconciled"] = False
        d_rec = gate.authorize_entry(self._make_req(4))
        self.assertFalse(d_rec.approved)
        self.assertEqual(d_rec.reason_code, MONITORING_RECONCILIATION_INCOMPLETE)
        flags["reconciled"] = True

        flags["auth"] = False
        d_auth = gate.authorize_entry(self._make_req(5))
        self.assertFalse(d_auth.approved)
        self.assertEqual(d_auth.reason_code, MONITORING_AUTH_INVALID)
        flags["auth"] = True

        flags["db"] = False
        d_db = gate.authorize_entry(self._make_req(6))
        self.assertFalse(d_db.approved)
        self.assertEqual(d_db.reason_code, MONITORING_DB_UNAVAILABLE)
        flags["db"] = True

        # Persisted risk state & open position are completely intact after outages
        persisted = guard.get_daily_state(TEST_DAY)
        self.assertIsNotNone(persisted)
        self.assertEqual(persisted.entries_count, 1)
        self.assertEqual(persisted.open_positions_count, 1)
        self.assertEqual(persisted.open_risk_reserved, Decimal("90.00"))
