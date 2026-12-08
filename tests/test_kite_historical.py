"""Deterministic unit tests for Stage 2 Kite historical 5-minute provider."""

import ast
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from kiteconnect.exceptions import DataException, NetworkException, TokenException

from src.agents.momentum.universe import InstrumentRef
from src.desk_control.dataset import _kite_historical, load_dataset
from src.desk_control.errors import RunRequestError
from src.integrations.kite import (
    KITE_HISTORICAL_SOURCE,
    KiteAuthConfig,
    KiteHistoricalError,
    KiteInstrumentCache,
    KiteInstrumentService,
    KiteMappingError,
    KiteMarketDataProvider,
    KiteNetworkError,
    KiteSession,
    KiteSessionExpiredError,
    LocalTokenStore,
)
from src.market_data.models import VOLUME_AVAILABLE, VOLUME_UNAVAILABLE
from src.market_data.provider import MarketDataProvider
from src.market_data.session import (
    IST,
    TIMEFRAME_1M,
    TIMEFRAME_5M,
    find_session_coverage,
    session_bar_times,
)
from src.market_data.validation import confirmed_bars, validate_bars

FAKE_API_KEY = "test_key_1234"
FAKE_API_SECRET = "test_secret_5678"
FAKE_ACCESS_TOKEN = "test_access_token_999"


def master_rows():
    return [
        {
            "instrument_token": 738561,
            "exchange": "NSE",
            "tradingsymbol": "RELIANCE",
            "instrument_type": "EQ",
        },
        {
            "instrument_token": 2953217,
            "exchange": "NSE",
            "tradingsymbol": "TCS",
            "instrument_type": "EQ",
        },
        {
            "instrument_token": 256265,
            "exchange": "NSE",
            "tradingsymbol": "NIFTY 50",
            "instrument_type": "EQ",
            "segment": "INDICES",
        },
    ]


class SpyHistoricalClient:
    def __init__(self, api_key, handler):
        self.api_key = api_key
        self._handler = handler
        self.access_token = None
        self.calls = []

    def set_access_token(self, access_token):
        self.access_token = access_token

    def instruments(self, exchange=None):
        self.calls.append(("instruments", exchange))
        return master_rows()

    def historical_data(
        self,
        instrument_token,
        from_date,
        to_date,
        interval,
        continuous=False,
        oi=False,
    ):
        self.calls.append(
            ("historical_data", instrument_token, from_date, to_date, interval)
        )
        return self._handler(instrument_token, from_date, to_date, interval)

    def __getattr__(self, name):
        raise AssertionError(f"Unexpected KiteConnect method called: {name}")


class KiteMarketDataProviderTests(unittest.TestCase):
    def _make_provider(self, tmp, handler, *, max_retries=2):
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
        spy = SpyHistoricalClient(FAKE_API_KEY, handler)
        now_ist = datetime(2026, 12, 4, 10, 0, tzinfo=IST)
        inst_service = KiteInstrumentService(
            config,
            token_store=store,
            cache=cache,
            kite_factory=lambda k: spy,
            clock=lambda: now_ist,
        )
        sleeps = []
        clock_ticks = [0.0]

        def fake_monotonic():
            clock_ticks[0] += 0.5
            return clock_ticks[0]

        provider = KiteMarketDataProvider(
            config,
            token_store=store,
            instrument_service=inst_service,
            kite_factory=lambda k: spy,
            min_request_interval=0.0,
            max_retries=max_retries,
            retry_backoff_seconds=0.1,
            monotonic=fake_monotonic,
            sleep=sleeps.append,
        )
        return provider, spy, sleeps

    def test_implements_market_data_provider_protocol(self):
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy, _sleeps = self._make_provider(tmp, lambda *a: [])
            self.assertIsInstance(provider, MarketDataProvider)
            self.assertEqual(provider.name, KITE_HISTORICAL_SOURCE)

    def test_decimal_conversion_ist_and_incomplete_candle_flag(self):
        # 2026-12-04 is a Friday. At reference_time 09:27 IST:
        # 09:15 (ends 09:20) -> complete
        # 09:20 (ends 09:25) -> complete
        # 09:25 (ends 09:30) -> incomplete (forming)
        # 09:10 (pre-market) -> filtered out
        def handler(token, _f, _t, _i):
            return [
                {
                    "date": datetime(2026, 12, 4, 9, 10, tzinfo=IST),
                    "open": 100.0,
                    "high": 101.0,
                    "low": 99.0,
                    "close": 100.5,
                    "volume": 100,
                },
                {
                    "date": datetime(2026, 12, 4, 9, 15, tzinfo=IST),
                    "open": 2500.25,
                    "high": 2510.5,
                    "low": 2498.0,
                    "close": 2508.75,
                    "volume": 12000,
                },
                {
                    "date": datetime(2026, 12, 4, 9, 20, tzinfo=IST),
                    "open": 2508.75,
                    "high": 2515.0,
                    "low": 2505.0,
                    "close": 2512.1,
                    "volume": 9500,
                },
                {
                    "date": datetime(2026, 12, 4, 9, 25, tzinfo=IST),
                    "open": 2512.1,
                    "high": 2514.0,
                    "low": 2511.0,
                    "close": 2513.0,
                    "volume": 1200,
                },
            ]

        start = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        end = datetime(2026, 12, 4, 9, 27, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy, _sleeps = self._make_provider(tmp, handler)
            bars = provider.get_historical_bars("RELIANCE", "5m", start, end)

        self.assertEqual(len(bars), 3)
        self.assertIsInstance(bars[0].open, Decimal)
        self.assertEqual(bars[0].close, Decimal("2508.75"))
        self.assertEqual(bars[0].timestamp.tzinfo, IST)
        self.assertTrue(bars[0].is_complete)
        self.assertTrue(bars[1].is_complete)
        self.assertFalse(bars[2].is_complete)
        self.assertEqual(len(confirmed_bars(bars)), 2)
        self.assertTrue(validate_bars(bars).is_valid)

    def test_120_day_window_chunks_at_60_days_and_deduplicates(self):
        duplicate_ts = datetime(2026, 10, 5, 9, 15, tzinfo=IST)

        def handler(_token, _f, _t, _i):
            return [
                {
                    "date": duplicate_ts,
                    "open": 100.0,
                    "high": 101.0,
                    "low": 99.0,
                    "close": 100.5,
                    "volume": 500,
                }
            ]

        end = datetime(2026, 12, 4, 10, 0, tzinfo=IST)
        start = end - timedelta(days=120)
        with tempfile.TemporaryDirectory() as tmp:
            provider, spy, _sleeps = self._make_provider(tmp, handler)
            bars = provider.get_historical_bars("RELIANCE", "5m", start, end)

        hist_calls = [c for c in spy.calls if c[0] == "historical_data"]
        self.assertEqual(len(hist_calls), 2)
        self.assertEqual(provider.last_api_calls, 2)
        self.assertEqual(len(bars), 1)

    def test_rate_limit_retries_then_succeeds_and_records_metrics(self):
        attempts = {"count": 0}

        def handler(_token, _f, _t, _i):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise NetworkException("429 Too many requests")
            return [
                {
                    "date": datetime(2026, 12, 4, 9, 15, tzinfo=IST),
                    "open": 100.0,
                    "high": 101.0,
                    "low": 99.0,
                    "close": 100.5,
                    "volume": 500,
                }
            ]

        start = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        end = datetime(2026, 12, 4, 10, 0, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy, sleeps = self._make_provider(tmp, handler, max_retries=2)
            bars = provider.get_historical_bars("RELIANCE", "5m", start, end)

        self.assertEqual(len(bars), 1)
        self.assertEqual(provider.last_api_calls, 2)
        self.assertEqual(provider.last_retries, 1)
        self.assertEqual(sleeps, [0.1])

    def test_rate_limit_exhaustion_fails_entire_run(self):
        def handler(_token, _f, _t, _i):
            raise NetworkException(f"429 rate limit secret={FAKE_API_SECRET}")

        start = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        end = datetime(2026, 12, 4, 10, 0, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy, _sleeps = self._make_provider(tmp, handler, max_retries=1)
            with self.assertRaises(KiteNetworkError) as ctx:
                provider.get_historical_bars("RELIANCE", "5m", start, end)
            self.assertNotIn(FAKE_API_SECRET, str(ctx.exception))

    def test_token_exception_is_never_retried_and_fails_run(self):
        calls = {"count": 0}

        def handler(_token, _f, _t, _i):
            calls["count"] += 1
            raise TokenException(f"expired {FAKE_ACCESS_TOKEN}")

        start = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        end = datetime(2026, 12, 4, 10, 0, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy, _sleeps = self._make_provider(tmp, handler, max_retries=2)
            with self.assertRaises(KiteSessionExpiredError) as ctx:
                provider.get_historical_bars("RELIANCE", "5m", start, end)
            self.assertEqual(calls["count"], 1)
            self.assertNotIn(FAKE_ACCESS_TOKEN, str(ctx.exception))

    def test_universe_benchmark_failure_fails_entire_run(self):
        def handler(token, _f, _t, _i):
            if token == 256265:  # NIFTY 50
                raise DataException("benchmark unavailable")
            return []

        start = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        end = datetime(2026, 12, 4, 10, 0, tzinfo=IST)
        instruments = (InstrumentRef("RELIANCE", is_fno=True, is_active=True),)
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy, _sleeps = self._make_provider(tmp, handler)
            with self.assertRaises(KiteHistoricalError):
                provider.fetch_universe_bars(instruments, start, end)

    def test_universe_individual_equity_failure_is_recorded_and_excluded(self):
        def handler(token, _f, _t, interval):
            if token == 2953217:  # TCS
                raise DataException(f"bad symbol data token={FAKE_ACCESS_TOKEN}")
            if interval == "day":
                return [
                    {
                        "date": datetime(2026, 12, 3, 0, 0, tzinfo=IST),
                        "open": 99.0,
                        "high": 102.0,
                        "low": 98.0,
                        "close": 100.0,
                        "volume": 5000,
                    }
                ]
            return [
                {
                    "date": datetime(2026, 12, 4, 9, 15, tzinfo=IST),
                    "open": 100.0,
                    "high": 101.0,
                    "low": 99.0,
                    "close": 100.5,
                    "volume": 500,
                }
            ]

        start = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        end = datetime(2026, 12, 4, 10, 0, tzinfo=IST)
        instruments = (
            InstrumentRef("RELIANCE", is_fno=True, is_active=True),
            InstrumentRef("TCS", is_fno=True, is_active=True),
        )
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy, _sleeps = self._make_provider(tmp, handler)
            result = provider.fetch_universe_bars(instruments, start, end)

        self.assertEqual(len(result.benchmark_bars), 1)
        self.assertEqual(len(result.bars), 1)
        self.assertEqual(result.bars[0].symbol, "RELIANCE")
        self.assertEqual(len(result.failed_symbols), 1)
        self.assertEqual(result.failed_symbols[0].symbol, "TCS")
        self.assertEqual(result.failed_symbols[0].error_category, "KiteHistoricalError")
        self.assertNotIn(FAKE_ACCESS_TOKEN, result.failed_symbols[0].reason)
        self.assertEqual(result.api_calls, 4)  # NIFTY (5m+day) + RELIANCE (5m+day)

    def test_universe_missing_mapping_fails_fast(self):
        start = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        end = datetime(2026, 12, 4, 10, 0, tzinfo=IST)
        instruments = (InstrumentRef("UNKNOWN_STOCK", is_fno=True, is_active=True),)
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy, _sleeps = self._make_provider(tmp, lambda *a: [])
            with self.assertRaises(KiteMappingError):
                provider.fetch_universe_bars(instruments, start, end)

    def test_empty_holiday_response_returns_empty_tuple(self):
        start = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        end = datetime(2026, 12, 4, 10, 0, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy, _sleeps = self._make_provider(tmp, lambda *a: [])
            bars = provider.get_historical_bars("RELIANCE", "5m", start, end)
        self.assertEqual(bars, ())

    def test_dataset_loader_supports_kite_db_and_csv_manifest_under_historical_origin(self):
        def handler(_token, _f, _t, interval):
            if interval == "day":
                return [
                    {
                        "date": datetime(2026, 12, 3, 0, 0, tzinfo=IST),
                        "open": 99.0,
                        "high": 102.0,
                        "low": 98.0,
                        "close": 100.0,
                        "volume": 5000,
                    }
                ]
            return [
                {
                    "date": datetime(2026, 12, 4, 9, 15, tzinfo=IST),
                    "open": 100.0,
                    "high": 101.0,
                    "low": 99.0,
                    "close": 100.5,
                    "volume": 500,
                }
            ]

        as_of = datetime(2026, 12, 4, 10, 0, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy, _sleeps = self._make_provider(tmp, handler)
            manifest = Path(tmp) / "instruments.csv"
            manifest.write_text(
                "symbol,exchange,instrument_type,is_fno,is_active\n"
                "RELIANCE,NSE,EQUITY,true,true\n",
                encoding="utf-8",
            )
            instruments, bars, bench, prev_closes = _kite_historical(
                str(manifest),
                as_of,
                "NIFTY",
                provider=provider,
            )
            self.assertEqual(len(instruments), 1)
            self.assertEqual(instruments[0].symbol, "RELIANCE")
            self.assertEqual(len(bars), 1)
            self.assertEqual(len(bench), 1)
            self.assertIn("RELIANCE", prev_closes)
            self.assertIn("NIFTY", prev_closes)

            # Empty specifier rejected cleanly via load_dataset
            with self.assertRaises(RunRequestError):
                load_dataset("HISTORICAL", "kite:", as_of)

            # DB universe loader path
            class FakeRepo:
                def __init__(self, _conn):
                    pass

                def list_active_nse_fno_instruments(self):
                    return (InstrumentRef("RELIANCE", is_fno=True, is_active=True),)

            class FakeConn:
                def close(self):
                    pass

            with patch("src.database.bars.PostgresMarketDataRepository", FakeRepo):
                inst2, bars2, bench2, prev2 = _kite_historical(
                    "db",
                    as_of,
                    None,
                    provider=provider,
                    connect=FakeConn,
                )
            self.assertEqual(inst2[0].symbol, "RELIANCE")
            self.assertEqual(len(bars2), 1)
            self.assertEqual(len(bench2), 1)
            self.assertIn("RELIANCE", prev2)

    def test_no_websocket_or_order_calls_in_historical_module(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "src"
            / "integrations"
            / "kite"
            / "historical.py"
        )
        forbidden = {
            "KiteTicker",
            "place_order",
            "modify_order",
            "cancel_order",
            "exit_order",
        }
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                self.assertNotIn(node.attr, forbidden)
            elif isinstance(node, ast.Name):
                self.assertNotIn(node.id, forbidden)

    def test_1m_historical_parsing_and_nifty_index_unavailable_volume(self):
        def handler(token, _f, _t, interval):
            self.assertEqual(interval, "minute")
            if token == 256265:
                return [
                    {
                        "date": datetime(2026, 12, 4, 9, 15, tzinfo=IST),
                        "open": 24500.0,
                        "high": 24505.0,
                        "low": 24498.0,
                        "close": 24502.5,
                        "volume": 0,
                    },
                    {
                        "date": datetime(2026, 12, 4, 9, 16, tzinfo=IST),
                        "open": 24502.5,
                        "high": 24506.0,
                        "low": 24501.0,
                        "close": 24504.0,
                        "volume": 0,
                    },
                    # Out-of-session 15:30 1m open must be excluded.
                    {
                        "date": datetime(2026, 12, 4, 15, 30, tzinfo=IST),
                        "open": 24510.0,
                        "high": 24511.0,
                        "low": 24509.0,
                        "close": 24510.0,
                        "volume": 0,
                    },
                ]
            return [
                {
                    "date": datetime(2026, 12, 4, 9, 15, tzinfo=IST),
                    "open": 1300.0,
                    "high": 1302.0,
                    "low": 1299.0,
                    "close": 1301.0,
                    "volume": 12345,
                }
            ]

        start = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        end = datetime(2026, 12, 4, 9, 20, tzinfo=IST)
        ref = datetime(2026, 12, 4, 9, 16, 30, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy, _sleeps = self._make_provider(tmp, handler)
            nifty_bars = provider.get_historical_bars(
                "NIFTY", "1m", start, end, reference_time=ref
            )
            eq_bars = provider.get_historical_bars(
                "RELIANCE", "1m", start, end, reference_time=ref
            )

        self.assertEqual(len(nifty_bars), 2)
        self.assertEqual(nifty_bars[0].timeframe, TIMEFRAME_1M)
        self.assertEqual(nifty_bars[0].source, KITE_HISTORICAL_SOURCE)
        self.assertEqual(nifty_bars[0].volume, 0)
        self.assertEqual(nifty_bars[0].volume_status, VOLUME_UNAVAILABLE)
        self.assertTrue(nifty_bars[0].is_complete)
        self.assertFalse(nifty_bars[1].is_complete)
        self.assertEqual(len(confirmed_bars(nifty_bars)), 1)

        self.assertEqual(len(eq_bars), 1)
        self.assertEqual(eq_bars[0].volume, 12345)
        self.assertEqual(eq_bars[0].volume_status, VOLUME_AVAILABLE)

    def test_1m_and_5m_session_boundaries_and_holiday_weekend_exclusions(self):
        trading_day = datetime(2026, 12, 4, 9, 15, tzinfo=IST).date()  # Friday
        saturday = datetime(2026, 12, 5, 9, 15, tzinfo=IST).date()
        times_1m = session_bar_times(trading_day, timeframe=TIMEFRAME_1M)
        times_5m = session_bar_times(trading_day, timeframe=TIMEFRAME_5M)

        self.assertEqual(len(times_1m), 375)
        self.assertEqual(times_1m[0], datetime(2026, 12, 4, 9, 15, tzinfo=IST))
        self.assertEqual(times_1m[-1], datetime(2026, 12, 4, 15, 29, tzinfo=IST))
        self.assertEqual(len(times_5m), 75)
        self.assertEqual(times_5m[0], datetime(2026, 12, 4, 9, 15, tzinfo=IST))
        self.assertEqual(times_5m[-1], datetime(2026, 12, 4, 15, 25, tzinfo=IST))
        self.assertEqual(session_bar_times(saturday, timeframe=TIMEFRAME_1M), ())

        # Coverage across Fri + Sat + Mon (Mon marked holiday) checks 1m gaps on Fri only.
        start = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        end = datetime(2026, 12, 7, 15, 30, tzinfo=IST)
        mon_holiday = datetime(2026, 12, 7, 9, 15, tzinfo=IST).date()
        from src.market_data.models import MarketBar

        bars = [
            MarketBar(
                symbol="NIFTY",
                exchange="NSE",
                timeframe=TIMEFRAME_1M,
                timestamp=ts,
                open=Decimal("24500"),
                high=Decimal("24505"),
                low=Decimal("24495"),
                close=Decimal("24501"),
                volume=0,
                source=KITE_HISTORICAL_SOURCE,
                is_complete=True,
                volume_status=VOLUME_UNAVAILABLE,
            )
            for ts in times_1m
            if ts != datetime(2026, 12, 4, 9, 20, tzinfo=IST)
        ]
        cov = find_session_coverage(
            bars, start, end, holidays={mon_holiday}, timeframe=TIMEFRAME_1M
        )
        self.assertEqual(cov.missing_intervals, (datetime(2026, 12, 4, 9, 20, tzinfo=IST),))
        self.assertEqual(cov.empty_sessions, ())

    def test_1m_validation_rejects_bad_alignment_ohlc_duplicates_and_malformed_ts(self):
        from src.market_data.models import MarketBar

        bad_1m = MarketBar(
            symbol="NIFTY",
            exchange="NSE",
            timeframe=TIMEFRAME_1M,
            timestamp=datetime(2026, 12, 4, 15, 30, tzinfo=IST),
            open=Decimal("24500"),
            high=Decimal("24505"),
            low=Decimal("24495"),
            close=Decimal("24501"),
            volume=0,
            source=KITE_HISTORICAL_SOURCE,
            is_complete=True,
            volume_status=VOLUME_UNAVAILABLE,
        )
        t1 = datetime(2026, 12, 4, 9, 16, tzinfo=IST)
        t0 = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        b_t1 = MarketBar(
            symbol="NIFTY",
            exchange="NSE",
            timeframe=TIMEFRAME_1M,
            timestamp=t1,
            open=Decimal("24500"),
            high=Decimal("24499"),  # high < open
            low=Decimal("24495"),
            close=Decimal("24500"),
            volume=0,
            source=KITE_HISTORICAL_SOURCE,
            is_complete=True,
            volume_status=VOLUME_UNAVAILABLE,
        )
        b_t0 = MarketBar(
            symbol="NIFTY",
            exchange="NSE",
            timeframe=TIMEFRAME_1M,
            timestamp=t0,
            open=Decimal("24500"),
            high=Decimal("24505"),
            low=Decimal("24495"),
            close=Decimal("24501"),
            volume=0,
            source=KITE_HISTORICAL_SOURCE,
            is_complete=True,
            volume_status=VOLUME_UNAVAILABLE,
        )
        res = validate_bars((bad_1m, b_t1, b_t0, b_t0), timeframe=TIMEFRAME_1M)
        codes = {issue.code for issue in res.issues}
        self.assertIn("not_regular_1m_bar", codes)
        self.assertIn("high_below_open_or_close", codes)
        self.assertIn("unordered_bars", codes)
        self.assertIn("duplicate_bar", codes)

        start = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        end = datetime(2026, 12, 4, 9, 20, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy, _sleeps = self._make_provider(
                tmp,
                lambda *a: [{"date": "not-a-timestamp", "open": 1, "high": 2, "low": 1, "close": 1, "volume": 0}],
            )
            with self.assertRaises(KiteHistoricalError):
                provider.get_historical_bars("NIFTY", "1m", start, end)

    def test_1m_rate_limit_throttle_and_retry_behaviour(self):
        attempts = {"count": 0}

        def handler(_token, _f, _t, interval):
            self.assertEqual(interval, "minute")
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise DataException("429 Too Many Requests", code=429)
            return [
                {
                    "date": datetime(2026, 12, 4, 9, 15, tzinfo=IST),
                    "open": 24500.0,
                    "high": 24505.0,
                    "low": 24498.0,
                    "close": 24502.5,
                    "volume": 0,
                }
            ]

        start = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        end = datetime(2026, 12, 4, 9, 16, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy, sleeps = self._make_provider(tmp, handler, max_retries=2)
            bars = provider.get_historical_bars("NIFTY", "1m", start, end)
        self.assertEqual(len(bars), 1)
        self.assertEqual(provider.last_retries, 1)
        self.assertGreaterEqual(len(sleeps), 1)

    def test_historical_call_counters_track_success_failure_retries_and_exclude_instruments(self):
        mode = {"behavior": "ok"}

        def handler(_token, _f, _t, _interval):
            b = mode["behavior"]
            if b == "ok":
                return [
                    {
                        "date": datetime(2026, 12, 4, 9, 15, tzinfo=IST),
                        "open": 24500.0,
                        "high": 24505.0,
                        "low": 24498.0,
                        "close": 24502.5,
                        "volume": 0,
                    }
                ]
            if b == "retry_then_ok":
                mode["behavior"] = "ok"
                raise DataException("429 Too Many Requests", code=429)
            raise TokenException("expired")

        start = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        end = datetime(2026, 12, 4, 9, 16, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            provider, spy, _sleeps = self._make_provider(tmp, handler, max_retries=2)

            # Instrument catalog lookup alone must NOT increment historical counters.
            provider.instrument_service.get_catalog((), benchmark_symbol="NIFTY")
            self.assertEqual(provider.total_historical_calls, 0)
            self.assertEqual(provider.succeeded_historical_calls, 0)
            self.assertEqual(provider.failed_historical_calls, 0)

            # 1 successful call -> total=1, succeeded=1, failed=0.
            provider.get_historical_bars("NIFTY", "1m", start, end)
            self.assertEqual(provider.total_historical_calls, 1)
            self.assertEqual(provider.succeeded_historical_calls, 1)
            self.assertEqual(provider.failed_historical_calls, 0)

            # 1 failed retry + 1 retry success -> total=3, succeeded=2, failed=1.
            mode["behavior"] = "retry_then_ok"
            provider.get_historical_bars("NIFTY", "1m", start, end)
            self.assertEqual(provider.total_historical_calls, 3)
            self.assertEqual(provider.succeeded_historical_calls, 2)
            self.assertEqual(provider.failed_historical_calls, 1)

            # 1 terminal failure -> total=4, succeeded=2, failed=2.
            mode["behavior"] = "token_error"
            with self.assertRaises(KiteSessionExpiredError):
                provider.get_historical_bars("NIFTY", "1m", start, end)
            self.assertEqual(provider.total_historical_calls, 4)
            self.assertEqual(provider.succeeded_historical_calls, 2)
            self.assertEqual(provider.failed_historical_calls, 2)
            self.assertTrue(any(c[0] == "instruments" for c in spy.calls))
