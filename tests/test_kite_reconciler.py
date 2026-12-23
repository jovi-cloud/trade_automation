"""Tests for Stage L4.4.2 NiftyHistoricalReconciler and DB gap recovery."""

import ast
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from src.database.bars import PostgresMarketDataRepository
from src.database.connection import get_connection
from src.integrations.kite import (
    KITE_HISTORICAL_SOURCE,
    KITE_WEBSOCKET_SOURCE,
    KiteAuthConfig,
    KiteInstrumentCache,
    KiteInstrumentService,
    KiteNetworkError,
    KiteSession,
    KiteSessionExpiredError,
    LiveCandlePersistenceWorker,
    LocalTokenStore,
    NiftyHistoricalReconciler,
    NiftyLiveCollector,
    group_missing_timestamps,
)
from src.integrations.kite import collector_cli
from src.market_data.models import MarketBar, VOLUME_UNAVAILABLE
from src.market_data.session import IST, TIMEFRAME_1M, TIMEFRAME_5M
from tests.test_kite_live_collector import (
    FAKE_ACCESS_TOKEN,
    FAKE_API_KEY,
    FAKE_API_SECRET,
    SpyRestClient,
    SpyTicker,
)


from tests.verified_calendar import verified_test_calendar

def _bar(
    ts,
    *,
    timeframe=TIMEFRAME_1M,
    source=KITE_HISTORICAL_SOURCE,
    is_complete=True,
    close="24501.00",
):
    return MarketBar(
        symbol="NIFTY",
        exchange="NSE",
        timeframe=timeframe,
        timestamp=ts,
        open=Decimal("24500.00"),
        high=Decimal("24505.00"),
        low=Decimal("24495.00"),
        close=Decimal(close),
        volume=0,
        source=source,
        is_complete=is_complete,
        volume_status=VOLUME_UNAVAILABLE,
    )


class FakeDbConnection:
    def __init__(self, *, fail_commit=False):
        self.commits = 0
        self.rollbacks = 0
        self.closed = False
        self.fail_commit = fail_commit

    def commit(self):
        if self.fail_commit:
            raise RuntimeError("commit failed")
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


class FakeRepo:
    def __init__(self, conn, *, initial_bars=(), fail_save_times=0):
        self.conn = conn
        self.bars = {b.identity(): b for b in initial_bars}
        self.fail_save_times = fail_save_times
        self.save_calls = 0
        self.registered = []

    def register_instrument(
        self, symbol, *, exchange, instrument_type, is_fno=False, is_active=True
    ):
        self.registered.append((symbol, exchange, instrument_type, is_fno, is_active))

    def get_historical_bars(self, symbol, timeframe, start, end):
        return tuple(
            sorted(
                (
                    b
                    for b in self.bars.values()
                    if b.symbol == symbol
                    and b.timeframe == timeframe
                    and start <= b.timestamp < end
                ),
                key=lambda x: x.timestamp,
            )
        )

    def save_bars(self, bars):
        self.save_calls += 1
        if self.save_calls <= self.fail_save_times:
            raise RuntimeError("db save failure")
        for b in bars:
            existing = self.bars.get(b.identity())
            if (
                existing is not None
                and existing.source == KITE_HISTORICAL_SOURCE
                and b.source != KITE_HISTORICAL_SOURCE
            ):
                continue
            self.bars[b.identity()] = b
        return len(bars)


class FakeProvider:
    def __init__(self, handler):
        self._handler = handler
        self.calls = []

    def get_historical_bars(
        self, symbol, timeframe, start, end, *, reference_time=None
    ):
        self.calls.append((symbol, timeframe, start, end, reference_time))
        return self._handler(symbol, timeframe, start, end, reference_time)


class NiftyHistoricalReconcilerTests(unittest.TestCase):
    def test_missing_1m_and_5m_detection_with_weekend_holiday_and_empty_session(self):
        # Fri Dec 4 has 09:15 and 09:17 (09:16 missing for 1m; 09:20 missing for 5m);
        # Sat Dec 5 & Sun Dec 6 are weekends; Mon Dec 7 is holiday; Tue Dec 8 is empty weekday.
        fri = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        tue = datetime(2026, 12, 8, 9, 15, tzinfo=IST)
        mon_holiday = datetime(2026, 12, 7, 9, 15, tzinfo=IST).date()
        existing = [
            _bar(fri, timeframe=TIMEFRAME_1M),
            _bar(fri + timedelta(minutes=2), timeframe=TIMEFRAME_1M),
            _bar(fri, timeframe=TIMEFRAME_5M),
        ]
        conn = FakeDbConnection()
        repo = FakeRepo(conn, initial_bars=existing)
        provider = FakeProvider(lambda *a: ())
        reconciler = NiftyHistoricalReconciler(
            provider,
            connect=lambda: conn,
            repository_factory=lambda _c: repo,
            completion_grace_seconds=0, calendar=verified_test_calendar(holidays=(mon_holiday,)))

        # Check Fri 09:15..09:25
        miss_1m = reconciler.detect_missing_intervals(
            TIMEFRAME_1M,
            fri,
            fri + timedelta(minutes=5),
            now=fri + timedelta(minutes=10),
        )
        self.assertEqual(
            miss_1m,
            (
                fri + timedelta(minutes=1),
                fri + timedelta(minutes=3),
                fri + timedelta(minutes=4),
            ),
        )
        miss_5m = reconciler.detect_missing_intervals(
            TIMEFRAME_5M,
            fri,
            fri + timedelta(minutes=10),
            now=fri + timedelta(minutes=15),
        )
        self.assertEqual(miss_5m, (fri + timedelta(minutes=5),))

        # Weekend + explicit holiday excluded, while empty Tue weekday IS detected.
        miss_span = reconciler.detect_missing_intervals(
            TIMEFRAME_5M,
            datetime(2026, 12, 5, 9, 15, tzinfo=IST),
            tue + timedelta(minutes=10),
            now=tue + timedelta(minutes=15),
        )
        self.assertEqual(miss_span, (tue, tue + timedelta(minutes=5)))

    def test_contiguous_missing_window_grouping_and_max_span(self):
        t0 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        ts = [t0, t0 + timedelta(minutes=1), t0 + timedelta(minutes=2), t0 + timedelta(minutes=5)]
        windows = group_missing_timestamps(ts, TIMEFRAME_1M, max_window_hours=1)
        self.assertEqual(len(windows), 2)
        self.assertEqual((windows[0].start, windows[0].end), (t0, t0 + timedelta(minutes=3)))
        self.assertEqual(
            (windows[1].start, windows[1].end),
            (t0 + timedelta(minutes=5), t0 + timedelta(minutes=6)),
        )

    def test_reconcile_fetches_excludes_forming_persists_partial_and_is_idempotent(self):
        t0 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        now = t0 + timedelta(minutes=3, seconds=10)
        # Existing websocket bar at 09:15; missing 09:16; 09:17; 09:18 forming.
        ws_bar = _bar(t0, timeframe=TIMEFRAME_1M, source=KITE_WEBSOCKET_SOURCE, close="24499.00")
        conn = FakeDbConnection()
        repo = FakeRepo(conn, initial_bars=[ws_bar])

        def handler(_sym, tf, start, end, ref):
            if tf == TIMEFRAME_5M:
                return ()
            # Return confirmed 09:15 + 09:16, omit 09:17 (partial response), plus forming 09:18.
            return (
                _bar(t0, timeframe=TIMEFRAME_1M, close="24500.50", is_complete=True),
                _bar(t0 + timedelta(minutes=1), timeframe=TIMEFRAME_1M, close="24502.00", is_complete=True),
                _bar(t0 + timedelta(minutes=3), timeframe=TIMEFRAME_1M, close="24505.00", is_complete=False),
            )

        reconciler = NiftyHistoricalReconciler(
            FakeProvider(handler),
            connect=lambda: conn,
            repository_factory=lambda _c: repo,
            completion_grace_seconds=2.0,
            clock=lambda: now, calendar=verified_test_calendar())
        status1 = reconciler.reconcile_once(start=t0, end=now, now=now)
        # 09:17 is required and still missing: the ledger keeps it, so health and caught_up are false.
        self.assertFalse(status1.reconcile_healthy)
        self.assertFalse(status1.caught_up)
        self.assertEqual(status1.unresolved_missing_bars, 1)
        self.assertEqual(status1.bars_reconciled_1m, 2)
        self.assertEqual(repo.bars[("NIFTY", "1m", t0)].source, KITE_HISTORICAL_SOURCE)
        self.assertEqual(repo.bars[("NIFTY", "1m", t0)].close, Decimal("24500.50"))
        self.assertEqual(repo.bars[("NIFTY", "1m", t0)].volume_status, VOLUME_UNAVAILABLE)
        self.assertNotIn(("NIFTY", "1m", t0 + timedelta(minutes=3)), repo.bars)
        # Missing 09:17 was NOT fabricated.
        self.assertNotIn(("NIFTY", "1m", t0 + timedelta(minutes=2)), repo.bars)

        # Repeated reconciliation does not duplicate rows.
        reconciler.reconcile_once(start=t0, end=now, now=now)
        self.assertEqual(len([k for k in repo.bars if k[1] == "1m"]), 2)

    def test_kite_network_failure_and_db_rollback_preserve_window_and_retry(self):
        t0 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        now = t0 + timedelta(minutes=5)
        conn = FakeDbConnection()
        repo = FakeRepo(conn, fail_save_times=1)
        api_attempts = {"n": 0}

        def handler(_sym, tf, _s, _e, _ref):
            api_attempts["n"] += 1
            if api_attempts["n"] == 1:
                raise KiteNetworkError("429 Too Many Requests")
            return (_bar(t0, timeframe=TIMEFRAME_1M),) if tf == TIMEFRAME_1M else ()

        reconciler = NiftyHistoricalReconciler(
            FakeProvider(handler),
            connect=lambda: conn,
            repository_factory=lambda _c: repo,
            timeframes=(TIMEFRAME_1M,),
            backoff_base_seconds=0.0,
            max_retries=3,
            completion_grace_seconds=0.0,
            clock=lambda: now, calendar=verified_test_calendar())
        self.assertTrue(reconciler.submit_window(TIMEFRAME_1M, t0, t0 + timedelta(minutes=1)))

        # Attempt 1: Kite 429/network failure -> window moves to retry_pending.
        ok1, _ = reconciler.process_next_window(now=now)
        self.assertFalse(ok1)
        self.assertEqual(reconciler.status().retry_pending_windows, 1)
        self.assertFalse(reconciler.status().reconcile_healthy)

        # Attempt 2: DB save fails -> rollback called, window still in retry_pending.
        ok2, _ = reconciler.process_next_window(now=now)
        self.assertFalse(ok2)
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(reconciler.status().retry_pending_windows, 1)

        # Attempt 3: succeeds -> retry cleared, healthy restored.
        ok3, _ = reconciler.process_next_window(now=now)
        self.assertTrue(ok3)
        st = reconciler.status()
        self.assertTrue(st.reconcile_healthy)
        self.assertEqual(st.retry_pending_windows, 0)
        self.assertEqual(st.bars_reconciled_1m, 1)

    def test_expired_kite_session_stops_retries_and_reports_failed(self):
        t0 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        conn = FakeDbConnection()
        repo = FakeRepo(conn)

        def handler(*_args):
            raise KiteSessionExpiredError("Token expired")

        reconciler = NiftyHistoricalReconciler(
            FakeProvider(handler),
            connect=lambda: conn,
            repository_factory=lambda _c: repo,
            timeframes=(TIMEFRAME_1M,),
            completion_grace_seconds=0.0,
            clock=lambda: t0 + timedelta(minutes=5), calendar=verified_test_calendar())
        reconciler.submit_window(TIMEFRAME_1M, t0, t0 + timedelta(minutes=1))
        ok, _ = reconciler.process_next_window(now=t0 + timedelta(minutes=5))
        self.assertFalse(ok)
        st = reconciler.status()
        self.assertTrue(st.session_expired)
        self.assertFalse(st.reconcile_healthy)
        self.assertEqual(st.failed_windows, 1)
        self.assertEqual(st.retry_pending_windows, 0)

    def test_bounded_pending_windows_and_no_silent_eviction(self):
        t0 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        conn = FakeDbConnection()
        reconciler = NiftyHistoricalReconciler(
            FakeProvider(lambda *a: ()),
            connect=lambda: conn,
            repository_factory=lambda _c: FakeRepo(conn),
            max_pending_windows=2, calendar=verified_test_calendar())
        self.assertTrue(reconciler.submit_window(TIMEFRAME_1M, t0, t0 + timedelta(minutes=1)))
        self.assertTrue(
            reconciler.submit_window(
                TIMEFRAME_1M, t0 + timedelta(minutes=2), t0 + timedelta(minutes=3)
            )
        )
        # Duplicate is idempotent.
        self.assertTrue(reconciler.submit_window(TIMEFRAME_1M, t0, t0 + timedelta(minutes=1)))
        # Third distinct window rejected without evicting existing 2 windows.
        self.assertFalse(
            reconciler.submit_window(
                TIMEFRAME_1M, t0 + timedelta(minutes=4), t0 + timedelta(minutes=5)
            )
        )
        st = reconciler.status()
        self.assertTrue(st.capacity_exhausted)
        self.assertFalse(st.reconcile_healthy)
        self.assertEqual(st.overflow_events, 1)
        self.assertEqual(st.pending_windows, 2)

    def test_session_expiry_parks_worker_without_busy_spin_and_wakes_on_stop(self):
        t0 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        conn = FakeDbConnection()
        provider = FakeProvider(
            lambda *_a: (_ for _ in ()).throw(KiteSessionExpiredError("Token expired"))
        )
        process_calls = {"count": 0}

        class SpyReconciler(NiftyHistoricalReconciler):
            def process_next_window(self, *, now=None):
                process_calls["count"] += 1
                return super().process_next_window(now=now)

        reconciler = SpyReconciler(
            provider,
            connect=lambda: conn,
            repository_factory=lambda _c: FakeRepo(conn),
            timeframes=(TIMEFRAME_1M,),
            completion_grace_seconds=0.0,
            clock=lambda: t0 + timedelta(minutes=10),
        )
        # Queue 3 pending windows; the first fails with KiteSessionExpiredError,
        # leaving 2 pending windows in the queue.
        for idx in range(3):
            self.assertTrue(
                reconciler.submit_window(
                    TIMEFRAME_1M,
                    t0 + timedelta(minutes=idx * 2),
                    t0 + timedelta(minutes=idx * 2 + 1),
                )
            )

        reconciler.start()
        time.sleep(0.15)
        self.assertEqual(process_calls["count"], 1)
        self.assertEqual(len(provider.calls), 1)
        self.assertTrue(reconciler.status().session_expired)
        self.assertEqual(reconciler.status().pending_windows, 2)

        t_stop = time.monotonic()
        st = reconciler.stop(timeout_seconds=1.0)
        stop_elapsed = time.monotonic() - t_stop
        self.assertLess(stop_elapsed, 0.25)
        self.assertFalse(reconciler.is_alive())
        self.assertFalse(st.reconcile_shutdown_clean)
        self.assertEqual(st.pending_windows, 2)
        self.assertEqual(st.failed_windows, 1)

    def test_bounded_shutdown_clean_and_blocked_timeout(self):
        t0 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        gate = threading.Event()
        conn = FakeDbConnection()

        def blocking_handler(_sym, tf, start, end, _ref):
            gate.wait(timeout=5.0)
            return (_bar(start, timeframe=tf),)

        reconciler = NiftyHistoricalReconciler(
            FakeProvider(blocking_handler),
            connect=lambda: conn,
            repository_factory=lambda _c: FakeRepo(conn),
            completion_grace_seconds=0.0,
            clock=lambda: t0 + timedelta(minutes=5), calendar=verified_test_calendar())
        reconciler.start()
        reconciler.submit_window(TIMEFRAME_1M, t0, t0 + timedelta(minutes=1))
        time.sleep(0.05)
        try:
            st = reconciler.stop(timeout_seconds=0.05)
            self.assertTrue(reconciler.is_alive())
            self.assertFalse(st.reconcile_shutdown_clean)
        finally:
            gate.set()
            st_clean = reconciler.stop(timeout_seconds=1.0)
            self.assertFalse(reconciler.is_alive())
            self.assertTrue(st_clean.reconcile_shutdown_clean)

    def test_reconciler_isolated_from_live_collector_persistence_and_orders(self):
        source = Path("src/integrations/kite/reconciler.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        forbidden = {
            "KiteTicker",
            "NiftyLiveCollector",
            "LiveCandlePersistenceWorker",
            "place_order",
            "modify_order",
            "cancel_order",
        }
        names = {
            node.id for node in ast.walk(tree) if isinstance(node, ast.Name)
        } | {
            node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)
        }
        self.assertEqual(names & forbidden, set())


class NiftyHistoricalReconcilerPostgresTests(unittest.TestCase):
    def setUp(self):
        self.conn = get_connection()
        self.conn.rollback()

    def tearDown(self):
        self.conn.rollback()
        self.conn.close()

    def test_isolated_db_historical_replaces_ws_and_protects_historical(self):
        repo = PostgresMarketDataRepository(self.conn)
        repo.register_instrument(
            "NIFTY",
            exchange="NSE",
            instrument_type="INDEX",
            is_fno=False,
            is_active=True,
        )
        t0 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        ws_bar = _bar(t0, timeframe=TIMEFRAME_1M, source=KITE_WEBSOCKET_SOURCE, close="24495.00")
        repo.save_bars([ws_bar])

        class NonClosingConn:
            def __init__(self, inner):
                self._inner = inner

            def cursor(self):
                return self._inner.cursor()

            def commit(self):
                pass

            def rollback(self):
                self._inner.rollback()

            def close(self):
                pass

        wrapped = NonClosingConn(self.conn)
        reconciler = NiftyHistoricalReconciler(
            FakeProvider(
                lambda _s, tf, *_a: (
                    (_bar(t0, timeframe=TIMEFRAME_1M, close="24501.25"),)
                    if tf == TIMEFRAME_1M
                    else ()
                )
            ),
            connect=lambda: wrapped,
            timeframes=(TIMEFRAME_1M,),
            completion_grace_seconds=0.0,
            clock=lambda: t0 + timedelta(minutes=5), calendar=verified_test_calendar())
        st = reconciler.reconcile_once(
            start=t0,
            end=t0 + timedelta(minutes=1),
            now=t0 + timedelta(minutes=5),
        )
        self.assertEqual(st.bars_reconciled_1m, 1)

        stored = repo.get_historical_bars("NIFTY", TIMEFRAME_1M, t0, t0 + timedelta(minutes=1))
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0].source, KITE_HISTORICAL_SOURCE)
        self.assertEqual(stored[0].close, Decimal("24501.25"))

        # Subsequent WebSocket write cannot overwrite kite_historical.
        repo.save_bars([_bar(t0, timeframe=TIMEFRAME_1M, source=KITE_WEBSOCKET_SOURCE, close="24496.00")])
        stored_after = repo.get_historical_bars("NIFTY", TIMEFRAME_1M, t0, t0 + timedelta(minutes=1))
        self.assertEqual(stored_after[0].source, KITE_HISTORICAL_SOURCE)
        self.assertEqual(stored_after[0].close, Decimal("24501.25"))


def _make_collector(tmp, *, persistence_worker=None, reconciler=None, clock=None):
    config = KiteAuthConfig(
        api_key=FAKE_API_KEY,
        api_secret=FAKE_API_SECRET,
        token_store_path=Path(tmp) / ".kite" / "session.json",
    )
    store = LocalTokenStore(config.token_store_path)
    store.save(
        KiteSession(
            access_token=FAKE_ACCESS_TOKEN,
            user_id="AB1234",
            user_shortname="Test",
            broker="ZERODHA",
            created_at=datetime.now(timezone.utc),
        )
    )
    cache = KiteInstrumentCache(Path(tmp) / ".kite" / "instruments_nse.json")
    now_ist = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
    inst_svc = KiteInstrumentService(
        config,
        token_store=store,
        cache=cache,
        kite_factory=lambda _k: SpyRestClient(),
        clock=lambda: now_ist,
    )
    tickers = []

    def _factory(api_key, access_token):
        ticker = SpyTicker(api_key, access_token)
        tickers.append(ticker)
        return ticker

    collector = NiftyLiveCollector(
        config,
        token_store=store,
        instrument_service=inst_svc,
        ticker_factory=_factory,
        persistence_worker=persistence_worker,
        persist_shutdown_timeout_seconds=0.3,
        reconciler=reconciler,
        reconcile_shutdown_timeout_seconds=0.3,
        clock=clock,
    )
    return collector, tickers


class CollectorReconcilerIntegrationTests(unittest.TestCase):
    def test_collector_without_reconciler_preserves_disabled_behaviour(self):
        with tempfile.TemporaryDirectory() as tmp:
            collector, _tickers = _make_collector(
                tmp,
                reconciler=None,
                clock=lambda: datetime(2026, 12, 4, 9, 15, 5, tzinfo=IST),
            )
            collector.start(threaded_ticker=True)
            collector.stop()
            summary = collector.status_summary()
            self.assertFalse(summary["reconciliation_enabled"])
            self.assertNotIn("reconcile_runs", summary)
            self.assertTrue(summary["shutdown_clean"])

    def test_startup_reconciliation_does_not_delay_websocket_connect(self):
        scan_gate = threading.Event()
        conn = FakeDbConnection()
        repo = FakeRepo(conn)

        class SlowScanReconciler(NiftyHistoricalReconciler):
            def scan_gaps(self, **kwargs):
                scan_gate.wait(timeout=5.0)
                return ()

        reconciler = SlowScanReconciler(
            FakeProvider(lambda *a: ()),
            connect=lambda: conn,
            repository_factory=lambda _c: repo,
        )
        with tempfile.TemporaryDirectory() as tmp:
            collector, tickers = _make_collector(
                tmp,
                reconciler=reconciler,
                clock=lambda: datetime(2026, 12, 4, 9, 15, 5, tzinfo=IST),
            )
            t_start = time.monotonic()
            collector.start(threaded_ticker=True)
            elapsed = time.monotonic() - t_start
            self.assertLess(elapsed, 0.5)
            self.assertEqual(len(tickers[0].connect_calls), 1)
            scan_gate.set()
            collector.stop()

    def test_unexpected_disconnect_and_reconnect_submits_ist_windows_without_duplicates(self):
        t0 = datetime(2026, 12, 4, 9, 15, 20, tzinfo=IST)
        t_reconnect = datetime(2026, 12, 4, 9, 18, 40, tzinfo=IST)
        current_time = [t0]
        conn = FakeDbConnection()
        repo = FakeRepo(conn, initial_bars=[_bar(t0.replace(second=0), timeframe=TIMEFRAME_1M), _bar(t0.replace(second=0), timeframe=TIMEFRAME_5M)])
        provider_calls = []

        def handler(sym, tf, start, end, ref):
            provider_calls.append((sym, tf, start, end))
            step = timedelta(minutes=1) if tf == TIMEFRAME_1M else timedelta(minutes=5)
            bars = []
            ts = start
            while ts + step <= min(end, ref):
                bars.append(_bar(ts, timeframe=tf))
                ts += step
            return tuple(bars)

        reconciler = NiftyHistoricalReconciler(
            FakeProvider(handler),
            connect=lambda: conn,
            repository_factory=lambda _c: repo,
            completion_grace_seconds=0.0,
            clock=lambda: current_time[0], calendar=verified_test_calendar())
        with tempfile.TemporaryDirectory() as tmp:
            collector, tickers = _make_collector(
                tmp,
                reconciler=reconciler,
                clock=lambda: current_time[0],
            )
            collector.start(threaded_ticker=True)
            ticker = tickers[0]
            # Wait (bounded) for the startup backlog to settle; a fixed sleep assumed it drains in 50 ms.
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline and not reconciler.status().caught_up:
                time.sleep(0.01)
            self.assertTrue(reconciler.status().caught_up)
            provider_calls.clear()

            # Simulate unexpected disconnect at 09:16:15, duplicate on_reconnect, then reconnect at 09:18:40.
            current_time[0] = datetime(2026, 12, 4, 9, 16, 15, tzinfo=IST)
            ticker.on_close(ticker, 1006, "Abnormal closure")
            ticker.on_reconnect(ticker, 1)
            current_time[0] = t_reconnect
            ticker.on_connect(ticker, {"status": "reconnected"})
            # Duplicate on_connect must not submit duplicate windows.
            ticker.on_connect(ticker, {"status": "reconnected"})
            reconnect_day = datetime(2026, 12, 4, 9, 16, tzinfo=IST)
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline and not (
                any(c[1] == TIMEFRAME_1M and c[2] == reconnect_day for c in provider_calls)
                and any(c[1] == TIMEFRAME_5M and c[2] == datetime(2026, 12, 4, 9, 15, tzinfo=IST) for c in provider_calls)
            ):
                time.sleep(0.01)
            collector.stop()

        reconnect_1m = [c for c in provider_calls if c[1] == TIMEFRAME_1M]
        reconnect_5m = [c for c in provider_calls if c[1] == TIMEFRAME_5M]
        self.assertEqual(len(reconnect_1m), 1)
        self.assertEqual(reconnect_1m[0][2], datetime(2026, 12, 4, 9, 16, tzinfo=IST))
        self.assertEqual(reconnect_1m[0][3], datetime(2026, 12, 4, 9, 19, tzinfo=IST))
        self.assertEqual(len(reconnect_5m), 1)
        self.assertEqual(reconnect_5m[0][2], datetime(2026, 12, 4, 9, 15, tzinfo=IST))
        self.assertEqual(reconnect_5m[0][3], datetime(2026, 12, 4, 9, 20, tzinfo=IST))

    def test_intentional_shutdown_does_not_create_outage_windows(self):
        conn = FakeDbConnection()
        repo = FakeRepo(conn)
        submitted = []

        class SpyReconciler(NiftyHistoricalReconciler):
            def submit_window(self, timeframe, start, end, *, reason="manual"):
                submitted.append((timeframe, start, end, reason))
                return super().submit_window(timeframe, start, end, reason=reason)

        reconciler = SpyReconciler(
            FakeProvider(lambda *a: ()),
            connect=lambda: conn,
            repository_factory=lambda _c: repo,
        )
        with tempfile.TemporaryDirectory() as tmp:
            collector, _tickers = _make_collector(
                tmp,
                reconciler=reconciler,
                clock=lambda: datetime(2026, 12, 4, 9, 15, 5, tzinfo=IST),
            )
            collector.start(threaded_ticker=True)
            collector.stop()
        self.assertEqual([s for s in submitted if s[3] == "reconnect"], [])

    def test_reconciler_failure_does_not_stop_live_ticks_or_persistence(self):
        conn_persist = FakeDbConnection()
        repo_persist = FakeRepo(conn_persist)
        persist_worker = LiveCandlePersistenceWorker(
            connect=lambda: conn_persist,
            repository_factory=lambda _c: repo_persist,
        )
        conn_rec = FakeDbConnection()
        reconciler = NiftyHistoricalReconciler(
            FakeProvider(lambda *a: (_ for _ in ()).throw(KiteNetworkError("API down"))),
            connect=lambda: conn_rec,
            repository_factory=lambda _c: FakeRepo(conn_rec),
            backoff_base_seconds=0.0,
            max_retries=1,
            completion_grace_seconds=0.0,
            clock=lambda: datetime(2026, 12, 4, 9, 16, 5, tzinfo=IST), calendar=verified_test_calendar())
        current_time = [datetime(2026, 12, 4, 9, 15, 10, tzinfo=IST)]
        with tempfile.TemporaryDirectory() as tmp:
            collector, tickers = _make_collector(
                tmp,
                persistence_worker=persist_worker,
                reconciler=reconciler,
                clock=lambda: current_time[0],
            )
            collector.start(threaded_ticker=True)
            ticker = tickers[0]
            ticker.on_ticks(
                ticker,
                [
                    {
                        "instrument_token": 256265,
                        "last_price": 24500.0,
                        "exchange_timestamp": datetime(2026, 12, 4, 9, 15, 10, tzinfo=IST),
                    }
                ],
            )
            current_time[0] = datetime(2026, 12, 4, 9, 16, 5, tzinfo=IST)
            ticker.on_ticks(
                ticker,
                [
                    {
                        "instrument_token": 256265,
                        "last_price": 24505.0,
                        "exchange_timestamp": datetime(2026, 12, 4, 9, 16, 5, tzinfo=IST),
                    }
                ],
            )
            time.sleep(0.1)
            collector.stop()

        summary = collector.status_summary()
        self.assertEqual(summary["accepted_ticks"], 2)
        self.assertEqual(summary["persisted_candles"], 1)
        self.assertTrue(summary["reconciliation_enabled"])
        self.assertFalse(summary["reconcile_healthy"])
        self.assertGreater(summary["reconcile_errors"], 0)
        for key in (
            "reconciliation_enabled",
            "reconcile_healthy",
            "reconcile_runs",
            "gaps_detected_1m",
            "gaps_detected_5m",
            "bars_reconciled_1m",
            "bars_reconciled_5m",
            "reconcile_errors",
            "pending_windows",
            "failed_windows",
            "capacity_exhausted",
            "session_expired",
            "reconcile_shutdown_clean",
        ):
            self.assertIn(key, summary)

    def test_bounded_shutdown_reports_alive_reconciler_thread(self):
        gate = threading.Event()
        conn = FakeDbConnection()
        reconciler = NiftyHistoricalReconciler(
            FakeProvider(lambda *a: (gate.wait(timeout=5.0), ())[1]),
            connect=lambda: conn,
            repository_factory=lambda _c: FakeRepo(conn),
            completion_grace_seconds=0.0,
            clock=lambda: datetime(2026, 12, 4, 9, 15, 5, tzinfo=IST), calendar=verified_test_calendar())
        with tempfile.TemporaryDirectory() as tmp:
            collector, _tickers = _make_collector(
                tmp,
                reconciler=reconciler,
                clock=lambda: datetime(2026, 12, 4, 9, 15, 5, tzinfo=IST),
            )
            collector.start(threaded_ticker=True)
            reconciler.submit_window(
                TIMEFRAME_1M,
                datetime(2026, 12, 4, 9, 15, tzinfo=IST),
                datetime(2026, 12, 4, 9, 16, tzinfo=IST),
            )
            time.sleep(0.05)
            try:
                collector.stop()
                summary = collector.status_summary()
                self.assertFalse(summary["reconcile_shutdown_clean"])
                self.assertFalse(summary["shutdown_clean"])
                self.assertIn("nifty-reconciler", summary["alive_threads"])
            finally:
                gate.set()
                reconciler.stop(timeout_seconds=1.0)

    def test_cli_with_and_without_reconcile_flag(self):
        created = []

        class StubCollector:
            def __init__(self, config, **kwargs):
                created.append(kwargs)
                self.noreconnect_triggered = False
                self._stop_event = threading.Event()

            def start(self, threaded_ticker=True):
                pass

            def stop(self):
                pass

            def status_summary(self):
                return {"reconciliation_enabled": created[-1].get("reconciler") is not None}

        cfg = KiteAuthConfig(api_key=FAKE_API_KEY, api_secret=FAKE_API_SECRET)
        with (
            patch.object(collector_cli, "load_kite_config", return_value=cfg),
            patch.object(collector_cli, "NiftyLiveCollector", StubCollector),
            patch.object(collector_cli, "NiftyHistoricalReconciler", return_value="REC_OBJ") as rec_cls,
            patch.object(collector_cli, "KiteMarketDataProvider", return_value="PROV_OBJ"),
        ):
            rc1 = collector_cli.main(["--max-runtime-seconds", "0"])
            self.assertEqual(rc1, 0)
            self.assertIsNone(created[-1]["reconciler"])
            rec_cls.assert_not_called()

            rc2 = collector_cli.main(["--max-runtime-seconds", "0", "--reconcile"])
            self.assertEqual(rc2, 0)
            self.assertEqual(created[-1]["reconciler"], "REC_OBJ")
            rec_cls.assert_called_once()
            self.assertEqual(rec_cls.call_args.kwargs["sweep_interval_seconds"], 300.0)

            rc3 = collector_cli.main(
                ["--max-runtime-seconds", "0", "--reconcile", "--reconcile-sweep-seconds", "0"]
            )
            self.assertEqual(rc3, 0)
            self.assertEqual(rec_cls.call_args.kwargs["sweep_interval_seconds"], 0.0)


class PeriodicSweepTests(unittest.TestCase):
    def test_disabled_periodic_sweeps_none_zero_and_negative(self):
        t0 = datetime(2026, 12, 4, 11, 30, tzinfo=IST)
        mono = [1000.0]
        for val in (None, 0, -10.0):
            conn = FakeDbConnection()
            rec = NiftyHistoricalReconciler(
                FakeProvider(lambda *a: ()),
                connect=lambda: conn,
                repository_factory=lambda _c: FakeRepo(conn),
                sweep_interval_seconds=val,
                clock=lambda: t0,
                monotonic=lambda: mono[0], calendar=verified_test_calendar())
            self.assertIsNone(rec.sweep_interval_seconds)
            mono[0] += 1000.0
            self.assertFalse(rec._maybe_run_periodic_sweep())
            self.assertEqual(rec.status().sweep_runs, 0)

    def test_five_minute_scheduling_and_60m_rolling_lookback(self):
        now_ist = [datetime(2026, 12, 4, 11, 30, 5, tzinfo=IST)]
        mono = [1000.0]
        scanned_windows = []
        conn = FakeDbConnection()
        repo = FakeRepo(conn)
        provider = FakeProvider(lambda *a: ())

        class SpyReconciler(NiftyHistoricalReconciler):
            def scan_gaps(self, **kwargs):
                scanned_windows.append((kwargs.get("start"), kwargs.get("end"), kwargs.get("reason")))
                return super().scan_gaps(**kwargs)

        rec = SpyReconciler(
            provider,
            connect=lambda: conn,
            repository_factory=lambda _c: repo,
            sweep_interval_seconds=300.0,
            sweep_lookback_minutes=60,
            clock=lambda: now_ist[0],
            monotonic=lambda: mono[0],
        )
        # Before 300s elapsed -> does not sweep.
        mono[0] = 1299.0
        self.assertFalse(rec._maybe_run_periodic_sweep())
        self.assertEqual(rec.status().sweep_runs, 0)

        # At 300s elapsed -> sweeps bounded [10:30:05, 11:30:05) rolling window.
        mono[0] = 1300.0
        self.assertTrue(rec._maybe_run_periodic_sweep())
        self.assertEqual(rec.status().sweep_runs, 1)
        self.assertEqual(rec.status().last_sweep_at, now_ist[0].isoformat())
        self.assertEqual(len(scanned_windows), 1)
        self.assertEqual(scanned_windows[0][0], datetime(2026, 12, 4, 10, 30, 5, tzinfo=IST))
        self.assertEqual(scanned_windows[0][1], now_ist[0])
        self.assertEqual(scanned_windows[0][2], "sweep")

        # Near market open (09:30:05) -> clamped to 09:15:00 session open.
        now_ist[0] = datetime(2026, 12, 4, 9, 30, 5, tzinfo=IST)
        mono[0] = 1600.0
        self.assertTrue(rec._maybe_run_periodic_sweep())
        self.assertEqual(scanned_windows[-1][0], datetime(2026, 12, 4, 9, 15, 0, tzinfo=IST))

    def test_weekend_holiday_market_hours_and_single_post_close_sweep(self):
        now_ist = [datetime(2026, 12, 5, 11, 0, tzinfo=IST)]  # Saturday
        mono = [1000.0]
        holiday_mon = datetime(2026, 12, 7, 9, 15, tzinfo=IST).date()
        conn = FakeDbConnection()
        rec = NiftyHistoricalReconciler(
            FakeProvider(lambda *a: ()),
            connect=lambda: conn,
            repository_factory=lambda _c: FakeRepo(conn),
            sweep_interval_seconds=300.0,
            holidays={holiday_mon},
            clock=lambda: now_ist[0],
            monotonic=lambda: mono[0], calendar=verified_test_calendar())

        for dt in (
            datetime(2026, 12, 5, 11, 0, tzinfo=IST),   # Saturday
            datetime(2026, 12, 6, 11, 0, tzinfo=IST),   # Sunday
            datetime(2026, 12, 7, 11, 0, tzinfo=IST),   # Explicit holiday
            datetime(2026, 12, 4, 9, 14, tzinfo=IST),   # Pre-open
            datetime(2026, 12, 4, 15, 36, tzinfo=IST),  # Past post-close cutoff
        ):
            now_ist[0] = dt
            mono[0] += 400.0
            self.assertFalse(rec._maybe_run_periodic_sweep())

        self.assertEqual(rec.status().sweep_runs, 0)

        # Final post-close sweep at 15:31 IST runs once; 15:34 IST is skipped.
        now_ist[0] = datetime(2026, 12, 4, 15, 31, tzinfo=IST)
        mono[0] += 400.0
        self.assertTrue(rec._maybe_run_periodic_sweep())
        self.assertEqual(rec.status().sweep_runs, 1)

        now_ist[0] = datetime(2026, 12, 4, 15, 34, tzinfo=IST)
        mono[0] += 400.0
        self.assertFalse(rec._maybe_run_periodic_sweep())
        self.assertEqual(rec.status().sweep_runs, 1)

    def test_overlap_detection_and_zero_api_calls_when_db_complete(self):
        t0 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        conn = FakeDbConnection()
        provider = FakeProvider(lambda *a: ())
        rec = NiftyHistoricalReconciler(
            provider,
            connect=lambda: conn,
            repository_factory=lambda _c: FakeRepo(conn), calendar=verified_test_calendar())
        # Pending window [09:15, 10:00) covers sub-window [09:20, 09:25).
        self.assertTrue(rec.submit_window(TIMEFRAME_1M, t0, t0 + timedelta(minutes=45), reason="startup"))
        self.assertTrue(
            rec.submit_window(
                TIMEFRAME_1M,
                t0 + timedelta(minutes=5),
                t0 + timedelta(minutes=10),
                reason="sweep",
            )
        )
        self.assertEqual(rec.status().pending_windows, 1)

        # Move to in-flight and verify overlap still prevents duplicate submission.
        with rec._lock:
            w = rec._next_window_locked()
            self.assertIsNotNone(w)
        self.assertTrue(
            rec.submit_window(
                TIMEFRAME_1M,
                t0 + timedelta(minutes=5),
                t0 + timedelta(minutes=10),
                reason="sweep",
            )
        )
        self.assertEqual(rec.status().pending_windows, 0)

        # Move to retry buffer and verify overlap still prevents duplicate submission.
        with rec._lock:
            rec._in_flight_window = None
            rec._retry_windows.append(w)
        self.assertTrue(
            rec.submit_window(
                TIMEFRAME_1M,
                t0 + timedelta(minutes=5),
                t0 + timedelta(minutes=10),
                reason="sweep",
            )
        )
        self.assertEqual(rec.status().pending_windows, 0)

        # Complete DB rows -> periodic sweep makes zero Kite API calls.
        now = datetime(2026, 12, 4, 9, 20, 5, tzinfo=IST)
        full_1m = [_bar(t0 + timedelta(minutes=i), timeframe=TIMEFRAME_1M) for i in range(5)]
        full_5m = [_bar(t0, timeframe=TIMEFRAME_5M)]
        mono = [1000.0]
        rec_full = NiftyHistoricalReconciler(
            provider,
            connect=lambda: conn,
            repository_factory=lambda _c: FakeRepo(conn, initial_bars=full_1m + full_5m),
            sweep_interval_seconds=300.0,
            clock=lambda: now,
            monotonic=lambda: mono[0], calendar=verified_test_calendar())
        mono[0] = 1400.0
        self.assertTrue(rec_full._maybe_run_periodic_sweep())
        self.assertEqual(len(provider.calls), 0)

    def test_sweep_skips_on_capacity_exhaustion_session_expiry_and_failure_backoff(self):
        t0 = datetime(2026, 12, 4, 11, 30, 5, tzinfo=IST)
        mono = [1000.0]
        conn = FakeDbConnection()
        rec = NiftyHistoricalReconciler(
            FakeProvider(lambda *a: ()),
            connect=lambda: conn,
            repository_factory=lambda _c: FakeRepo(conn),
            max_pending_windows=1,
            sweep_interval_seconds=300.0,
            clock=lambda: t0,
            monotonic=lambda: mono[0], calendar=verified_test_calendar())
        self.assertTrue(rec.submit_window(TIMEFRAME_1M, t0 - timedelta(minutes=10), t0 - timedelta(minutes=5)))
        mono[0] = 1400.0
        # Skipped because capacity is full; does NOT increment sweep_runs or evict existing window.
        self.assertFalse(rec._maybe_run_periodic_sweep())
        self.assertEqual(rec.status().sweep_runs, 0)
        self.assertEqual(rec.status().pending_windows, 1)

        # Session expiry skips sweeps without API calls.
        rec.session_expired = True
        mono[0] = 1800.0
        self.assertFalse(rec._maybe_run_periodic_sweep())
        self.assertEqual(rec.status().sweep_runs, 0)

        # Transient scan failure does not increment sweep_runs and advances monotonic clock.
        class FailingScanRepo(FakeRepo):
            def get_historical_bars(self, *args, **kwargs):
                raise RuntimeError("DB down")

        rec_fail = NiftyHistoricalReconciler(
            FakeProvider(lambda *a: ()),
            connect=lambda: conn,
            repository_factory=lambda _c: FailingScanRepo(conn),
            sweep_interval_seconds=300.0,
            backoff_base_seconds=0.0,
            clock=lambda: t0,
            monotonic=lambda: mono[0], calendar=verified_test_calendar())
        mono[0] = 2200.0
        self.assertFalse(rec_fail._maybe_run_periodic_sweep())
        self.assertEqual(rec_fail.status().sweep_runs, 0)
        self.assertEqual(rec_fail.status().reconcile_errors, 1)
        self.assertFalse(rec_fail.status().reconcile_healthy)
        self.assertEqual(rec_fail._last_sweep_monotonic, 2200.0)

    def test_reconciler_and_collector_status_expose_historical_api_call_counters(self):
        from src.integrations.kite.historical import KiteMarketDataProvider
        from tests.test_kite_historical import SpyHistoricalClient

        t0 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            config = KiteAuthConfig(
                api_key=FAKE_API_KEY,
                api_secret=FAKE_API_SECRET,
                token_store_path=Path(tmp) / ".kite" / "session.json",
            )
            store = LocalTokenStore(config.token_store_path)
            store.save(
                KiteSession(
                    access_token=FAKE_ACCESS_TOKEN,
                    user_id="AB1234",
                    user_shortname="Test",
                    broker="ZERODHA",
                    created_at=datetime.now(timezone.utc),
                )
            )
            cache = KiteInstrumentCache(Path(tmp) / ".kite" / "instruments_nse.json")
            inst_svc = KiteInstrumentService(
                config,
                token_store=store,
                cache=cache,
                kite_factory=lambda _k: SpyRestClient(),
                clock=lambda: t0,
            )

            def handler(_token, _f, _t, interval):
                if interval == "minute":
                    return [
                        {
                            "date": t0,
                            "open": 24500.0,
                            "high": 24505.0,
                            "low": 24495.0,
                            "close": 24501.0,
                            "volume": 0,
                        }
                    ]
                return []

            provider = KiteMarketDataProvider(
                config,
                token_store=store,
                instrument_service=inst_svc,
                kite_factory=lambda k: SpyHistoricalClient(k, handler),
                min_request_interval=0.0,
                sleep=lambda _s: None,
            )
            conn = FakeDbConnection()
            reconciler = NiftyHistoricalReconciler(
                provider,
                connect=lambda: conn,
                repository_factory=lambda _c: FakeRepo(conn),
                timeframes=(TIMEFRAME_1M,),
                completion_grace_seconds=0.0,
                clock=lambda: t0 + timedelta(minutes=2), calendar=verified_test_calendar())
            st = reconciler.reconcile_once(
                start=t0,
                end=t0 + timedelta(minutes=1),
                now=t0 + timedelta(minutes=2),
            )
            self.assertEqual(st.historical_api_calls_total, 1)
            self.assertEqual(st.historical_api_calls_succeeded, 1)
            self.assertEqual(st.historical_api_calls_failed, 0)

            collector, _tickers = _make_collector(tmp, reconciler=reconciler, clock=lambda: t0)
            summary = collector.status_summary()
            self.assertEqual(summary["historical_api_calls_total"], 1)
            self.assertEqual(summary["historical_api_calls_succeeded"], 1)
            self.assertEqual(summary["historical_api_calls_failed"], 0)


class ObservabilityStageL463Tests(unittest.TestCase):
    def test_sweep_history_records_outcomes_skip_reasons_and_50_record_bound(self):
        t_open = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        now_ist = [datetime(2030, 1, 4, 11, 30, 5, tzinfo=IST)]
        mono = [1000.0]
        conn = FakeDbConnection()
        repo = FakeRepo(conn)
        rec = NiftyHistoricalReconciler(
            FakeProvider(lambda *a: ()),
            connect=lambda: conn,
            repository_factory=lambda _c: repo,
            sweep_interval_seconds=300.0,
            sweep_lookback_minutes=60,
            max_pending_windows=2,
            clock=lambda: now_ist[0],
            monotonic=lambda: mono[0], calendar=verified_test_calendar())
        # 1. Completed sweep (empty DB -> queues 1m and 5m windows).
        mono[0] += 400.0
        self.assertTrue(rec._maybe_run_periodic_sweep())
        self.assertEqual(rec.status().sweep_history[-1]["outcome"], "completed")
        self.assertEqual(rec.status().sweep_history[-1]["windows_queued"], 2)
        self.assertEqual(
            rec.status().sweep_history[-1]["window_start"],
            datetime(2030, 1, 4, 10, 30, 5, tzinfo=IST).isoformat(),
        )
        self.assertEqual(
            rec.status().sweep_history[-1]["window_end"],
            now_ist[0].isoformat(),
        )

        # 2. Capacity exhausted skip (queue already has 2 == max_pending_windows).
        mono[0] += 400.0
        self.assertFalse(rec._maybe_run_periodic_sweep())
        self.assertEqual(rec.status().sweep_history[-1]["outcome"], "skipped")
        self.assertEqual(rec.status().sweep_history[-1]["skip_reason"], "capacity_exhausted")
        self.assertEqual(rec.status().pending_windows, 2)

        # 3. Session expired skip.
        rec.session_expired = True
        mono[0] += 400.0
        self.assertFalse(rec._maybe_run_periodic_sweep())
        self.assertEqual(rec.status().sweep_history[-1]["skip_reason"], "session_expired")

        # 4. Caught-up sweep + market_closed + post_close_already_done + 50-record cap.
        rec2_bars = (
            [_bar(t_open + timedelta(minutes=i), timeframe=TIMEFRAME_1M) for i in range(375)]
            + [_bar(t_open + timedelta(minutes=i * 5), timeframe=TIMEFRAME_5M) for i in range(75)]
        )
        rec2 = NiftyHistoricalReconciler(
            FakeProvider(lambda *a: ()),
            connect=lambda: conn,
            repository_factory=lambda _c: FakeRepo(conn, initial_bars=rec2_bars),
            sweep_interval_seconds=300.0,
            clock=lambda: now_ist[0],
            monotonic=lambda: mono[0], calendar=verified_test_calendar())
        # Market closed (Saturday).
        now_ist[0] = datetime(2030, 1, 5, 11, 0, tzinfo=IST)
        mono[0] += 400.0
        rec2._maybe_run_periodic_sweep()
        self.assertEqual(rec2.status().sweep_history[-1]["skip_reason"], "market_closed")

        # Post-close final sweep (caught up) then post_close_already_done.
        now_ist[0] = datetime(2030, 1, 4, 15, 31, tzinfo=IST)
        mono[0] += 400.0
        rec2._maybe_run_periodic_sweep()
        self.assertEqual(rec2.status().sweep_history[-1]["outcome"], "caught_up")

        now_ist[0] = datetime(2030, 1, 4, 15, 34, tzinfo=IST)
        mono[0] += 400.0
        rec2._maybe_run_periodic_sweep()
        self.assertEqual(rec2.status().sweep_history[-1]["skip_reason"], "post_close_already_done")

        # Exceed 50 sweeps -> telemetry bounded at 50 records.
        now_ist[0] = datetime(2030, 1, 4, 12, 0, tzinfo=IST)
        for _ in range(55):
            mono[0] += 400.0
            rec2._maybe_run_periodic_sweep()
        self.assertEqual(len(rec2.status().sweep_history), 50)

        # 5. Failed sweep.
        class FailingRepo(FakeRepo):
            def get_historical_bars(self, *a, **k):
                raise RuntimeError("DB failure")

        rec_fail = NiftyHistoricalReconciler(
            FakeProvider(lambda *a: ()),
            connect=lambda: conn,
            repository_factory=lambda _c: FailingRepo(conn),
            sweep_interval_seconds=300.0,
            backoff_base_seconds=0.0,
            clock=lambda: now_ist[0],
            monotonic=lambda: mono[0], calendar=verified_test_calendar())
        mono[0] += 400.0
        self.assertFalse(rec_fail._maybe_run_periodic_sweep())
        self.assertEqual(rec_fail.status().sweep_history[-1]["outcome"], "failed")
        self.assertIn("DB failure", rec_fail.status().sweep_history[-1]["error"])

    def test_caught_up_status_all_conditions(self):
        t0 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        now = t0 + timedelta(minutes=2)
        conn = FakeDbConnection()
        repo = FakeRepo(conn)
        # Before any DB check -> caught_up must be False even though queue is empty.
        rec = NiftyHistoricalReconciler(
            FakeProvider(lambda *a: ()),
            connect=lambda: conn,
            repository_factory=lambda _c: repo,
            timeframes=(TIMEFRAME_1M,),
            completion_grace_seconds=0.0,
            clock=lambda: now, calendar=verified_test_calendar())
        self.assertFalse(rec.status().caught_up)

        # Partial response (missing 09:16) -> caught_up must be False.
        st_partial = rec.reconcile_once(start=t0, end=now, now=now)
        self.assertFalse(st_partial.caught_up)

        # Complete DB response -> caught_up becomes True.
        repo.bars[("NIFTY", "1m", t0)] = _bar(t0, timeframe=TIMEFRAME_1M)
        repo.bars[("NIFTY", "1m", t0 + timedelta(minutes=1))] = _bar(
            t0 + timedelta(minutes=1), timeframe=TIMEFRAME_1M
        )
        st_full = rec.reconcile_once(start=t0, end=now, now=now)
        self.assertTrue(st_full.caught_up)

        # Pending window -> False.
        # A closed, required range (09:15-09:16) so the pending work carries outstanding opens.
        rec.submit_window(TIMEFRAME_1M, t0, t0 + timedelta(minutes=1))
        self.assertFalse(rec.status().caught_up)
        with rec._lock:
            w = rec._next_window_locked()
            rec._in_flight_window = None
            rec._retry_windows.append(w)
        self.assertFalse(rec.status().caught_up)
        with rec._lock:
            rec._retry_windows.clear()
            for entry in rec._ledger.values():
                entry.exhausted = True
        self.assertFalse(rec.status().caught_up)
        with rec._lock:
            for entry in rec._ledger.values():
                entry.exhausted = False
            rec.session_expired = True
        self.assertFalse(rec.status().caught_up)

    def test_postgres_candle_outcome_counters_and_failure_rollback(self):
        conn = get_connection()
        conn.rollback()
        try:
            repo = PostgresMarketDataRepository(conn)
            repo.register_instrument(
                "NIFTY",
                exchange="NSE",
                instrument_type="INDEX",
                is_fno=False,
                is_active=True,
            )
            t0 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
            t1 = t0 + timedelta(minutes=1)
            t2 = t0 + timedelta(minutes=2)
            # Pre-seed t0 as kite_websocket, t1 as kite_historical, t2 missing.
            repo.save_bars(
                [
                    _bar(t0, timeframe=TIMEFRAME_1M, source=KITE_WEBSOCKET_SOURCE, close="24499.00"),
                    _bar(t1, timeframe=TIMEFRAME_1M, source=KITE_HISTORICAL_SOURCE, close="24501.00"),
                ]
            )
            # Concurrent WS overwrite attempt on t1 must be skipped cleanly.
            ws_attempt = repo.save_bars_with_outcomes(
                [_bar(t1, timeframe=TIMEFRAME_1M, source=KITE_WEBSOCKET_SOURCE, close="24496.00")]
            )
            self.assertEqual(ws_attempt, {"inserted": 0, "upgraded": 0, "skipped": 1})

            class NonClosingConn:
                def __init__(self, inner):
                    self._inner = inner

                def cursor(self):
                    return self._inner.cursor()

                def commit(self):
                    pass

                def rollback(self):
                    self._inner.rollback()

                def close(self):
                    pass

            rec = NiftyHistoricalReconciler(
                FakeProvider(
                    lambda _s, tf, *_a: (
                        (
                            _bar(t0, timeframe=TIMEFRAME_1M, close="24500.50"),
                            _bar(t1, timeframe=TIMEFRAME_1M, close="24501.00"),
                            _bar(t2, timeframe=TIMEFRAME_1M, close="24502.00"),
                        )
                        if tf == TIMEFRAME_1M
                        else ()
                    )
                ),
                connect=lambda: NonClosingConn(conn),
                timeframes=(TIMEFRAME_1M,),
                completion_grace_seconds=0.0,
                clock=lambda: t0 + timedelta(minutes=5), calendar=verified_test_calendar())
            rec.submit_window(TIMEFRAME_1M, t0, t0 + timedelta(minutes=3))
            ok, _ = rec.process_next_window(now=t0 + timedelta(minutes=5))
            self.assertTrue(ok)
            st = rec.status()
            self.assertEqual(st.bars_inserted_1m, 1)
            self.assertEqual(st.bars_upgraded_1m, 1)
            self.assertEqual(st.bars_skipped_1m, 1)
            self.assertEqual(st.bars_failed_1m, 0)
        finally:
            conn.rollback()
            conn.close()

        # Failed DB write + rollback increments bars_failed_1m.
        conn_fail = FakeDbConnection(fail_commit=True)
        rec_fail = NiftyHistoricalReconciler(
            FakeProvider(lambda *a: (_bar(t0, timeframe=TIMEFRAME_1M),)),
            connect=lambda: conn_fail,
            repository_factory=lambda c: FakeRepo(c),
            timeframes=(TIMEFRAME_1M,),
            completion_grace_seconds=0.0,
            clock=lambda: t0 + timedelta(minutes=5), calendar=verified_test_calendar())
        rec_fail.submit_window(TIMEFRAME_1M, t0, t0 + timedelta(minutes=1))
        ok_f, _ = rec_fail.process_next_window(now=t0 + timedelta(minutes=5))
        self.assertFalse(ok_f)
        self.assertEqual(conn_fail.rollbacks, 1)
        self.assertEqual(rec_fail.status().bars_failed_1m, 1)

    def test_api_calls_by_reason_attributes_startup_reconnect_and_sweep_including_failures(self):
        from kiteconnect.exceptions import DataException
        from src.integrations.kite.historical import KiteMarketDataProvider
        from tests.test_kite_historical import SpyHistoricalClient

        t0 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        call_seq = {"n": 0}

        def handler(_token, _f, _t, _interval):
            call_seq["n"] += 1
            if call_seq["n"] == 3:
                raise DataException("429 Too Many Requests", code=429)
            if call_seq["n"] == 5:
                raise DataException("Bad request", code=400)
            return [
                {
                    "date": _f,
                    "open": 24500.0,
                    "high": 24505.0,
                    "low": 24495.0,
                    "close": 24501.0,
                    "volume": 0,
                }
            ]

        with tempfile.TemporaryDirectory() as tmp:
            config = KiteAuthConfig(
                api_key=FAKE_API_KEY,
                api_secret=FAKE_API_SECRET,
                token_store_path=Path(tmp) / ".kite" / "session.json",
            )
            store = LocalTokenStore(config.token_store_path)
            store.save(
                KiteSession(
                    access_token=FAKE_ACCESS_TOKEN,
                    user_id="AB1234",
                    user_shortname="Test",
                    broker="ZERODHA",
                    created_at=datetime.now(timezone.utc),
                )
            )
            cache = KiteInstrumentCache(Path(tmp) / ".kite" / "instruments_nse.json")
            inst_svc = KiteInstrumentService(
                config,
                token_store=store,
                cache=cache,
                kite_factory=lambda _k: SpyRestClient(),
                clock=lambda: t0,
            )
            provider = KiteMarketDataProvider(
                config,
                token_store=store,
                instrument_service=inst_svc,
                kite_factory=lambda k: SpyHistoricalClient(k, handler),
                min_request_interval=0.0,
                max_retries=2,
                retry_backoff_seconds=0.0,
                sleep=lambda _s: None,
            )
            conn = FakeDbConnection()
            rec = NiftyHistoricalReconciler(
                provider,
                connect=lambda: conn,
                repository_factory=lambda _c: FakeRepo(conn),
                timeframes=(TIMEFRAME_1M,),
                completion_grace_seconds=0.0,
                clock=lambda: t0 + timedelta(minutes=10), calendar=verified_test_calendar())
            rec.submit_window(TIMEFRAME_1M, t0, t0 + timedelta(minutes=1), reason="startup")
            rec.submit_window(TIMEFRAME_1M, t0 + timedelta(minutes=1), t0 + timedelta(minutes=2), reason="reconnect")
            rec.submit_window(TIMEFRAME_1M, t0 + timedelta(minutes=2), t0 + timedelta(minutes=3), reason="sweep")
            rec.submit_window(TIMEFRAME_1M, t0 + timedelta(minutes=3), t0 + timedelta(minutes=4), reason="manual")

            rec.process_next_window(now=t0 + timedelta(minutes=10))
            rec.process_next_window(now=t0 + timedelta(minutes=10))
            rec.process_next_window(now=t0 + timedelta(minutes=10))
            ok_manual, _ = rec.process_next_window(now=t0 + timedelta(minutes=10))
            self.assertFalse(ok_manual)

            st = rec.status()
            self.assertEqual(
                st.api_calls_by_reason,
                {"startup": 1, "reconnect": 1, "sweep": 2, "manual": 1},
            )
            self.assertEqual(st.historical_api_calls_total, 5)
            self.assertEqual(st.historical_api_calls_succeeded, 3)
            self.assertEqual(st.historical_api_calls_failed, 2)

            collector, _tickers = _make_collector(tmp, reconciler=rec, clock=lambda: t0)
            self.assertEqual(
                collector.status_summary()["api_calls_by_reason"],
                {"startup": 1, "reconnect": 1, "sweep": 2, "manual": 1},
            )

    def test_postgres_caught_up_window_triggers_zero_historical_and_instrument_api_calls(self):
        from src.integrations.kite.historical import KiteMarketDataProvider
        from tests.test_kite_historical import SpyHistoricalClient

        t0 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        now = t0 + timedelta(minutes=5)
        mono = [1000.0]

        class NoCallSpyClient(SpyHistoricalClient):
            def instruments(self, exchange=None):
                raise AssertionError("instruments() must not be called when DB is caught up")

            def historical_data(self, *args, **kwargs):
                raise AssertionError("historical_data() must not be called when DB is caught up")

        conn = get_connection()
        conn.rollback()
        try:
            repo = PostgresMarketDataRepository(conn)
            repo.register_instrument(
                "NIFTY",
                exchange="NSE",
                instrument_type="INDEX",
                is_fno=False,
                is_active=True,
            )
            bars_1m = [_bar(t0 + timedelta(minutes=i), timeframe=TIMEFRAME_1M) for i in range(5)]
            bars_5m = [_bar(t0, timeframe=TIMEFRAME_5M)]
            repo.save_bars(bars_1m + bars_5m)

            class NonClosingConn:
                def __init__(self, inner):
                    self._inner = inner

                def cursor(self):
                    return self._inner.cursor()

                def commit(self):
                    pass

                def rollback(self):
                    self._inner.rollback()

                def close(self):
                    pass

            with tempfile.TemporaryDirectory() as tmp:
                config = KiteAuthConfig(
                    api_key=FAKE_API_KEY,
                    api_secret=FAKE_API_SECRET,
                    token_store_path=Path(tmp) / ".kite" / "session.json",
                )
                store = LocalTokenStore(config.token_store_path)
                store.save(
                    KiteSession(
                        access_token=FAKE_ACCESS_TOKEN,
                        user_id="AB1234",
                        user_shortname="Test",
                        broker="ZERODHA",
                        created_at=datetime.now(timezone.utc),
                    )
                )
                spy_holder = []

                def client_factory(k):
                    c = NoCallSpyClient(k, lambda *a: [])
                    spy_holder.append(c)
                    return c

                provider = KiteMarketDataProvider(
                    config,
                    token_store=store,
                    kite_factory=client_factory,
                    min_request_interval=0.0,
                    sleep=lambda _s: None,
                )
                rec = NiftyHistoricalReconciler(
                    provider,
                    connect=lambda: NonClosingConn(conn),
                    sweep_interval_seconds=300.0,
                    sweep_lookback_minutes=60,
                    completion_grace_seconds=0.0,
                    clock=lambda: now,
                    monotonic=lambda: mono[0], calendar=verified_test_calendar())
                st = rec.reconcile_once(start=t0, end=now, now=now)
                self.assertTrue(st.caught_up)
                self.assertEqual(provider.total_historical_calls, 0)

                mono[0] = 1400.0
                self.assertTrue(rec._maybe_run_periodic_sweep())
                st2 = rec.status()
                self.assertTrue(st2.caught_up)
                self.assertEqual(st2.sweep_history[-1]["outcome"], "caught_up")
                self.assertEqual(st2.sweep_history[-1]["windows_queued"], 0)
                self.assertEqual(provider.total_historical_calls, 0)
                self.assertEqual(spy_holder, [])
        finally:
            conn.rollback()
            conn.close()

    def test_cli_status_log_path_writes_jsonl_without_secrets_and_handles_io_errors(self):
        import json

        class StubCollector:
            def __init__(self, config, **kwargs):
                self.noreconnect_triggered = False
                self._stop_event = threading.Event()

            def start(self, threaded_ticker=True):
                pass

            def stop(self):
                pass

            def status_summary(self):
                return {
                    "symbol": "NIFTY",
                    "last_persistence_error": f"err {FAKE_API_SECRET} {FAKE_API_KEY}",
                    "caught_up": True,
                }

        cfg = KiteAuthConfig(api_key=FAKE_API_KEY, api_secret=FAKE_API_SECRET)
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "logs" / "status.jsonl"
            with (
                patch.object(collector_cli, "load_kite_config", return_value=cfg),
                patch.object(collector_cli, "NiftyLiveCollector", StubCollector),
            ):
                rc = collector_cli.main(
                    ["--max-runtime-seconds", "0", "--status-log-path", str(log_path)]
                )
                self.assertEqual(rc, 0)
                lines = log_path.read_text(encoding="utf-8").splitlines()
                self.assertEqual(len(lines), 1)
                record = json.loads(lines[0])
                self.assertEqual(record["event"], "final_status")
                self.assertNotIn(FAKE_API_SECRET, lines[0])
                self.assertNotIn(FAKE_API_KEY, lines[0])
                self.assertIn("[REDACTED]", record["status"]["last_persistence_error"])

                # Unwritable parent path must log warning without crashing collector.
                blocker = Path(tmp) / "not_a_dir"
                blocker.write_text("x", encoding="utf-8")
                rc_err = collector_cli.main(
                    ["--max-runtime-seconds", "0", "--status-log-path", str(blocker / "sub.jsonl")]
                )
                self.assertEqual(rc_err, 0)


if __name__ == "__main__":
    unittest.main()
