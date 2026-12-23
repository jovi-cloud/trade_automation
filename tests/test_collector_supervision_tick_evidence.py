"""Focused regressions for supervisor tick evidence and post-launch grace.

Offline only: no Kite connect, no collector subprocess, no PostgreSQL.
"""

from __future__ import annotations

import tempfile
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.integrations.kite.config import KiteAuthConfig
from src.integrations.kite.feed_health import (
    CONNECTION_DISCONNECTED,
    FeedHealthConfig,
    HEALTH_FEED_DISCONNECTED,
    HEALTH_FEED_STALE,
    HEALTH_HEALTHY,
    OperationalFeedHealthMonitor,
)
from src.integrations.kite.live_feed import NiftyLiveCollector
from src.integrations.kite.storage import LocalTokenStore
from src.market_data.calendar import (
    CalendarEntry,
    NseMarketCalendar,
    SESSION_TYPE_REGULAR,
    VERIFICATION_VERIFIED,
)
from src.monitoring.alerts import AlertManager, NullExternalAlertAdapter
from src.monitoring.health import OperationalFeedMonitor, OperationalHealthThresholds
from src.monitoring.lock import SingleInstanceCollectorLock
from src.monitoring.recovery import (
    RECOVERY_BACKOFF_WAIT,
    RECOVERY_MONITORING,
    CollectorRecoverySupervisor,
    RecoveryPolicy,
)

IST = ZoneInfo("Asia/Kolkata")


def _calendar() -> NseMarketCalendar:
    return NseMarketCalendar(
        entries=(
            CalendarEntry(
                trading_date=date(2099, 3, 2),
                session_type=SESSION_TYPE_REGULAR,
                open_time=time(9, 15),
                close_time=time(15, 30),
                source="test",
                verification_status=VERIFICATION_VERIFIED,
            ),
        ),
        verified_date_ranges=((date(2099, 3, 2), date(2099, 3, 2)),),
        default_source="test",
    )


def _healthy_summary(now: datetime, *, tick_age_seconds: float = 1.0) -> dict:
    last_tick = (now - timedelta(seconds=tick_age_seconds)).isoformat()
    last_1m = (now.replace(second=0, microsecond=0) - timedelta(minutes=1)).isoformat()
    last_5m = (
        now.replace(minute=(now.minute // 5) * 5, second=0, microsecond=0) - timedelta(minutes=5)
    ).isoformat()
    return {
        "connected": True,
        "last_tick_at": last_tick,
        "accepted_ticks": 120,
        "rejected_ticks": 0,
        "late_ticks": 0,
        "dropped_ticks": 0,
        "disconnect_count": 0,
        "reconnect_attempts": 0,
        "latest_1m_timestamp": last_1m,
        "latest_5m_timestamp": last_5m,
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


class LaunchScopedCollectorRunner:
    def __init__(self) -> None:
        self.alive = False
        self.starts = 0
        self.stops = 0
        self.summary: dict | None = None
        self.records: list[dict] = []
        self._launch_index = 0

    def emit(self, summary: dict) -> None:
        self.records.append(summary)
        self.summary = summary

    def start(self) -> None:
        self.starts += 1
        self.alive = True
        self._launch_index = len(self.records)

    def is_alive(self) -> bool:
        return self.alive

    def stop(self) -> None:
        self.stops += 1
        self.alive = False

    def latest_status_summary(self) -> dict | None:
        return self.summary

    def fresh_status_summary(self) -> dict | None:
        return self.records[-1] if len(self.records) > self._launch_index else None


class LastTickAtStatusSummaryTests(unittest.TestCase):
    def test_last_tick_at_none_without_ticks_and_iso_when_received(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = KiteAuthConfig(
                api_key="test_key",
                api_secret="test_secret",
                token_store_path=Path(tmp) / "session.json",
            )
            collector = NiftyLiveCollector(
                config,
                token_store=LocalTokenStore(config.token_store_path),
                instrument_service=None,
                ticker_factory=lambda *_a, **_k: None,
            )
            summary = collector.status_summary()
            self.assertIn("last_tick_at", summary)
            self.assertIsNone(summary["last_tick_at"])

            received = datetime(2099, 3, 2, 10, 20, 5, tzinfo=IST)
            tick = collector.monitor.process_raw_tick(
                {
                    "instrument_token": 256265,
                    "last_price": 25600.0,
                    "exchange_timestamp": received,
                    "mode": "full",
                    "tradable": False,
                },
                "NIFTY",
                received_at=received,
            )
            self.assertIsNotNone(tick)
            summary2 = collector.status_summary()
            self.assertEqual(summary2["last_tick_at"], received.isoformat())
            self.assertEqual(summary2["accepted_ticks"], 1)


class SupervisorTickAgeFromStatusTests(unittest.TestCase):
    def test_feed_health_computes_tick_age_from_emitted_last_tick_at(self) -> None:
        monitor = OperationalFeedHealthMonitor(
            _calendar(),
            config=FeedHealthConfig(stale_after=timedelta(seconds=15)),
        )
        now = datetime(2099, 3, 2, 10, 30, 0, tzinfo=IST)
        last = now - timedelta(seconds=4)
        report = monitor.assess(
            symbol="NIFTY",
            as_of=now,
            collector_summary={
                **_healthy_summary(now, tick_age_seconds=4),
                "last_tick_at": last.isoformat(),
            },
        )
        self.assertEqual(report.tick_health.last_tick_at, last)
        self.assertAlmostEqual(report.tick_health.tick_age_seconds or -1, 4.0, places=3)
        self.assertFalse(report.tick_health.is_stale)
        self.assertEqual(report.overall_state, HEALTH_HEALTHY)

    def test_missing_last_tick_at_still_marks_stale_when_market_open(self) -> None:
        monitor = OperationalFeedHealthMonitor(
            _calendar(),
            config=FeedHealthConfig(stale_after=timedelta(seconds=15)),
        )
        now = datetime(2099, 3, 2, 10, 30, 0, tzinfo=IST)
        summary = _healthy_summary(now, tick_age_seconds=1)
        summary["last_tick_at"] = None
        summary["latest_1m_timestamp"] = None
        summary["latest_5m_timestamp"] = None
        report = monitor.assess(symbol="NIFTY", as_of=now, collector_summary=summary)
        self.assertIsNone(report.tick_health.tick_age_seconds)
        self.assertTrue(report.tick_health.is_stale)
        self.assertEqual(report.overall_state, HEALTH_FEED_STALE)


class InitialStartupEvidenceGraceTests(unittest.TestCase):
    def test_initial_start_without_status_does_not_false_disconnect(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
            runner = LaunchScopedCollectorRunner()
            monitor = OperationalFeedMonitor(
                calendar=_calendar(),
                alert_manager=alerts,
                thresholds=OperationalHealthThresholds(tick_stale_after_seconds=15),
            )
            policy = RecoveryPolicy(
                max_restart_attempts=3,
                status_evidence_grace_seconds=45.0,
                healthy_confirmation_seconds=45.0,
            )
            clocks = {"now": datetime(2099, 3, 2, 10, 0, 0, tzinfo=IST)}
            sup = CollectorRecoverySupervisor(
                runner=runner,
                monitor=monitor,
                lock=SingleInstanceCollectorLock(Path(tmp) / "lock"),
                alert_manager=alerts,
                policy=policy,
                now_fn=lambda: clocks["now"],
            )
            sup.start()
            self.assertTrue(getattr(sup, "_awaiting_evidence"))
            self.assertEqual(runner.starts, 1)

            for seconds in (0, 5, 20, 44):
                clocks["now"] = datetime(2099, 3, 2, 10, 0, 0, tzinfo=IST) + timedelta(
                    seconds=seconds
                )
                snap = sup.step(now=clocks["now"])
                self.assertEqual(sup.status().state, RECOVERY_MONITORING)
                self.assertEqual(sup.status().attempt_count, 0)
                self.assertIsNone(sup.status().next_retry_at)
                self.assertEqual(snap.feed_overall_state, HEALTH_FEED_DISCONNECTED)

            clocks["now"] = datetime(2099, 3, 2, 10, 0, 45, tzinfo=IST)
            sup.step(now=clocks["now"])
            self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)
            self.assertIn("no collector status evidence after launch", sup.status().last_reason or "")

    def test_fresh_ticks_suppress_candle_stale_only_within_grace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
            runner = LaunchScopedCollectorRunner()
            monitor = OperationalFeedMonitor(
                calendar=_calendar(),
                alert_manager=alerts,
                thresholds=OperationalHealthThresholds(tick_stale_after_seconds=15),
            )
            policy = RecoveryPolicy(
                max_restart_attempts=3,
                status_evidence_grace_seconds=45.0,
                startup_candle_buffer_seconds=20.0,
                healthy_confirmation_seconds=45.0,
            )
            # Launch at 10:00:05 -> 1m deadline 10:01:20, 5m deadline 10:05:20.
            t0 = datetime(2099, 3, 2, 10, 0, 5, tzinfo=IST)
            clocks = {"now": t0}
            sup = CollectorRecoverySupervisor(
                runner=runner,
                monitor=monitor,
                lock=SingleInstanceCollectorLock(Path(tmp) / "lock2"),
                alert_manager=alerts,
                policy=policy,
                now_fn=lambda: clocks["now"],
            )
            sup.start()

            def tick_fresh_1m_only(now: datetime) -> dict:
                base = _healthy_summary(now, tick_age_seconds=2)
                base["latest_5m_timestamp"] = None
                return base

            # Repeated status updates with fresh ticks & 1m candles do not trigger premature 5m stale,
            # nor do they extend the fixed 10:05:20 deadline.
            for offset in (15, 75, 180, 314):
                t_now = t0 + timedelta(seconds=offset)
                clocks["now"] = t_now
                runner.emit(tick_fresh_1m_only(t_now))
                snap = sup.step(now=t_now)
                self.assertEqual(snap.feed_overall_state, HEALTH_FEED_STALE)
                self.assertEqual(sup.status().state, RECOVERY_MONITORING)
                self.assertEqual(sup.status().attempt_count, 0)

            # At 10:05:20 (315s after 10:00:05), 5m startup allowance expires -> escalates.
            t_expired = datetime(2099, 3, 2, 10, 5, 20, tzinfo=IST)
            clocks["now"] = t_expired
            runner.emit(tick_fresh_1m_only(t_expired))
            sup.step(now=t_expired)
            self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)
            self.assertIn("FEED_STALE", sup.status().last_reason or "")

    def test_startup_just_before_5m_boundary_has_short_window(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
            runner = LaunchScopedCollectorRunner()
            monitor = OperationalFeedMonitor(
                calendar=_calendar(),
                alert_manager=alerts,
                thresholds=OperationalHealthThresholds(tick_stale_after_seconds=15),
            )
            policy = RecoveryPolicy(
                max_restart_attempts=3,
                startup_candle_buffer_seconds=20.0,
            )
            # Launch at 09:59:50 -> first 5m boundary is 10:00:00 -> deadline 10:00:20.
            t0 = datetime(2099, 3, 2, 9, 59, 50, tzinfo=IST)
            clocks = {"now": t0}
            sup = CollectorRecoverySupervisor(
                runner=runner,
                monitor=monitor,
                lock=SingleInstanceCollectorLock(Path(tmp) / "lock_before"),
                alert_manager=alerts,
                policy=policy,
                now_fn=lambda: clocks["now"],
            )
            sup.start()

            def tick_fresh_1m_only(now: datetime) -> dict:
                base = _healthy_summary(now, tick_age_seconds=2)
                base["latest_5m_timestamp"] = None
                return base

            t1 = datetime(2099, 3, 2, 10, 0, 10, tzinfo=IST)
            clocks["now"] = t1
            runner.emit(tick_fresh_1m_only(t1))
            sup.step(now=t1)
            self.assertEqual(sup.status().state, RECOVERY_MONITORING)

            t2 = datetime(2099, 3, 2, 10, 0, 20, tzinfo=IST)
            clocks["now"] = t2
            runner.emit(tick_fresh_1m_only(t2))
            sup.step(now=t2)
            self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)

    def test_genuine_1m_candle_staleness_escalates_before_5m_deadline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
            runner = LaunchScopedCollectorRunner()
            monitor = OperationalFeedMonitor(
                calendar=_calendar(),
                alert_manager=alerts,
                thresholds=OperationalHealthThresholds(tick_stale_after_seconds=15),
            )
            policy = RecoveryPolicy(
                max_restart_attempts=3,
                startup_candle_buffer_seconds=20.0,
            )
            # Launch at 10:00:05 -> 1m deadline 10:01:20, 5m deadline 10:05:20.
            t0 = datetime(2099, 3, 2, 10, 0, 5, tzinfo=IST)
            clocks = {"now": t0}
            sup = CollectorRecoverySupervisor(
                runner=runner,
                monitor=monitor,
                lock=SingleInstanceCollectorLock(Path(tmp) / "lock_1m"),
                alert_manager=alerts,
                policy=policy,
                now_fn=lambda: clocks["now"],
            )
            sup.start()

            t1 = datetime(2099, 3, 2, 10, 1, 25, tzinfo=IST)
            clocks["now"] = t1
            summary = _healthy_summary(t1, tick_age_seconds=2)
            summary["latest_1m_timestamp"] = None
            summary["latest_5m_timestamp"] = None
            runner.emit(summary)
            snap = sup.step(now=t1)
            self.assertIn("1m_candle_stale", snap.reasons)
            self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)

    def test_missing_tick_evidence_during_candle_allowance_still_escalates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
            runner = LaunchScopedCollectorRunner()
            monitor = OperationalFeedMonitor(
                calendar=_calendar(),
                alert_manager=alerts,
                thresholds=OperationalHealthThresholds(tick_stale_after_seconds=15),
            )
            policy = RecoveryPolicy(
                max_restart_attempts=3,
                startup_candle_buffer_seconds=20.0,
            )
            t0 = datetime(2099, 3, 2, 10, 0, 5, tzinfo=IST)
            clocks = {"now": t0}
            sup = CollectorRecoverySupervisor(
                runner=runner,
                monitor=monitor,
                lock=SingleInstanceCollectorLock(Path(tmp) / "lock_notick"),
                alert_manager=alerts,
                policy=policy,
                now_fn=lambda: clocks["now"],
            )
            sup.start()

            t1 = datetime(2099, 3, 2, 10, 0, 20, tzinfo=IST)
            clocks["now"] = t1
            summary = _healthy_summary(t1, tick_age_seconds=2)
            summary["last_tick_at"] = None
            summary["latest_1m_timestamp"] = None
            summary["latest_5m_timestamp"] = None
            runner.emit(summary)
            snap = sup.step(now=t1)
            self.assertEqual(snap.feed_overall_state, HEALTH_FEED_STALE)
            self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)

    def test_restart_starts_new_bounded_candle_window(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
            runner = LaunchScopedCollectorRunner()
            monitor = OperationalFeedMonitor(
                calendar=_calendar(),
                alert_manager=alerts,
                thresholds=OperationalHealthThresholds(tick_stale_after_seconds=15),
            )
            policy = RecoveryPolicy(
                max_restart_attempts=3,
                base_backoff_seconds=5.0,
                startup_candle_buffer_seconds=20.0,
            )
            t0 = datetime(2099, 3, 2, 10, 0, 5, tzinfo=IST)
            clocks = {"now": t0}
            sup = CollectorRecoverySupervisor(
                runner=runner,
                monitor=monitor,
                lock=SingleInstanceCollectorLock(Path(tmp) / "lock_restart_candle"),
                alert_manager=alerts,
                policy=policy,
                now_fn=lambda: clocks["now"],
            )
            sup.start()
            runner.emit(_healthy_summary(t0, tick_age_seconds=1))
            sup.step(now=t0)

            # Child dies at 10:06:05 -> restart at 10:06:10 -> new 5m deadline 10:10:20.
            runner.alive = False
            clocks["now"] = datetime(2099, 3, 2, 10, 6, 5, tzinfo=IST)
            sup.step(now=clocks["now"])
            retry = sup.status().next_retry_at
            self.assertIsNotNone(retry)
            clocks["now"] = retry
            sup.step(now=retry)
            self.assertEqual(runner.starts, 2)

            t_within = datetime(2099, 3, 2, 10, 8, 0, tzinfo=IST)
            clocks["now"] = t_within
            s_within = _healthy_summary(t_within, tick_age_seconds=2)
            s_within["latest_5m_timestamp"] = None
            runner.emit(s_within)
            sup.step(now=t_within)
            self.assertEqual(sup.status().state, RECOVERY_MONITORING)

            t_after = datetime(2099, 3, 2, 10, 10, 20, tzinfo=IST)
            clocks["now"] = t_after
            s_after = _healthy_summary(t_after, tick_age_seconds=2)
            s_after["latest_5m_timestamp"] = None
            runner.emit(s_after)
            sup.step(now=t_after)
            self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)

    def test_stale_ticks_within_grace_still_escalate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
            runner = LaunchScopedCollectorRunner()
            monitor = OperationalFeedMonitor(
                calendar=_calendar(),
                alert_manager=alerts,
                thresholds=OperationalHealthThresholds(tick_stale_after_seconds=15),
            )
            policy = RecoveryPolicy(
                max_restart_attempts=3,
                status_evidence_grace_seconds=45.0,
                healthy_confirmation_seconds=45.0,
            )
            t0 = datetime(2099, 3, 2, 10, 20, 0, tzinfo=IST)
            clocks = {"now": t0}
            sup = CollectorRecoverySupervisor(
                runner=runner,
                monitor=monitor,
                lock=SingleInstanceCollectorLock(Path(tmp) / "lock_stale"),
                alert_manager=alerts,
                policy=policy,
                now_fn=lambda: clocks["now"],
            )
            sup.start()

            t1 = t0 + timedelta(seconds=5)
            clocks["now"] = t1
            stale_summary = _healthy_summary(t1, tick_age_seconds=20)
            runner.emit(stale_summary)
            snap = sup.step(now=t1)
            self.assertEqual(snap.feed_overall_state, HEALTH_FEED_STALE)
            self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)
            self.assertIn("FEED_STALE", sup.status().last_reason or "")

    def test_genuine_disconnect_still_escalates_after_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
            runner = LaunchScopedCollectorRunner()
            monitor = OperationalFeedMonitor(calendar=_calendar(), alert_manager=alerts)
            policy = RecoveryPolicy(
                max_restart_attempts=3,
                status_evidence_grace_seconds=45.0,
                healthy_confirmation_seconds=45.0,
            )
            t0 = datetime(2099, 3, 2, 10, 20, 0, tzinfo=IST)
            clocks = {"now": t0}
            sup = CollectorRecoverySupervisor(
                runner=runner,
                monitor=monitor,
                lock=SingleInstanceCollectorLock(Path(tmp) / "lock3"),
                alert_manager=alerts,
                policy=policy,
                now_fn=lambda: clocks["now"],
            )
            sup.start()
            t1 = t0 + timedelta(seconds=2)
            clocks["now"] = t1
            payload = _healthy_summary(t1, tick_age_seconds=1)
            payload.update(
                {
                    "connection_state": CONNECTION_DISCONNECTED,
                    "connected": False,
                    "last_tick_at": None,
                }
            )
            runner.emit(payload)
            snap = sup.step(now=t1)
            self.assertEqual(snap.feed_overall_state, HEALTH_FEED_DISCONNECTED)
            self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)

    def test_restart_path_still_awaits_fresh_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
            runner = LaunchScopedCollectorRunner()
            monitor = OperationalFeedMonitor(calendar=_calendar(), alert_manager=alerts)
            policy = RecoveryPolicy(
                max_restart_attempts=3,
                base_backoff_seconds=5.0,
                status_evidence_grace_seconds=45.0,
                healthy_confirmation_seconds=45.0,
            )
            t0 = datetime(2099, 3, 2, 10, 0, 10, tzinfo=IST)
            clocks = {"now": t0}
            sup = CollectorRecoverySupervisor(
                runner=runner,
                monitor=monitor,
                lock=SingleInstanceCollectorLock(Path(tmp) / "lock4"),
                alert_manager=alerts,
                policy=policy,
                now_fn=lambda: clocks["now"],
            )
            sup.start()
            runner.emit(_healthy_summary(t0, tick_age_seconds=1))
            clocks["now"] = t0
            sup.step(now=t0)

            runner.alive = False
            clocks["now"] = t0 + timedelta(seconds=1)
            sup.step(now=clocks["now"])
            self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)
            retry = sup.status().next_retry_at
            self.assertIsNotNone(retry)
            clocks["now"] = retry
            sup.step(now=retry)
            self.assertEqual(runner.starts, 2)
            self.assertTrue(getattr(sup, "_awaiting_evidence"))
            for offset in (1, 10):
                clocks["now"] = retry + timedelta(seconds=offset)
                sup.step(now=clocks["now"])
                self.assertEqual(sup.status().attempt_count, 1)
            t_fresh = retry + timedelta(seconds=2)
            clocks["now"] = t_fresh
            runner.emit(_healthy_summary(t_fresh, tick_age_seconds=1))
            sup.step(now=t_fresh)
            self.assertEqual(sup.status().state, RECOVERY_MONITORING)

    def test_15s_status_cadence_across_1m_boundary_does_not_false_trigger_recovery_failed(self) -> None:
        """Exact 18 Dec 12:53:06 scenario: 1m bar closed 6.8s ago, next 15s status flush pending."""
        with tempfile.TemporaryDirectory() as tmp:
            alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
            t_start = datetime(2099, 3, 2, 12, 49, 30, tzinfo=IST)
            clocks = {"now": t_start}
            runner = LaunchScopedCollectorRunner()
            monitor = OperationalFeedMonitor(calendar=_calendar(), alert_manager=alerts)
            sup = CollectorRecoverySupervisor(
                runner=runner,
                monitor=monitor,
                lock=SingleInstanceCollectorLock(Path(tmp) / "lock5"),
                alert_manager=alerts,
                policy=RecoveryPolicy(
                    max_restart_attempts=5,
                    healthy_confirmation_seconds=45.0,
                    status_evidence_grace_seconds=45.0,
                ),
                now_fn=lambda: clocks["now"],
            )
            sup.start()

            # 12:52:52.168 status record: connected=True, fresh ticks, latest_1m=12:51:00, latest_5m=12:45:00
            t_rec = datetime(2099, 3, 2, 12, 52, 52, 168000, tzinfo=IST)
            summary = _healthy_summary(t_rec, tick_age_seconds=0)
            summary["last_tick_at"] = t_rec.isoformat()
            summary["latest_1m_timestamp"] = datetime(2099, 3, 2, 12, 51, 0, tzinfo=IST).isoformat()
            summary["latest_5m_timestamp"] = datetime(2099, 3, 2, 12, 45, 0, tzinfo=IST).isoformat()
            runner.emit(summary)

            # Evaluate at 12:53:06.799 (tick_age=14.631s < 15s, 1m bar 12:52:00 closed 6.8s ago)
            t_check = datetime(2099, 3, 2, 12, 53, 6, 799156, tzinfo=IST)
            clocks["now"] = t_check
            snap = sup.step(now=t_check)
            self.assertTrue(snap.is_operational_healthy, f"reasons={snap.reasons}")
            self.assertEqual(sup.status().state, RECOVERY_MONITORING)
            self.assertEqual(sup.status().attempt_count, 0)

            # If 1m bar is still missing AFTER 20s completion grace, it MUST still escalate
            t_late = datetime(2099, 3, 2, 12, 53, 25, tzinfo=IST)
            summary_late = _healthy_summary(t_late, tick_age_seconds=1)
            summary_late["latest_1m_timestamp"] = datetime(2099, 3, 2, 12, 51, 0, tzinfo=IST).isoformat()
            summary_late["latest_5m_timestamp"] = datetime(2099, 3, 2, 12, 45, 0, tzinfo=IST).isoformat()
            runner.emit(summary_late)
            clocks["now"] = t_late
            snap_late = sup.step(now=t_late)
            self.assertFalse(snap_late.is_operational_healthy)
            self.assertIn("1m_candle_stale", snap_late.reasons)
            self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)

    def test_recovery_resets_attempt_count_across_1m_boundary_with_15s_cadence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            alerts = AlertManager(sinks=(NullExternalAlertAdapter(),))
            t0 = datetime(2099, 3, 2, 12, 49, 10, tzinfo=IST)
            clocks = {"now": t0}
            runner = LaunchScopedCollectorRunner()
            monitor = OperationalFeedMonitor(calendar=_calendar(), alert_manager=alerts)
            sup = CollectorRecoverySupervisor(
                runner=runner,
                monitor=monitor,
                lock=SingleInstanceCollectorLock(Path(tmp) / "lock6"),
                alert_manager=alerts,
                policy=RecoveryPolicy(
                    max_restart_attempts=5,
                    base_backoff_seconds=5.0,
                    healthy_confirmation_seconds=45.0,
                    status_evidence_grace_seconds=45.0,
                ),
                now_fn=lambda: clocks["now"],
            )
            sup.start()

            # Genuine disconnect triggers 1 restart
            s_disc = _healthy_summary(t0, tick_age_seconds=0)
            s_disc["connected"] = False
            runner.emit(s_disc)
            sup.step(now=t0)
            self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)

            t_retry = sup.status().next_retry_at
            self.assertIsNotNone(t_retry)
            clocks["now"] = t_retry
            sup.step(now=t_retry)
            self.assertEqual(sup.status().attempt_count, 1)

            # Collector reconnects and emits 15s status snapshots across 12:50:00 1m boundary
            for sec in (15, 30, 45, 65):
                t_ok = t_retry + timedelta(seconds=sec)
                clocks["now"] = t_ok
                s_ok = _healthy_summary(t_ok, tick_age_seconds=1)
                # Before 12:50:20, latest_1m is 12:48:00 / 12:49:00; after 12:50:20, 12:49:00
                s_ok["latest_1m_timestamp"] = datetime(2099, 3, 2, 12, 49, 0, tzinfo=IST).isoformat()
                s_ok["latest_5m_timestamp"] = datetime(2099, 3, 2, 12, 45, 0, tzinfo=IST).isoformat()
                runner.emit(s_ok)
                sup.step(now=t_ok)

            # Continuous 45s+ healthy confirmation resets attempt_count to 0
            self.assertEqual(sup.status().attempt_count, 0)
            self.assertEqual(sup.status().state, RECOVERY_MONITORING)

    def test_17s_startup_evidence_gap_emits_no_false_disconnect_alerts(self) -> None:
        from src.monitoring.recovery import COLLECTOR_STATUS_FLUSH_INTERVAL_SECONDS

        self.assertEqual(COLLECTOR_STATUS_FLUSH_INTERVAL_SECONDS, 5)
        cli_src = (Path(__file__).resolve().parents[1] / "src" / "integrations" / "kite" / "collector_cli.py").read_text(encoding="utf-8")
        self.assertIn("default=5", cli_src)
        with tempfile.TemporaryDirectory() as tmp:
            emitted: list[str] = []

            class _ListSink:
                def send(self, event) -> None:
                    emitted.append(event.event_type)

            alerts = AlertManager(sinks=(_ListSink(),))
            t0 = datetime(2099, 3, 2, 13, 4, 55, tzinfo=IST)
            clocks = {"now": t0}
            runner = LaunchScopedCollectorRunner()
            monitor = OperationalFeedMonitor(calendar=_calendar(), alert_manager=alerts)
            sup = CollectorRecoverySupervisor(
                runner=runner,
                monitor=monitor,
                lock=SingleInstanceCollectorLock(Path(tmp) / "lock7"),
                alert_manager=alerts,
                policy=RecoveryPolicy(status_evidence_grace_seconds=45.0),
                now_fn=lambda: clocks["now"],
            )
            sup.start()

            # 17-second startup gap while collector connects and runs startup reconciliation
            for offset in (0, 6, 12, 17):
                clocks["now"] = t0 + timedelta(seconds=offset)
                sup.step(now=clocks["now"])

            self.assertNotIn("FEED_DISCONNECTED", emitted)
            self.assertEqual(sup.status().attempt_count, 0)

            # First status snapshot arrives at +18s with connected=True
            t_first = t0 + timedelta(seconds=18)
            clocks["now"] = t_first
            runner.emit(_healthy_summary(t_first, tick_age_seconds=1))
            snap = sup.step(now=t_first)
            self.assertTrue(snap.is_operational_healthy)
            self.assertNotIn("FEED_DISCONNECTED", emitted)

    def test_5s_status_cadence_jitter_and_genuine_stale_and_candle_grace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            emitted: list[str] = []

            class _ListSink:
                def send(self, event) -> None:
                    emitted.append(event.event_type)

            alerts = AlertManager(sinks=(_ListSink(),))
            t0 = datetime(2099, 3, 2, 13, 6, 0, tzinfo=IST)
            clocks = {"now": t0}
            runner = LaunchScopedCollectorRunner()
            monitor = OperationalFeedMonitor(calendar=_calendar(), alert_manager=alerts)
            sup = CollectorRecoverySupervisor(
                runner=runner,
                monitor=monitor,
                lock=SingleInstanceCollectorLock(Path(tmp) / "lock8"),
                alert_manager=alerts,
                policy=RecoveryPolicy(status_evidence_grace_seconds=45.0),
                now_fn=lambda: clocks["now"],
            )
            sup.start()

            # Startup with 5m candle not yet closed -> candle grace suppresses FEED_STALE alert & restart
            s_boot = _healthy_summary(t0 + timedelta(seconds=6), tick_age_seconds=1)
            s_boot["latest_5m_timestamp"] = None
            runner.emit(s_boot)
            clocks["now"] = t0 + timedelta(seconds=6)
            sup.step(now=clocks["now"])
            self.assertNotIn("FEED_STALE", emitted)
            self.assertEqual(sup.status().attempt_count, 0)

            # 5s cadence + 1s jitter (tick_age=6s < 15s) remains healthy
            t_jit = t0 + timedelta(seconds=12)
            s_jit = _healthy_summary(t_jit, tick_age_seconds=6)
            s_jit["latest_5m_timestamp"] = datetime(2099, 3, 2, 13, 0, 0, tzinfo=IST).isoformat()
            runner.emit(s_jit)
            clocks["now"] = t_jit
            snap_jit = sup.step(now=t_jit)
            self.assertTrue(snap_jit.is_operational_healthy)
            self.assertNotIn("FEED_STALE", emitted)

            # Genuine stale tick stream (tick_age=16s > 15s) emits FEED_STALE and triggers recovery
            t_stale = t0 + timedelta(seconds=30)
            s_stale = _healthy_summary(t_stale, tick_age_seconds=16)
            s_stale["latest_5m_timestamp"] = datetime(2099, 3, 2, 13, 0, 0, tzinfo=IST).isoformat()
            runner.emit(s_stale)
            clocks["now"] = t_stale
            sup.step(now=t_stale)
            self.assertIn("FEED_STALE", emitted)
            self.assertEqual(sup.status().state, RECOVERY_BACKOFF_WAIT)


class SafetyGatesUnchangedTests(unittest.TestCase):
    def test_execution_gates_remain_disabled(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
