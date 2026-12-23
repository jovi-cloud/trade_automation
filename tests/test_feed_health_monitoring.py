"""Tests for Stage L5.5 Operational Feed Health and Freshness Monitoring."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
import unittest
from zoneinfo import ZoneInfo

from src.integrations.kite.candle_builder import LiveCandle, LiveCandleBuilder
from src.integrations.kite.feed_health import (
    CONNECTION_CONNECTED,
    CONNECTION_CONNECTING,
    CONNECTION_DISCONNECTED,
    CONNECTION_RECONNECTING,
    FeedHealthConfig,
    HEALTH_DATA_QUALITY_DEGRADED,
    HEALTH_FEED_CONNECTING,
    HEALTH_FEED_DISCONNECTED,
    HEALTH_FEED_STALE,
    HEALTH_HEALTHY,
    HEALTH_MARKET_CLOSED,
    HEALTH_MARKET_HOLIDAY,
    HEALTH_PERSISTENCE_DEGRADED,
    HEALTH_RECONCILIATION_DEGRADED,
    HEALTH_SPECIAL_SESSION,
    HEALTH_UNKNOWN,
    OperationalFeedHealthMonitor,
)
from src.integrations.kite.live_quality import LiveFeedHealthMonitor
from src.integrations.kite.persistence import PersistenceStatus
from src.integrations.kite.reconciler import ReconciliationStatus
from src.market_data import (
    DEFAULT_CALENDAR_PATH,
    CalendarEntry,
    NseMarketCalendar,
    SESSION_TYPE_HOLIDAY,
    SESSION_TYPE_REGULAR,
    SESSION_TYPE_SPECIAL,
    VERIFICATION_VERIFIED,
)


IST = ZoneInfo("Asia/Kolkata")
UTC = ZoneInfo("UTC")


def _build_test_calendar() -> NseMarketCalendar:
    return NseMarketCalendar(
        entries=(
            CalendarEntry(
                trading_date=date(2030, 1, 4),
                session_type=SESSION_TYPE_REGULAR,
                open_time=time(9, 15),
                close_time=time(15, 30),
                source="test_calendar",
                verification_status=VERIFICATION_VERIFIED,
            ),
            CalendarEntry(
                trading_date=date(2030, 1, 7),
                session_type=SESSION_TYPE_HOLIDAY,
                source="test_calendar",
                verification_status=VERIFICATION_VERIFIED,
            ),
            CalendarEntry(
                trading_date=date(2030, 1, 8),
                session_type=SESSION_TYPE_SPECIAL,
                open_time=time(9, 15),
                close_time=time(10, 0),
                source="test_calendar",
                verification_status=VERIFICATION_VERIFIED,
            ),
        ),
        verified_date_ranges=((date(2030, 1, 4), date(2030, 1, 8)),),
        default_source="test_calendar",
    )


def _feed_live_ticks(
    monitor: LiveFeedHealthMonitor,
    builder: LiveCandleBuilder,
    timestamps: list[datetime],
    *,
    last_price: float = 24000.0,
) -> None:
    for ts in timestamps:
        raw = {
            "instrument_token": 256265,
            "last_price": last_price,
            "exchange_timestamp": ts,
            "mode": "full",
            "tradable": False,
        }
        tick = monitor.process_raw_tick(raw, "NIFTY", received_at=ts)
        if tick is not None:
            builder.process_tick(tick)


@dataclass
class _StubPersistenceWorker:
    _status: PersistenceStatus

    def status(self) -> PersistenceStatus:
        return self._status


@dataclass
class _StubReconciler:
    _status: ReconciliationStatus

    def status(self) -> ReconciliationStatus:
        return self._status


def _healthy_persistence_status(**overrides) -> PersistenceStatus:
    defaults = dict(
        persistence_healthy=True,
        persisted_candles=10,
        unpersisted_candles=0,
        queued_candles=0,
        retry_pending_candles=0,
        in_flight_candles=0,
        max_pending_candles=2000,
        capacity_exhausted=False,
        overflow_events=0,
        persistence_errors=0,
        last_persistence_error=None,
        pending_timestamps=(),
        persistence_shutdown_clean=True,
    )
    defaults.update(overrides)
    return PersistenceStatus(**defaults)


def _healthy_reconcile_status(**overrides) -> ReconciliationStatus:
    defaults = dict(
        reconcile_healthy=True,
        session_expired=False,
        capacity_exhausted=False,
        pending_windows=0,
        retry_pending_windows=0,
        in_flight_windows=0,
        failed_windows=0,
        overflow_events=0,
        reconcile_runs=1,
        gaps_detected_1m=0,
        gaps_detected_5m=0,
        bars_reconciled_1m=0,
        bars_reconciled_5m=0,
        reconcile_errors=0,
        last_reconcile_at="2030-01-04T09:20:00+05:30",
        last_reconcile_error=None,
        reconcile_shutdown_clean=True,
        caught_up=True,
    )
    defaults.update(overrides)
    return ReconciliationStatus(**defaults)


# Explicit evidence for tests that are not about persistence or reconciliation. Missing evidence
# is UNKNOWN (never healthy), so these tests declare the subsystems DISABLED instead.
_DISABLED = {"persistence_enabled": False, "reconciliation_enabled": False}
_PERSIST_OFF = {"persistence_enabled": False}


class TestOperationalFeedHealthMonitoring(unittest.TestCase):
    """Covers all 20 required scenarios for Stage L5.5."""

    def setUp(self) -> None:
        self.calendar = _build_test_calendar()
        self.assessor = OperationalFeedHealthMonitor(
            self.calendar,
            config=FeedHealthConfig(
                stale_after=timedelta(seconds=15),
                candle_completion_grace=timedelta(seconds=5),
            ),
        )

    def _active_monitor_and_builder(self, now_ist: datetime):
        monitor = LiveFeedHealthMonitor()
        monitor.record_connect(at=datetime(2030, 1, 4, 9, 14, tzinfo=IST))
        builder = LiveCandleBuilder(allowed_symbols=("NIFTY",))
        # Seed ticks at 09:15, 09:16, ..., 09:20, and 09:21:03 so 09:15-09:20 5m and 09:19 1m complete
        _feed_live_ticks(
            monitor,
            builder,
            [
                datetime(2030, 1, 4, 9, 15, 10, tzinfo=IST),
                datetime(2030, 1, 4, 9, 16, 10, tzinfo=IST),
                datetime(2030, 1, 4, 9, 17, 10, tzinfo=IST),
                datetime(2030, 1, 4, 9, 18, 10, tzinfo=IST),
                datetime(2030, 1, 4, 9, 19, 10, tzinfo=IST),
                datetime(2030, 1, 4, 9, 20, 10, tzinfo=IST),
                now_ist - timedelta(seconds=2),
            ],
        )
        return monitor, builder

    def test_01_healthy_live_feed_during_verified_market_hours(self) -> None:
        now_ist = datetime(2030, 1, 4, 9, 20, 15, tzinfo=IST)
        monitor, builder = self._active_monitor_and_builder(now_ist)
        report = self.assessor.assess(
            as_of=now_ist,
            monitor=monitor,
            candle_builder=builder,
            persistence_worker=_StubPersistenceWorker(_healthy_persistence_status()),
            reconciler=_StubReconciler(_healthy_reconcile_status()),
        )

        self.assertEqual(report.overall_state, HEALTH_HEALTHY)
        self.assertTrue(report.is_market_open)
        self.assertEqual(report.degraded_subsystems, ())
        self.assertEqual(report.tick_health.connection_state, CONNECTION_CONNECTED)
        self.assertFalse(report.tick_health.is_stale)
        self.assertFalse(report.candle_health.is_1m_stale)
        self.assertFalse(report.candle_health.is_5m_stale)
        self.assertIn("[HEALTHY]", report.summary_text())

    def test_02_feed_disconnected_during_market_hours(self) -> None:
        now_ist = datetime(2030, 1, 4, 9, 20, 15, tzinfo=IST)
        monitor = LiveFeedHealthMonitor()
        monitor.record_disconnect("socket closed", at=now_ist)
        report = self.assessor.assess(as_of=now_ist, monitor=monitor, collector_summary=_DISABLED)

        self.assertEqual(report.overall_state, HEALTH_FEED_DISCONNECTED)
        self.assertEqual(report.tick_health.connection_state, CONNECTION_DISCONNECTED)
        self.assertIn("websocket", report.degraded_subsystems)

    def test_03_stale_feed_during_market_hours(self) -> None:
        now_ist = datetime(2030, 1, 4, 9, 20, 30, tzinfo=IST)
        monitor, builder = self._active_monitor_and_builder(
            datetime(2030, 1, 4, 9, 20, 5, tzinfo=IST)
        )
        # Last tick was at 09:20:03 -> 27s old > 15s stale_after
        report = self.assessor.assess(as_of=now_ist, monitor=monitor, candle_builder=builder)

        self.assertEqual(report.overall_state, HEALTH_FEED_STALE)
        self.assertTrue(report.tick_health.is_stale)
        self.assertGreater(report.tick_health.tick_age_seconds, 15.0)
        self.assertIn("tick_freshness", report.degraded_subsystems)

    def test_04_no_ticks_during_verified_market_closure(self) -> None:
        # 16:00 IST on verified regular day -> market closed; no ticks must NOT be stale!
        now_ist = datetime(2030, 1, 4, 16, 0, tzinfo=IST)
        monitor = LiveFeedHealthMonitor()
        report = self.assessor.assess(as_of=now_ist, monitor=monitor, collector_summary=_DISABLED)

        self.assertEqual(report.overall_state, HEALTH_MARKET_CLOSED)
        self.assertFalse(report.is_market_open)
        self.assertFalse(report.tick_health.is_stale)
        self.assertEqual(report.degraded_subsystems, ())

    def test_05_verified_holiday(self) -> None:
        now_ist = datetime(2030, 1, 7, 10, 0, tzinfo=IST)
        monitor = LiveFeedHealthMonitor()
        report = self.assessor.assess(as_of=now_ist, monitor=monitor, collector_summary=_DISABLED)

        self.assertEqual(report.overall_state, HEALTH_MARKET_HOLIDAY)
        self.assertEqual(report.session_type, SESSION_TYPE_HOLIDAY)
        self.assertFalse(report.is_market_open)
        self.assertFalse(report.tick_health.is_stale)

    def test_06_special_trading_session(self) -> None:
        # 2030-01-08 is verified SPECIAL 09:15-10:00
        now_ist = datetime(2030, 1, 8, 9, 20, 10, tzinfo=IST)
        monitor = LiveFeedHealthMonitor()
        monitor.record_connect(at=datetime(2030, 1, 8, 9, 14, tzinfo=IST))
        builder = LiveCandleBuilder(allowed_symbols=("NIFTY",))
        _feed_live_ticks(
            monitor,
            builder,
            [
                datetime(2030, 1, 8, 9, 15, 10, tzinfo=IST),
                datetime(2030, 1, 8, 9, 19, 10, tzinfo=IST),
                datetime(2030, 1, 8, 9, 20, 8, tzinfo=IST),
            ],
        )
        report = self.assessor.assess(
            as_of=now_ist, monitor=monitor, candle_builder=builder, collector_summary=_DISABLED
        )

        self.assertEqual(report.overall_state, HEALTH_SPECIAL_SESSION)
        self.assertTrue(report.is_market_open)
        self.assertEqual(report.session_type, SESSION_TYPE_SPECIAL)

    def test_07_unknown_calendar_date(self) -> None:
        default_cal = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
        assessor = OperationalFeedHealthMonitor(default_cal)
        report = assessor.assess(
            as_of=datetime(2030, 1, 10, 10, 0, tzinfo=IST),
            monitor=LiveFeedHealthMonitor(),
            collector_summary=_DISABLED,
        )

        self.assertEqual(report.overall_state, HEALTH_UNKNOWN)
        self.assertIn("unverified_calendar_date", report.reasons)

    def test_08_connecting_state(self) -> None:
        now_ist = datetime(2030, 1, 4, 9, 15, 2, tzinfo=IST)
        monitor = LiveFeedHealthMonitor()
        report = self.assessor.assess(
            as_of=now_ist,
            monitor=monitor,
            connecting=True,
        )

        self.assertEqual(report.overall_state, HEALTH_FEED_CONNECTING)
        self.assertEqual(report.tick_health.connection_state, CONNECTION_CONNECTING)

    def test_09_reconnecting_state(self) -> None:
        now_ist = datetime(2030, 1, 4, 9, 20, 2, tzinfo=IST)
        monitor = LiveFeedHealthMonitor()
        report = self.assessor.assess(
            as_of=now_ist,
            monitor=monitor,
            connecting=True,
            reconnecting=True,
            reconnect_attempts=2,
        )

        self.assertEqual(report.overall_state, HEALTH_FEED_CONNECTING)
        self.assertEqual(report.tick_health.connection_state, CONNECTION_RECONNECTING)
        self.assertEqual(report.tick_health.reconnect_attempts, 2)

    def test_10_stale_1m_candle(self) -> None:
        # At 09:17:10 IST, 09:16 1m candle should have completed at 09:17:00 (+5s grace = 09:17:05)
        now_ist = datetime(2030, 1, 4, 9, 17, 10, tzinfo=IST)
        monitor = LiveFeedHealthMonitor()
        monitor.record_connect(at=datetime(2030, 1, 4, 9, 14, tzinfo=IST))
        builder = LiveCandleBuilder(allowed_symbols=("NIFTY",))
        # Only a recent tick at 09:17:08 (so tick stream is fresh, but no 09:16 completed 1m candle!)
        _feed_live_ticks(
            monitor,
            builder,
            [datetime(2030, 1, 4, 9, 17, 8, tzinfo=IST)],
        )
        report = self.assessor.assess(as_of=now_ist, monitor=monitor, candle_builder=builder)

        self.assertEqual(report.overall_state, HEALTH_FEED_STALE)
        self.assertFalse(report.tick_health.is_stale)
        self.assertTrue(report.candle_health.is_1m_stale)
        self.assertIn("1m_candle_stale", report.reasons)

    def test_11_stale_5m_candle(self) -> None:
        # At 09:20:10 IST, 09:15 5m candle should have completed at 09:20:00 (+5s grace = 09:20:05)
        now_ist = datetime(2030, 1, 4, 9, 20, 10, tzinfo=IST)
        monitor = LiveFeedHealthMonitor()
        monitor.record_connect(at=datetime(2030, 1, 4, 9, 14, tzinfo=IST))
        builder = LiveCandleBuilder(allowed_symbols=("NIFTY",))
        # Completed 09:19 1m candle exists (via 09:19:10 + 09:20:08), but no 09:15 5m candle completed!
        # Actually feeding 09:19:10 creates 09:15 5m forming, and 09:20:08 finalizes 09:15 5m.
        # So test via summary where latest_1m is 09:19 but latest_5m is None:
        _feed_live_ticks(monitor, builder, [datetime(2030, 1, 4, 9, 20, 8, tzinfo=IST)])
        report = self.assessor.assess(
            as_of=now_ist,
            monitor=monitor,
            collector_summary={
                "persistence_enabled": False,
                "reconciliation_enabled": False,
                "latest_1m_timestamp": datetime(2030, 1, 4, 9, 19, tzinfo=IST).isoformat(),
                "latest_5m_timestamp": None,
                "forming_1m": 1,
                "forming_5m": 1,
                "completed_1m": 5,
                "completed_5m": 0,
            },
        )

        self.assertEqual(report.overall_state, HEALTH_FEED_STALE)
        self.assertFalse(report.candle_health.is_1m_stale)
        self.assertTrue(report.candle_health.is_5m_stale)
        self.assertIn("5m_candle_stale", report.reasons)

    def test_12_forming_candle_is_not_stale(self) -> None:
        # At 09:15:30 IST, 09:15 1m and 5m candles are forming (due at 09:16:00 and 09:20:00)
        now_ist = datetime(2030, 1, 4, 9, 15, 30, tzinfo=IST)
        monitor = LiveFeedHealthMonitor()
        monitor.record_connect(at=datetime(2030, 1, 4, 9, 14, tzinfo=IST))
        builder = LiveCandleBuilder(allowed_symbols=("NIFTY",))
        _feed_live_ticks(monitor, builder, [datetime(2030, 1, 4, 9, 15, 25, tzinfo=IST)])

        report = self.assessor.assess(
            as_of=now_ist, monitor=monitor, candle_builder=builder, collector_summary=_DISABLED
        )

        self.assertEqual(report.overall_state, HEALTH_HEALTHY)
        self.assertFalse(report.candle_health.is_1m_stale)
        self.assertFalse(report.candle_health.is_5m_stale)
        self.assertEqual(report.candle_health.forming_1m_count, 1)
        self.assertEqual(report.candle_health.forming_5m_count, 1)

    def test_13_persistence_backlog(self) -> None:
        now_ist = datetime(2030, 1, 4, 9, 20, 15, tzinfo=IST)
        monitor, builder = self._active_monitor_and_builder(now_ist)
        worker = _StubPersistenceWorker(
            _healthy_persistence_status(
                persistence_healthy=False,
                queued_candles=15,
                retry_pending_candles=5,
                unpersisted_candles=20,
                persistence_errors=2,
                last_persistence_error="db connection lost",
            )
        )
        report = self.assessor.assess(
            as_of=now_ist,
            monitor=monitor,
            candle_builder=builder,
            persistence_worker=worker,
        )

        self.assertEqual(report.overall_state, HEALTH_PERSISTENCE_DEGRADED)
        self.assertEqual(report.persistence_health.queue_depth, 20)
        self.assertTrue(report.persistence_health.degraded)
        self.assertIn("persistence", report.degraded_subsystems)

    def test_14_persistence_overflow(self) -> None:
        now_ist = datetime(2030, 1, 4, 9, 20, 15, tzinfo=IST)
        monitor, builder = self._active_monitor_and_builder(now_ist)
        worker = _StubPersistenceWorker(
            _healthy_persistence_status(
                persistence_healthy=False,
                capacity_exhausted=True,
                overflow_events=1,
            )
        )
        report = self.assessor.assess(
            as_of=now_ist,
            monitor=monitor,
            candle_builder=builder,
            persistence_worker=worker,
        )

        self.assertEqual(report.overall_state, HEALTH_PERSISTENCE_DEGRADED)
        self.assertTrue(report.persistence_health.capacity_exhausted)
        self.assertEqual(report.persistence_health.overflow_events, 1)

    def test_15_reconciliation_failure(self) -> None:
        now_ist = datetime(2030, 1, 4, 9, 20, 15, tzinfo=IST)
        monitor, builder = self._active_monitor_and_builder(now_ist)
        rec = _StubReconciler(
            _healthy_reconcile_status(
                reconcile_healthy=False,
                failed_windows=2,
                reconcile_errors=3,
                historical_api_calls_failed=2,
            )
        )
        report = self.assessor.assess(
            as_of=now_ist,
            monitor=monitor,
            candle_builder=builder,
            reconciler=rec,
            collector_summary=_PERSIST_OFF,
        )

        self.assertEqual(report.overall_state, HEALTH_RECONCILIATION_DEGRADED)
        self.assertEqual(report.reconciliation_health.failed_windows, 2)
        self.assertIn("reconciliation", report.degraded_subsystems)

    def test_16_expired_kite_session(self) -> None:
        now_ist = datetime(2030, 1, 4, 9, 20, 15, tzinfo=IST)
        monitor, builder = self._active_monitor_and_builder(now_ist)
        rec = _StubReconciler(
            _healthy_reconcile_status(
                reconcile_healthy=False,
                session_expired=True,
            )
        )
        report = self.assessor.assess(
            as_of=now_ist,
            monitor=monitor,
            candle_builder=builder,
            reconciler=rec,
            collector_summary=_PERSIST_OFF,
        )

        self.assertEqual(report.overall_state, HEALTH_RECONCILIATION_DEGRADED)
        self.assertTrue(report.reconciliation_health.session_expired)
        self.assertIn("kite_session_expired", report.reasons)

    def test_17_data_quality_degradation(self) -> None:
        now_ist = datetime(2030, 1, 4, 9, 20, 15, tzinfo=IST)
        monitor, builder = self._active_monitor_and_builder(now_ist)
        report = self.assessor.assess(
            as_of=now_ist,
            monitor=monitor,
            candle_builder=builder,
            dropped_ticks=3,
            quality_error_count=1,
            collector_summary=_DISABLED,
        )

        self.assertEqual(report.overall_state, HEALTH_DATA_QUALITY_DEGRADED)
        self.assertTrue(report.data_quality_health.degraded)
        self.assertIn("data_quality", report.degraded_subsystems)

    def test_18_multiple_simultaneous_degraded_subsystems_remain_visible(self) -> None:
        now_ist = datetime(2030, 1, 4, 9, 20, 15, tzinfo=IST)
        monitor, builder = self._active_monitor_and_builder(now_ist)
        worker = _StubPersistenceWorker(
            _healthy_persistence_status(persistence_healthy=False, persistence_errors=1)
        )
        rec = _StubReconciler(
            _healthy_reconcile_status(reconcile_healthy=False, session_expired=True)
        )
        report = self.assessor.assess(
            as_of=now_ist,
            monitor=monitor,
            candle_builder=builder,
            persistence_worker=worker,
            reconciler=rec,
            dropped_ticks=2,
        )

        # Persistence takes precedence over reconciliation/data_quality,
        # but ALL three degraded subsystems remain visible!
        self.assertEqual(report.overall_state, HEALTH_PERSISTENCE_DEGRADED)
        self.assertIn("persistence", report.degraded_subsystems)
        self.assertIn("reconciliation", report.degraded_subsystems)
        self.assertIn("data_quality", report.degraded_subsystems)
        self.assertTrue(report.persistence_health.degraded)
        self.assertTrue(report.reconciliation_health.degraded)
        self.assertTrue(report.data_quality_health.degraded)

    def test_19_ist_timezone_handling_from_utc_inputs(self) -> None:
        # 2030-01-04 03:50:15 UTC == 2030-01-04 09:20:15 IST
        now_utc = datetime(2030, 1, 4, 3, 50, 15, tzinfo=UTC)
        now_ist = now_utc.astimezone(IST)
        monitor, builder = self._active_monitor_and_builder(now_ist)

        report = self.assessor.assess(
            as_of=now_utc,
            monitor=monitor,
            candle_builder=builder,
            collector_summary=_DISABLED,
        )

        self.assertEqual(report.assessed_at.tzinfo, IST)
        self.assertEqual(report.assessed_at, now_ist)
        self.assertEqual(report.overall_state, HEALTH_HEALTHY)

    def test_20_no_api_or_database_io_from_monitoring(self) -> None:
        # OperationalFeedHealthMonitor takes no DB connection and no Kite provider;
        # verify assess() completes purely from in-memory objects.
        now_ist = datetime(2030, 1, 4, 9, 20, 15, tzinfo=IST)
        monitor, builder = self._active_monitor_and_builder(now_ist)
        report = self.assessor.assess(
            as_of=now_ist,
            monitor=monitor,
            candle_builder=builder,
            collector_summary=_DISABLED,
        )
        self.assertEqual(report.overall_state, HEALTH_HEALTHY)


if __name__ == "__main__":
    unittest.main()
