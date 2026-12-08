"""Mocked unit tests for Stage L3 NIFTY-only Kite WebSocket collector."""

import ast
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import threading
import unittest

from src.integrations.kite import (
    KiteAuthConfig,
    KiteAuthError,
    KiteInstrumentCache,
    KiteInstrumentService,
    KiteSession,
    KiteSessionExpiredError,
    LocalTokenStore,
    NiftyLiveCollector,
    TIMEFRAME_1M,
    TIMEFRAME_5M,
)
from src.market_data.session import IST

FAKE_API_KEY = "test_key_1234"
FAKE_API_SECRET = "test_secret_5678"
FAKE_ACCESS_TOKEN = "test_access_token_999"


class SpyTicker:
    MODE_LTP = "ltp"
    MODE_QUOTE = "quote"
    MODE_FULL = "full"

    def __init__(self, api_key, access_token):
        self.api_key = api_key
        self.access_token = access_token
        self.subscribed = []
        self.modes = []
        self.connect_calls = []
        self.closed = False
        self.stopped = False
        self.shutdown_sequence = []
        self.websocket_thread = None
        self.on_connect = None
        self.on_ticks = None
        self.on_close = None
        self.on_error = None
        self.on_reconnect = None
        self.on_noreconnect = None

    def subscribe(self, tokens):
        self.subscribed.append(list(tokens))

    def set_mode(self, mode, tokens):
        self.modes.append((mode, list(tokens)))

    def connect(self, threaded=False):
        self.connect_calls.append(threaded)
        if self.on_connect is not None:
            self.on_connect(self, {"status": "connected"})

    def close(self, code=None, reason=None):
        self.closed = True
        self.shutdown_sequence.append(("close", code, reason))
        if self.on_close is not None:
            self.on_close(self, code or 1000, reason or "Normal shutdown")

    def stop(self):
        self.stopped = True
        self.shutdown_sequence.append(("stop",))

    def __getattr__(self, name):
        raise AssertionError(f"Unexpected KiteTicker method called: {name}")


class SpyRestClient:
    def set_access_token(self, _token):
        pass

    def instruments(self, _exchange=None):
        return [
            {
                "instrument_token": 256265,
                "exchange": "NSE",
                "tradingsymbol": "NIFTY 50",
                "instrument_type": "EQ",
                "segment": "INDICES",
            },
            {
                "instrument_token": 738561,
                "exchange": "NSE",
                "tradingsymbol": "RELIANCE",
                "instrument_type": "EQ",
                "segment": "NSE",
            },
        ]


def _setup_collector(
    tmp,
    *,
    with_session=True,
    max_queue_size=100,
    clock=None,
    statuses=None,
    completed_sink=None,
):
    config = KiteAuthConfig(
        api_key=FAKE_API_KEY,
        api_secret=FAKE_API_SECRET,
        token_store_path=Path(tmp) / ".kite" / "session.json",
    )
    store = LocalTokenStore(config.token_store_path)
    if with_session:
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
    created_tickers = []

    def ticker_factory(api_key, access_token):
        t = SpyTicker(api_key, access_token)
        created_tickers.append(t)
        return t

    collector = NiftyLiveCollector(
        config,
        token_store=store,
        instrument_service=inst_svc,
        ticker_factory=ticker_factory,
        max_queue_size=max_queue_size,
        poll_interval_seconds=0.05,
        on_completed_candle=completed_sink.append if completed_sink is not None else None,
        on_status=statuses.append if statuses is not None else None,
        clock=clock or (lambda: now_ist),
    )
    return collector, created_tickers


class NiftyLiveCollectorTests(unittest.TestCase):
    def test_missing_session_raises_session_expired_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            collector, _tickers = _setup_collector(tmp, with_session=False)
            with self.assertRaises(KiteSessionExpiredError):
                collector.start()

    def test_subscribes_exclusively_to_nifty_in_mode_full_and_builds_1m_5m_candles(self):
        current = [datetime(2026, 12, 4, 9, 15, 10, tzinfo=IST)]
        statuses = []
        completed = []
        with tempfile.TemporaryDirectory() as tmp:
            collector, tickers = _setup_collector(
                tmp,
                clock=lambda: current[0],
                statuses=statuses,
                completed_sink=completed,
            )
            collector.start(threaded_ticker=True)
            ticker = tickers[0]

            # Exactly one subscription: NIFTY 50 token 256265 in MODE_FULL
            self.assertEqual(ticker.api_key, FAKE_API_KEY)
            self.assertEqual(ticker.access_token, FAKE_ACCESS_TOKEN)
            self.assertEqual(ticker.subscribed, [[256265]])
            self.assertEqual(ticker.modes, [("full", [256265])])
            self.assertEqual(ticker.connect_calls, [True])

            # Emit ticks for 09:15, 09:16, and 09:20 (also inject an unsubscribed token 738561 to verify filtering)
            ticker.on_ticks(
                ticker,
                [
                    {
                        "tradable": True,
                        "mode": "full",
                        "instrument_token": 738561,
                        "last_price": 1340.0,
                        "exchange_timestamp": datetime(2026, 12, 4, 9, 15, 10, tzinfo=IST),
                    },
                    {
                        "tradable": False,
                        "mode": "full",
                        "instrument_token": 256265,
                        "last_price": 25700.0,
                        "exchange_timestamp": datetime(2026, 12, 4, 9, 15, 10, tzinfo=IST),
                    },
                    {
                        "tradable": False,
                        "mode": "full",
                        "instrument_token": 256265,
                        "last_price": 25715.5,
                        "exchange_timestamp": datetime(2026, 12, 4, 9, 16, 5, tzinfo=IST),
                    },
                ],
            )
            current[0] = datetime(2026, 12, 4, 9, 20, 1, tzinfo=IST)
            ticker.on_ticks(
                ticker,
                [
                    {
                        "tradable": False,
                        "mode": "full",
                        "instrument_token": 256265,
                        "last_price": 25720.0,
                        "exchange_timestamp": current[0],
                    }
                ],
            )
            collector.process_pending(now=current[0])

            latest = collector.market_state.get("NIFTY")
            self.assertIsNotNone(latest)
            self.assertEqual(latest.last_price, Decimal("25720.0"))
            self.assertIsNone(latest.volume_traded)

            bars_1m = collector.candle_builder.completed_candles(TIMEFRAME_1M, "NIFTY")
            bars_5m = collector.candle_builder.completed_candles(TIMEFRAME_5M, "NIFTY")
            self.assertEqual(len(bars_1m), 2)
            self.assertEqual(len(bars_5m), 1)
            self.assertEqual(len(completed), 3)

            collector.stop()
            self.assertTrue(ticker.closed)
            self.assertTrue(ticker.stopped)
            self.assertEqual(
                [step[0] for step in ticker.shutdown_sequence],
                ["close", "stop"],
            )

            summary = collector.status_summary()
            self.assertFalse(summary["connected"])
            self.assertEqual(summary["disconnect_count"], 0)
            self.assertTrue(summary["shutdown_clean"])
            self.assertEqual(summary["alive_threads"], [])
            self.assertEqual(
                summary["latest_1m_timestamp"],
                datetime(2026, 12, 4, 9, 16, 0, tzinfo=IST).isoformat(),
            )
            self.assertEqual(
                summary["latest_5m_timestamp"],
                datetime(2026, 12, 4, 9, 15, 0, tzinfo=IST).isoformat(),
            )
            self.assertFalse(collector.monitor.snapshot().interrupted_during_session)

            # Twisted reactor cannot be restarted on the same collector instance
            with self.assertRaises(KiteAuthError):
                collector.start()

            # Secrets never appear in status messages or summary
            all_text = "\n".join(statuses) + str(collector.status_summary())
            self.assertNotIn(FAKE_ACCESS_TOKEN, all_text)
            self.assertNotIn(FAKE_API_SECRET, all_text)

    def test_disconnect_reconnect_and_secret_redaction(self):
        statuses = []
        with tempfile.TemporaryDirectory() as tmp:
            collector, tickers = _setup_collector(tmp, statuses=statuses)
            collector.start()
            ticker = tickers[0]

            ticker.on_error(ticker, 1006, f"auth error access_token={FAKE_ACCESS_TOKEN}")
            ticker.on_close(ticker, 1006, f"lost secret={FAKE_API_SECRET}")
            ticker.on_reconnect(ticker, 2)
            self.assertEqual(collector.reconnect_attempts, 2)

            snap = collector.monitor.snapshot()
            self.assertFalse(snap.connected)
            self.assertEqual(snap.disconnect_count, 1)
            self.assertNotIn(FAKE_API_SECRET, snap.last_error)
            self.assertNotIn(FAKE_ACCESS_TOKEN, "\n".join(statuses))
            self.assertNotIn(FAKE_API_SECRET, "\n".join(statuses))

            ticker.on_noreconnect(ticker)
            self.assertTrue(collector.noreconnect_triggered)
            collector.stop()

    def test_status_summary_reports_issue_counts_and_unclean_thread_join(self):
        with tempfile.TemporaryDirectory() as tmp:
            collector, tickers = _setup_collector(tmp)
            collector.start()
            ticker = tickers[0]

            t0 = datetime(2026, 12, 4, 9, 15, 10, tzinfo=IST)
            # Duplicate tick triggers duplicate_tick in issue_counts
            pkt = {
                "tradable": False,
                "mode": "full",
                "instrument_token": 256265,
                "last_price": 25700.0,
                "exchange_timestamp": t0,
            }
            ticker.on_ticks(ticker, [pkt, pkt])
            collector.process_pending(now=t0 + timedelta(seconds=1))
            summary = collector.status_summary()
            self.assertEqual(summary["issue_counts"].get("duplicate_tick"), 1)

            # Late tick after 1m bucket is finalized records late_tick in issue_counts
            t_55 = datetime(2026, 12, 4, 9, 15, 55, tzinfo=IST)
            ticker.on_ticks(
                ticker,
                [
                    {
                        "tradable": False,
                        "mode": "full",
                        "instrument_token": 256265,
                        "last_price": 25705.0,
                        "exchange_timestamp": t_55,
                    }
                ],
            )
            collector.process_pending(now=datetime(2026, 12, 4, 9, 16, 2, tzinfo=IST))
            self.assertEqual(collector.status_summary()["completed_1m"], 1)
            ticker.on_ticks(
                ticker,
                [
                    {
                        "tradable": False,
                        "mode": "full",
                        "instrument_token": 256265,
                        "last_price": 25706.0,
                        "exchange_timestamp": datetime(2026, 12, 4, 9, 15, 59, tzinfo=IST),
                    }
                ],
            )
            collector.process_pending(now=datetime(2026, 12, 4, 9, 16, 3, tzinfo=IST))
            late_summary = collector.status_summary()
            self.assertEqual(late_summary["completed_1m"], 1)
            self.assertEqual(late_summary["issue_counts"].get("late_tick"), 1)
            self.assertEqual(late_summary["late_ticks"], 1)
            self.assertEqual(late_summary["late_ticks_by_timeframe"], {"1m": 1, "5m": 0})

            # Now finalize 5m at 09:20:02 and send ONE tick late for BOTH 1m (09:19) and 5m (09:15)
            ticker.on_ticks(
                ticker,
                [
                    {
                        "tradable": False,
                        "mode": "full",
                        "instrument_token": 256265,
                        "last_price": 25710.0,
                        "exchange_timestamp": datetime(2026, 12, 4, 9, 19, 50, tzinfo=IST),
                    }
                ],
            )
            collector.process_pending(now=datetime(2026, 12, 4, 9, 20, 2, tzinfo=IST))
            before_rejected = collector.status_summary()["rejected_ticks"]
            before_late_issue = collector.status_summary()["issue_counts"].get("late_tick", 0)

            ticker.on_ticks(
                ticker,
                [
                    {
                        "tradable": False,
                        "mode": "full",
                        "instrument_token": 256265,
                        "last_price": 25712.0,
                        "exchange_timestamp": datetime(2026, 12, 4, 9, 19, 58, tzinfo=IST),
                    }
                ],
            )
            collector.process_pending(now=datetime(2026, 12, 4, 9, 20, 3, tzinfo=IST))
            both_late = collector.status_summary()
            self.assertEqual(both_late["rejected_ticks"], before_rejected + 1)
            self.assertEqual(both_late["issue_counts"]["late_tick"], before_late_issue + 1)
            self.assertEqual(both_late["late_ticks"], 2)
            self.assertEqual(both_late["late_ticks_by_timeframe"], {"1m": 2, "5m": 1})

            # Simulate an unjoined websocket_thread that stays alive past join timeout
            release = threading.Event()
            stuck = threading.Thread(
                target=lambda: release.wait(timeout=2),
                name="stuck-ws-thread",
                daemon=True,
            )
            stuck.start()
            ticker.websocket_thread = stuck
            collector.join_timeout_seconds = 0.05
            collector.close_timeout_seconds = 0.05
            try:
                collector.stop()
                final = collector.status_summary()
                self.assertFalse(final["shutdown_clean"])
                self.assertIn("stuck-ws-thread", final["alive_threads"])
                self.assertFalse(final["connected"])
            finally:
                release.set()
                stuck.join(timeout=1)

    def test_bounded_queue_drops_excess_ticks_without_blocking(self):
        with tempfile.TemporaryDirectory() as tmp:
            collector, tickers = _setup_collector(tmp, max_queue_size=2)
            # Wire callbacks without starting worker thread so queue fills deterministically
            collector.nifty_instrument = collector._resolve_nifty()
            ticker = SpyTicker(FAKE_API_KEY, FAKE_ACCESS_TOKEN)
            collector._wire_callbacks(ticker)

            t0 = datetime(2026, 12, 4, 9, 15, 0, tzinfo=IST)
            ticks = [
                {
                    "tradable": False,
                    "mode": "full",
                    "instrument_token": 256265,
                    "last_price": 25700.0 + i,
                    "exchange_timestamp": t0 + timedelta(seconds=i),
                }
                for i in range(5)
            ]
            ticker.on_ticks(ticker, ticks)
            self.assertEqual(collector.dropped_ticks, 3)
            self.assertEqual(collector.process_pending(now=t0 + timedelta(seconds=5)), 2)

    def test_no_order_endpoints_or_db_writes_in_l3_modules(self):
        kite_dir = Path(__file__).resolve().parents[1] / "src" / "integrations" / "kite"
        forbidden = {
            "place_order",
            "modify_order",
            "cancel_order",
            "exit_order",
            "psycopg",
            "PostgresMarketDataRepository",
        }
        for fname in ("live_feed.py", "collector_cli.py"):
            path = kite_dir / fname
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute):
                    self.assertNotIn(node.attr, forbidden)
                elif isinstance(node, ast.Name):
                    self.assertNotIn(node.id, forbidden)
