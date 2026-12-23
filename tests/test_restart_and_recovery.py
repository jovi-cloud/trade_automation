"""Tests for Stage L5.6 Restart and Recovery Reliability Hardening."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
import threading
import time as time_mod
import unittest
from zoneinfo import ZoneInfo

from src.database.bars import PostgresMarketDataRepository
from src.database.connection import get_connection
from src.integrations.kite.candle_builder import LiveCandle
from src.integrations.kite.errors import KiteSessionExpiredError
from src.integrations.kite.feed_health import (
    HEALTH_RECONCILIATION_DEGRADED,
    OperationalFeedHealthMonitor,
)
from src.integrations.kite.persistence import LiveCandlePersistenceWorker
from src.integrations.kite.reconciler import NiftyHistoricalReconciler
from src.market_data import (
    DEFAULT_CALENDAR_PATH,
    CalendarEntry,
    MarketBar,
    NseMarketCalendar,
    SESSION_TYPE_HOLIDAY,
    SESSION_TYPE_REGULAR,
    VERIFICATION_VERIFIED,
    VOLUME_UNAVAILABLE,
)


IST = ZoneInfo("Asia/Kolkata")


def _make_bar(
    ts: datetime,
    *,
    symbol: str = "TEST_L56",
    timeframe: str = "5m",
    source: str = "kite_historical",
    close_price: Decimal = Decimal("24010.00"),
    is_complete: bool = True,
) -> MarketBar:
    return MarketBar(
        symbol=symbol,
        exchange="NSE",
        timeframe=timeframe,
        timestamp=ts,
        open=Decimal("24000.00"),
        high=Decimal("24020.00"),
        low=Decimal("23990.00"),
        close=close_price,
        volume=0,
        source=source,
        is_complete=is_complete,
        volume_status=VOLUME_UNAVAILABLE,
    )


def _make_live_candle(
    ts: datetime,
    *,
    symbol: str = "TEST_L56",
    timeframe: str = "5m",
) -> LiveCandle:
    return LiveCandle(
        symbol=symbol,
        exchange="NSE",
        timeframe=timeframe,
        timestamp=ts,
        open=Decimal("24000.00"),
        high=Decimal("24020.00"),
        low=Decimal("23990.00"),
        close=Decimal("24005.00"),
        volume=None,
        volume_status=VOLUME_UNAVAILABLE,
        source="kite_websocket",
        is_complete=True,
    )


def _generate_session_bars(
    trading_date: date,
    open_time: time,
    close_time: time,
    *,
    symbol: str = "TEST_L56",
    timeframe: str = "5m",
    source: str = "kite_historical",
    skip_timestamps: set[datetime] | None = None,
) -> tuple[MarketBar, ...]:
    step = timedelta(minutes=1 if timeframe == "1m" else 5)
    cur = datetime.combine(trading_date, open_time, tzinfo=IST)
    end = datetime.combine(trading_date, close_time, tzinfo=IST)
    skipped = skip_timestamps or set()
    bars = []
    while cur < end:
        if cur not in skipped:
            bars.append(_make_bar(cur, symbol=symbol, timeframe=timeframe, source=source))
        cur += step
    return tuple(bars)


def _build_test_calendar() -> NseMarketCalendar:
    return NseMarketCalendar(
        entries=(
            # Lookback day for startup scans (lookback_days=1). Verified non-trading: zero expected bars.
            CalendarEntry(
                trading_date=date(2030, 1, 3),
                session_type=SESSION_TYPE_HOLIDAY,
                source="test_calendar: lookback day verified as non-trading",
                verification_status=VERIFICATION_VERIFIED,
            ),
            CalendarEntry(
                trading_date=date(2030, 1, 4),
                session_type=SESSION_TYPE_REGULAR,
                open_time=time(9, 15),
                close_time=time(9, 30),  # Short verified 15m window for fast tests (15x1m, 3x5m)
                source="test_calendar",
                verification_status=VERIFICATION_VERIFIED,
            ),
            CalendarEntry(
                trading_date=date(2030, 1, 7),
                session_type=SESSION_TYPE_HOLIDAY,
                source="test_calendar",
                verification_status=VERIFICATION_VERIFIED,
            ),
        ),
        verified_date_ranges=((date(2030, 1, 4), date(2030, 1, 7)),),
        default_source="test_calendar",
    )


class _FakeHistoricalProvider:
    def __init__(self, bars: tuple[MarketBar, ...] = (), *, fail_with: Exception | None = None) -> None:
        self._bars = bars
        self.fail_with = fail_with
        self.calls: list[tuple[str, str, datetime, datetime]] = []
        self.total_historical_calls = 0
        self.succeeded_historical_calls = 0
        self.failed_historical_calls = 0

    def get_historical_bars(self, symbol, timeframe, start, end, *, reference_time=None):
        self.calls.append((symbol, timeframe, start, end))
        self.total_historical_calls += 1
        if self.fail_with is not None:
            self.failed_historical_calls += 1
            raise self.fail_with
        self.succeeded_historical_calls += 1
        return tuple(
            b
            for b in self._bars
            if b.symbol == symbol
            and b.timeframe == timeframe
            and start <= b.timestamp < end
        )


def _cleanup_symbol(symbol: str) -> None:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM market_bars WHERE symbol = %s", (symbol,))
            cur.execute("DELETE FROM instruments WHERE symbol = %s", (symbol,))
        conn.commit()
    finally:
        conn.close()


class TestRestartAndRecoveryHardening(unittest.TestCase):
    """Covers all 20 required scenarios for Stage L5.6."""

    SYM = "TEST_L56"

    def setUp(self) -> None:
        self.calendar = _build_test_calendar()
        self.trading_day = date(2030, 1, 4)
        self.holiday_day = date(2030, 1, 7)
        self.now_ist = datetime(2030, 1, 4, 10, 0, tzinfo=IST)
        self.all_1m = _generate_session_bars(
            self.trading_day, time(9, 15), time(9, 30), symbol=self.SYM, timeframe="1m"
        )
        self.all_5m = _generate_session_bars(
            self.trading_day, time(9, 15), time(9, 30), symbol=self.SYM, timeframe="5m"
        )
        _cleanup_symbol(self.SYM)

    def tearDown(self) -> None:
        _cleanup_symbol(self.SYM)

    def _seed_bars(self, bars: tuple[MarketBar, ...]) -> None:
        conn = get_connection()
        try:
            repo = PostgresMarketDataRepository(conn)
            repo.register_instrument(self.SYM, exchange="NSE", instrument_type="INDEX")
            if bars:
                repo.save_bars(bars)
            conn.commit()
        finally:
            conn.close()

    def _new_reconciler(
        self,
        provider: _FakeHistoricalProvider,
        *,
        calendar: NseMarketCalendar | None = None,
        timeframes: tuple[str, ...] = ("1m", "5m"),
        now_ist: datetime | None = None,
        max_pending_windows: int = 100,
    ) -> NiftyHistoricalReconciler:
        rec = NiftyHistoricalReconciler(
            provider,
            connect=get_connection,
            timeframes=timeframes,
            lookback_days=1,
            calendar=calendar if calendar is not None else self.calendar,
            clock=lambda: now_ist or self.now_ist,
            sweep_interval_seconds=0,
            max_pending_windows=max_pending_windows,
            backoff_base_seconds=0.01,
            backoff_max_seconds=0.05,
        )
        rec.SYMBOL = self.SYM
        return rec

    def test_01_restart_with_missing_1m_candles(self) -> None:
        missing_ts = datetime(2030, 1, 4, 9, 20, tzinfo=IST)
        seeded_1m = tuple(b for b in self.all_1m if b.timestamp != missing_ts)
        self._seed_bars(seeded_1m + self.all_5m)

        provider = _FakeHistoricalProvider(self.all_1m + self.all_5m)
        rec = self._new_reconciler(provider)
        queued = rec.scan_gaps(reason="startup")
        self.assertGreater(len(queued), 0)
        while rec.process_next_window()[0] or rec.status().pending_windows > 0:
            pass
        rec.stop(timeout_seconds=1.0)

        conn = get_connection()
        try:
            repo = PostgresMarketDataRepository(conn)
            stored_1m = repo.get_historical_bars(
                self.SYM, "1m", datetime(2030, 1, 4, 9, 15, tzinfo=IST), datetime(2030, 1, 4, 9, 30, tzinfo=IST)
            )
            self.assertEqual(len(stored_1m), 15)
        finally:
            conn.close()

    def test_02_restart_with_missing_5m_candles(self) -> None:
        missing_ts = datetime(2030, 1, 4, 9, 20, tzinfo=IST)
        seeded_5m = tuple(b for b in self.all_5m if b.timestamp != missing_ts)
        self._seed_bars(self.all_1m + seeded_5m)

        provider = _FakeHistoricalProvider(self.all_1m + self.all_5m)
        rec = self._new_reconciler(provider)
        rec.scan_gaps(reason="startup")
        while rec.status().pending_windows > 0:
            rec.process_next_window()
        rec.stop(timeout_seconds=1.0)

        conn = get_connection()
        try:
            repo = PostgresMarketDataRepository(conn)
            stored_5m = repo.get_historical_bars(
                self.SYM, "5m", datetime(2030, 1, 4, 9, 15, tzinfo=IST), datetime(2030, 1, 4, 9, 30, tzinfo=IST)
            )
            self.assertEqual(len(stored_5m), 3)
        finally:
            conn.close()

    def test_03_restart_with_both_timeframes_missing_data(self) -> None:
        self._seed_bars(())
        provider = _FakeHistoricalProvider(self.all_1m + self.all_5m)
        rec = self._new_reconciler(provider)
        rec.scan_gaps(reason="startup")
        while rec.status().pending_windows > 0:
            rec.process_next_window()
        rec.stop(timeout_seconds=1.0)

        status = rec.status()
        rec.stop(timeout_seconds=1.0)
        self.assertEqual(status.bars_reconciled_1m, 15)
        self.assertEqual(status.bars_reconciled_5m, 3)

    def test_04_restart_with_already_complete_database_coverage(self) -> None:
        self._seed_bars(self.all_1m + self.all_5m)
        provider = _FakeHistoricalProvider(self.all_1m + self.all_5m)
        rec = self._new_reconciler(provider)

        queued = rec.scan_gaps(reason="startup")
        self.assertEqual(len(queued), 0)
        self.assertEqual(provider.total_historical_calls, 0)
        self.assertTrue(rec.status().caught_up)
        rec.stop(timeout_seconds=1.0)

    def test_05_websocket_disconnect_followed_by_reconnect_recovery(self) -> None:
        # Simulate WS candles persisted up to 09:20, gap at 09:25 recovered on reconnect
        ws_5m = (self.all_5m[0],)
        self._seed_bars(self.all_1m + ws_5m)

        provider = _FakeHistoricalProvider(self.all_1m + self.all_5m)
        rec = self._new_reconciler(provider, timeframes=("5m",))
        rec.scan_gaps(reason="reconnect")
        while rec.status().pending_windows > 0:
            rec.process_next_window()

        conn = get_connection()
        try:
            repo = PostgresMarketDataRepository(conn)
            stored = repo.get_historical_bars(
                self.SYM, "5m", datetime(2030, 1, 4, 9, 15, tzinfo=IST), datetime(2030, 1, 4, 9, 30, tzinfo=IST)
            )
            self.assertEqual(len(stored), 3)
        finally:
            conn.close()

    def test_06_and_07_postgres_unavailable_and_tx_failure_followed_by_retry(self) -> None:
        self._seed_bars(())
        fail_state = {"remaining_failures": 2}

        def flaky_connect():
            if fail_state["remaining_failures"] > 0:
                fail_state["remaining_failures"] -= 1
                raise ConnectionError("PostgreSQL temporarily unavailable")
            return get_connection()

        worker = LiveCandlePersistenceWorker(
            connect=flaky_connect,
            backoff_base_seconds=0.01,
            backoff_max_seconds=0.02,
        )
        c1 = _make_live_candle(datetime(2030, 1, 4, 9, 15, tzinfo=IST), symbol=self.SYM)
        self.assertTrue(worker.enqueue(c1))

        # First flush fails on DB connection error; candle remains in retry buffer (not lost!)
        self.assertFalse(worker.flush_pending_once())
        self.assertGreater(worker.status().persistence_errors, 0)
        self.assertEqual(worker.status().unpersisted_candles, 1)

        # Second flush also fails
        self.assertFalse(worker.flush_pending_once())
        self.assertEqual(worker.status().unpersisted_candles, 1)

        # Third flush succeeds after DB recovers
        self.assertTrue(worker.flush_pending_once())
        status = worker.status()
        self.assertTrue(status.persistence_healthy)
        self.assertEqual(status.persisted_candles, 1)
        self.assertEqual(status.unpersisted_candles, 0)

    def test_08_duplicate_recovery_request_deduplicated(self) -> None:
        self._seed_bars(())
        provider = _FakeHistoricalProvider(self.all_1m + self.all_5m)
        rec = self._new_reconciler(provider, timeframes=("5m",))
        w1 = rec.submit_window("5m", datetime(2030, 1, 4, 9, 15, tzinfo=IST), datetime(2030, 1, 4, 9, 30, tzinfo=IST), reason="reconnect")
        w2 = rec.submit_window("5m", datetime(2030, 1, 4, 9, 15, tzinfo=IST), datetime(2030, 1, 4, 9, 30, tzinfo=IST), reason="reconnect")
        self.assertTrue(w1)
        self.assertTrue(w2)
        self.assertEqual(rec.status().pending_windows, 1)

    def test_09_and_10_kite_session_expiry_parks_worker_and_renewal_resumes(self) -> None:
        self._seed_bars(())
        provider = _FakeHistoricalProvider(
            self.all_1m + self.all_5m,
            fail_with=KiteSessionExpiredError("Token expired"),
        )
        rec = self._new_reconciler(provider, timeframes=("5m",))
        rec.start()
        try:
            rec.request_startup_scan()
            deadline = time_mod.monotonic() + 5.0
            while not rec.status().session_expired and time_mod.monotonic() < deadline:
                time_mod.sleep(0.02)

            expired_status = rec.status()
            self.assertTrue(expired_status.session_expired)
            self.assertFalse(expired_status.reconcile_healthy)
            calls_when_parked = provider.total_historical_calls

            # Worker must stay parked (no busy spin)
            time_mod.sleep(0.1)
            self.assertEqual(provider.total_historical_calls, calls_when_parked)

            # L5.5 health monitor surfaces session expiry cleanly
            assessor = OperationalFeedHealthMonitor(self.calendar)
            health = assessor.assess(
                symbol=self.SYM, as_of=self.now_ist, reconciler=rec,
                collector_summary={"persistence_enabled": False},  # persistence not modelled here
            )
            self.assertEqual(health.overall_state, HEALTH_RECONCILIATION_DEGRADED)
            self.assertTrue(health.reconciliation_health.session_expired)

            # Renew session and resume reconciliation
            provider.fail_with = None
            rec.notify_session_renewed(trigger_scan=True)
            deadline = time_mod.monotonic() + 5.0
            while not rec.status().caught_up and time_mod.monotonic() < deadline:
                time_mod.sleep(0.02)

            recovered = rec.status()
            self.assertFalse(recovered.session_expired)
            self.assertTrue(recovered.reconcile_healthy)
            self.assertTrue(recovered.caught_up)
            self.assertEqual(recovered.bars_reconciled_5m, 3)
        finally:
            rec.stop(timeout_seconds=2.0)

    def test_11_pending_persistence_flushed_during_graceful_shutdown(self) -> None:
        self._seed_bars(())
        worker = LiveCandlePersistenceWorker(connect=get_connection)
        worker.start()
        for i in range(3):
            ts = datetime(2030, 1, 4, 9, 15 + 5 * i, tzinfo=IST)
            worker.enqueue(_make_live_candle(ts, symbol=self.SYM))
        status = worker.stop(timeout_seconds=5.0)

        self.assertTrue(status.persistence_shutdown_clean)
        self.assertEqual(status.unpersisted_candles, 0)
        self.assertEqual(status.persisted_candles, 3)

    def test_12_persistence_capacity_exhaustion_never_silently_drops(self) -> None:
        # Never start worker; fill max_pending_candles=2 and submit a 3rd
        worker = LiveCandlePersistenceWorker(
            connect=get_connection,
            max_pending_candles=2,
        )
        c1 = _make_live_candle(datetime(2030, 1, 4, 9, 15, tzinfo=IST), symbol=self.SYM)
        c2 = _make_live_candle(datetime(2030, 1, 4, 9, 20, tzinfo=IST), symbol=self.SYM)
        c3 = _make_live_candle(datetime(2030, 1, 4, 9, 25, tzinfo=IST), symbol=self.SYM)

        self.assertTrue(worker.enqueue(c1))
        self.assertFalse(worker.enqueue(c2))
        self.assertFalse(worker.enqueue(c3))

        status = worker.status()
        self.assertTrue(status.capacity_exhausted)
        self.assertEqual(status.overflow_events, 2)
        self.assertGreaterEqual(status.unpersisted_candles, 2)

    def test_13_reconciler_shutdown_with_pending_work_is_bounded_and_honest(self) -> None:
        self._seed_bars(())
        provider = _FakeHistoricalProvider(self.all_5m)
        rec = self._new_reconciler(provider, timeframes=("5m",))
        # Enqueue work without starting worker, then stop
        rec.submit_window(
            "5m",
            datetime(2030, 1, 4, 9, 15, tzinfo=IST),
            datetime(2030, 1, 4, 9, 30, tzinfo=IST),
            reason="startup",
        )
        status = rec.stop(timeout_seconds=1.0)
        self.assertFalse(status.reconcile_shutdown_clean)
        self.assertEqual(status.pending_windows, 1)

    def test_14_recovery_on_verified_holiday_triggers_zero_windows(self) -> None:
        provider = _FakeHistoricalProvider(())
        rec = self._new_reconciler(
            provider,
            now_ist=datetime(2030, 1, 7, 12, 0, tzinfo=IST),
        )
        queued = rec.scan_gaps(reason="startup")
        self.assertEqual(len(queued), 0)
        self.assertEqual(provider.total_historical_calls, 0)
        rec.stop(timeout_seconds=1.0)

    def test_15_recovery_on_unknown_calendar_date_fabricates_zero_windows(self) -> None:
        empty_cal = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
        provider = _FakeHistoricalProvider(())
        rec = self._new_reconciler(
            provider,
            calendar=empty_cal,
            now_ist=datetime(2030, 1, 10, 12, 0, tzinfo=IST),
        )
        queued = rec.scan_gaps(reason="startup")
        self.assertEqual(len(queued), 0)
        self.assertEqual(provider.total_historical_calls, 0)
        rec.stop(timeout_seconds=1.0)

    def test_16_repeated_startup_scans_without_duplicate_db_keys(self) -> None:
        self._seed_bars(())
        provider = _FakeHistoricalProvider(self.all_1m + self.all_5m)
        rec = self._new_reconciler(provider, timeframes=("5m",))

        rec.scan_gaps(reason="startup")
        while rec.status().pending_windows > 0:
            rec.process_next_window()
        rec.stop(timeout_seconds=1.0)

        # Second startup scan finds complete DB coverage -> 0 new windows, 0 duplicates
        queued_2 = rec.scan_gaps(reason="startup")
        self.assertEqual(len(queued_2), 0)
        self.assertEqual(provider.total_historical_calls, 1)
        rec.stop(timeout_seconds=1.0)

    def test_17_recovery_after_historical_already_upgraded_websocket_candles(self) -> None:
        ws_5m = _generate_session_bars(
            self.trading_day, time(9, 15), time(9, 30), symbol=self.SYM, timeframe="5m", source="kite_websocket"
        )
        self._seed_bars(ws_5m)
        provider = _FakeHistoricalProvider(self.all_5m)
        rec = self._new_reconciler(provider, timeframes=("5m",))

        rec.scan_gaps(reason="startup")
        while rec.status().pending_windows > 0:
            rec.process_next_window()
        rec.stop(timeout_seconds=1.0)
        self.assertEqual(rec.status().bars_upgraded_5m, 3)

        # Subsequent recovery scan sees kite_historical already in place -> 0 gaps
        queued_after = rec.scan_gaps(reason="startup")
        self.assertEqual(len(queued_after), 0)
        rec.stop(timeout_seconds=1.0)

    def test_18_19_and_20_no_silent_data_loss_no_duplicate_keys_clean_shutdown(self) -> None:
        self._seed_bars(())
        worker = LiveCandlePersistenceWorker(connect=get_connection)
        worker.start()
        c1 = _make_live_candle(datetime(2030, 1, 4, 9, 15, tzinfo=IST), symbol=self.SYM)
        # Duplicate submission of same key
        worker.enqueue(c1)
        worker.enqueue(c1)
        status = worker.stop(timeout_seconds=5.0)

        self.assertTrue(status.persistence_shutdown_clean)
        self.assertEqual(status.unpersisted_candles, 0)
        self.assertFalse(worker.is_writer_alive())

        conn = get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM market_bars WHERE symbol = %s", (self.SYM,))
                self.assertEqual(cur.fetchone()[0], 1)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
