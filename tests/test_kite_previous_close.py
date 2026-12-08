"""Deterministic unit tests for Stage 3.3 official previous-close integration."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from kiteconnect.exceptions import NetworkException, TokenException

from src.agents.momentum.config import ScannerConfig
from src.agents.momentum.prepare import build_snapshot
from src.agents.momentum.universe import InstrumentRef
from src.desk_control.dataset import load_dataset_bundle
from src.integrations.kite import (
    KiteAuthConfig,
    KiteHistoricalError,
    KiteInstrumentCache,
    KiteInstrumentService,
    KiteMarketDataProvider,
    KiteSession,
    KiteSessionExpiredError,
    LocalTokenStore,
)
from src.market_data.models import MarketBar, NSE, TIMEFRAME_5M
from src.market_data.session import IST, session_bar_times
from src.orchestration import MemoryAgentRunAudit, TradeDeskOrchestrator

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
            "segment": "NSE",
        },
        {
            "instrument_token": 408065,
            "exchange": "NSE",
            "tradingsymbol": "INFY",
            "instrument_type": "EQ",
            "segment": "NSE",
        },
        {
            "instrument_token": 256265,
            "exchange": "NSE",
            "tradingsymbol": "NIFTY 50",
            "instrument_type": "EQ",
            "segment": "INDICES",
        },
    ]


class SpyDailyClient:
    def __init__(self, api_key, handler):
        self.api_key = api_key
        self._handler = handler
        self.calls = []
        self.access_token = None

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
        self.calls.append(("historical_data", instrument_token, from_date, to_date, interval))
        return self._handler(instrument_token, from_date, to_date, interval)

    def ohlc(self, *_args, **_kwargs):
        raise AssertionError("kite.ohlc() must never be called for historical previous-close")

    def __getattr__(self, name):
        raise AssertionError(f"Unexpected KiteConnect method called: {name}")


def _make_provider(tmp, handler, *, max_retries=2):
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
    spy = SpyDailyClient(FAKE_API_KEY, handler)
    now_ist = datetime(2026, 12, 4, 10, 0, tzinfo=IST)
    inst_svc = KiteInstrumentService(
        config,
        token_store=store,
        cache=cache,
        kite_factory=lambda k: spy,
        clock=lambda: now_ist,
    )
    provider = KiteMarketDataProvider(
        config,
        token_store=store,
        instrument_service=inst_svc,
        kite_factory=lambda k: spy,
        min_request_interval=0.0,
        max_retries=max_retries,
        retry_backoff_seconds=0.0,
        sleep=lambda _s: None,
    )
    return provider, spy


def _bars_for_day(symbol, day, close_price, *, end_clock=(15, 10)):
    bars = []
    for ts in session_bar_times(day):
        if (ts.hour, ts.minute) > end_clock:
            continue
        bars.append(
            MarketBar(
                symbol=symbol,
                exchange=NSE,
                timeframe=TIMEFRAME_5M,
                timestamp=ts,
                open=Decimal(close_price),
                high=Decimal(close_price) + Decimal("1"),
                low=Decimal(close_price) - Decimal("1"),
                close=Decimal(close_price),
                volume=1000,
                source="kite_historical",
                is_complete=True,
            )
        )
    return bars


class KiteDailyPreviousCloseTests(unittest.TestCase):
    def test_daily_close_retrieval_for_equities_and_nifty_across_weekend_and_holiday(self):
        # Monday 2026-12-07 10:00 IST -> previous trading day is Friday 2026-12-04 (skipping weekend).
        # Also include a future daily candle (2026-12-07) to verify no look-ahead bias!
        def handler(token, from_str, to_str, interval):
            self.assertEqual(interval, "day")
            # Request must end on 2026-12-06 (strictly before 2026-12-07)
            self.assertTrue(to_str.startswith("2026-12-06"))
            closes = {738561: 1341.6, 408065: 1171.3, 256265: 25698.9}
            return [
                {
                    "date": datetime(2026, 12, 3, 0, 0, tzinfo=IST),
                    "close": closes[token] - 10.0,
                },
                {
                    "date": datetime(2026, 12, 4, 0, 0, tzinfo=IST),
                    "close": closes[token],
                },
                {
                    # Future candle that must be ignored even if returned by API
                    "date": datetime(2026, 12, 7, 0, 0, tzinfo=IST),
                    "close": 99999.0,
                },
            ]

        as_of = datetime(2026, 12, 7, 10, 0, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            provider, spy = _make_provider(tmp, handler)
            rel_close, rel_day = provider.get_previous_close("RELIANCE", as_of)
            infy_close, infy_day = provider.get_previous_close("INFY", as_of)
            nifty_close, nifty_day = provider.get_previous_close("NIFTY", as_of)

        self.assertEqual(rel_close, Decimal("1341.6"))
        self.assertEqual(rel_day, date(2026, 12, 4))
        self.assertEqual(infy_close, Decimal("1171.3"))
        self.assertEqual(infy_day, date(2026, 12, 4))
        self.assertEqual(nifty_close, Decimal("25698.9"))
        self.assertEqual(nifty_day, date(2026, 12, 4))
        self.assertFalse(any(c[0] == "ohlc" for c in spy.calls))

    def test_missing_daily_close_fails_safely(self):
        def handler(_token, _f, _t, _i):
            return []

        as_of = datetime(2026, 12, 4, 10, 0, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy = _make_provider(tmp, handler)
            with self.assertRaises(KiteHistoricalError):
                provider.get_previous_close("RELIANCE", as_of)

    def test_invalid_daily_close_decimal_is_rejected(self):
        def handler(_token, _f, _t, _i):
            return [{"date": datetime(2026, 12, 3, 0, 0, tzinfo=IST), "close": -5.0}]

        as_of = datetime(2026, 12, 4, 10, 0, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy = _make_provider(tmp, handler)
            with self.assertRaises(KiteHistoricalError):
                provider.get_previous_close("RELIANCE", as_of)

    def test_error_redaction_and_retry_on_daily_endpoint(self):
        attempts = {"count": 0}

        def handler(_token, _f, _t, _i):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise NetworkException(f"429 rate limit secret={FAKE_API_SECRET}")
            return [{"date": datetime(2026, 12, 3, 0, 0, tzinfo=IST), "close": 1335.7}]

        as_of = datetime(2026, 12, 4, 10, 0, tzinfo=IST)
        with tempfile.TemporaryDirectory() as tmp:
            provider, _spy = _make_provider(tmp, handler, max_retries=2)
            close_price, session_day = provider.get_previous_close("RELIANCE", as_of)
            self.assertEqual(close_price, Decimal("1335.7"))
            self.assertEqual(session_day, date(2026, 12, 3))
            self.assertEqual(provider.last_retries, 1)

        def token_handler(_token, _f, _t, _i):
            raise TokenException(f"expired token={FAKE_ACCESS_TOKEN}")

        with tempfile.TemporaryDirectory() as tmp2:
            provider2, _spy2 = _make_provider(tmp2, token_handler, max_retries=2)
            with self.assertRaises(KiteSessionExpiredError) as ctx:
                provider2.get_previous_close("RELIANCE", as_of)
            self.assertNotIn(FAKE_ACCESS_TOKEN, str(ctx.exception))


class FallbackPrecedenceAndAgentTests(unittest.TestCase):
    def test_1525_candle_remains_preferred_over_fallback(self):
        day_prev = date(2026, 12, 3)
        day_scan = date(2026, 12, 4)
        bars = _bars_for_day("RELIANCE", day_prev, "1337.90", end_clock=(15, 25))
        bars += _bars_for_day("RELIANCE", day_scan, "1345.00", end_clock=(9, 55))
        by_instant = {bar.timestamp.astimezone(timezone.utc): bar for bar in bars}

        snapshot = build_snapshot(
            "RELIANCE",
            by_instant,
            datetime(2026, 12, 4, 10, 0, tzinfo=IST),
            ScannerConfig(),
            previous_closes={"RELIANCE": (Decimal("1335.70"), day_prev)},
        )
        # Primary 15:25 candle (1337.90) MUST win over fallback (1335.70)
        self.assertEqual(snapshot.previous_close, Decimal("1337.90"))

    def test_daily_fallback_used_when_1525_absent_and_calculates_relative_strength(self):
        day_prev = date(2026, 12, 3)
        day_scan = date(2026, 12, 4)
        # Equities end at 15:10 (NSE CAS); NIFTY also missing 15:25 here to test benchmark fallback
        rel_bars = _bars_for_day("RELIANCE", day_prev, "1337.90", end_clock=(15, 10))
        rel_bars += _bars_for_day("RELIANCE", day_scan, "1362.414", end_clock=(9, 55))  # +2.00% over 1335.70
        infy_bars = _bars_for_day("INFY", day_prev, "1153.00", end_clock=(15, 10))
        infy_bars += _bars_for_day("INFY", day_scan, "1140.282", end_clock=(9, 55))  # -1.00% over 1151.80
        nifty_bars = _bars_for_day("NIFTY", day_prev, "25640.00", end_clock=(15, 10))
        nifty_bars += _bars_for_day("NIFTY", day_scan, "25904.985", end_clock=(9, 55))  # +1.00% over 25648.50

        instruments = (
            InstrumentRef("RELIANCE", is_fno=True, is_active=True),
            InstrumentRef("INFY", is_fno=True, is_active=True),
        )
        previous_closes = {
            "RELIANCE": (Decimal("1335.70"), day_prev),
            "INFY": (Decimal("1151.80"), day_prev),
            "NIFTY": (Decimal("25648.50"), day_prev),
        }
        orchestrator = TradeDeskOrchestrator(audit=MemoryAgentRunAudit())
        report = orchestrator.run(
            instruments,
            tuple(rel_bars + infy_bars),
            datetime(2026, 12, 4, 10, 0, tzinfo=IST),
            tuple(nifty_bars),
            previous_closes=previous_closes,
        )

        self.assertEqual(report.status, "COMPLETED")
        self.assertEqual(report.sentiment.benchmark.previous_close_change.quantize(Decimal("0.01")), Decimal("1.00"))
        self.assertEqual(report.sentiment.breadth.counted, 2)
        self.assertEqual(report.long_watchlist[0].symbol, "RELIANCE")
        self.assertEqual(report.long_watchlist[0].relative_strength.quantize(Decimal("0.01")), Decimal("1.00"))
        self.assertEqual(report.short_watchlist[0].symbol, "INFY")
        self.assertEqual(report.short_watchlist[0].relative_strength.quantize(Decimal("0.01")), Decimal("-2.00"))

    def test_future_fallback_date_is_rejected_and_synthetic_unchanged(self):
        day_scan = date(2026, 12, 4)
        bars = _bars_for_day("RELIANCE", day_scan, "1345.00", end_clock=(9, 55))
        by_instant = {bar.timestamp.astimezone(timezone.utc): bar for bar in bars}

        snapshot = build_snapshot(
            "RELIANCE",
            by_instant,
            datetime(2026, 12, 4, 10, 0, tzinfo=IST),
            ScannerConfig(),
            previous_closes={"RELIANCE": (Decimal("1335.70"), day_scan)},
        )
        self.assertIsNone(snapshot.previous_close)

        # Synthetic dataset leaves previous_closes as None
        _inst, _bars, _bench, prev = load_dataset_bundle(
            "SYNTHETIC",
            "SYNTH_IMPULSE_UP,SYNTH_NORMAL",
            datetime(2026, 12, 4, 10, 0, tzinfo=IST),
            benchmark="SYNTH_NORMAL",
        )
        self.assertIsNone(prev)
