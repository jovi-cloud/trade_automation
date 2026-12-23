"""Canonical instrument identity tests for L10.4 (approved 2026-12-10).

Canonical key NIFTY on exchange NSE; display NSE:NIFTY 50.

DB-free tests run without PostgreSQL. The final class reads stored 1m NIFTY
bars in a read-only transaction and never writes.
"""

import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal

from src.backtest.costs import PointCostModel
from src.database.bars import PostgresMarketDataRepository
from src.database.connection import get_connection
from src.market_data.models import MarketBar, VOLUME_UNAVAILABLE
from src.market_data.session import IST
from src.paper_trading import InvalidPaperSignalError, PaperSignal, simulate_paper_session, simulate_paper_trade
from src.paper_trading.instrument import (
    CANONICAL_EXCHANGE,
    CANONICAL_SYMBOL,
    DISPLAY_SYMBOL,
    KITE_TRADINGSYMBOL,
    is_canonical,
    require_canonical,
    to_display,
)
from src.paper_trading.models import DIRECTION_LONG, SYMBOL_NIFTY_50

D = Decimal
ZERO_COST = PointCostModel()


def _bar(symbol, exchange, when, o=100, h=101, l=99, c=100, *, source="kite_historical", status=VOLUME_UNAVAILABLE):
    return MarketBar(
        symbol=symbol, exchange=exchange, timeframe="1m", timestamp=when,
        open=D(str(o)), high=D(str(h)), low=D(str(l)), close=D(str(c)),
        volume=0, source=source, is_complete=True, volume_status=status,
    )


class CanonicalMappingTests(unittest.TestCase):
    def test_approved_constants(self):
        self.assertEqual(CANONICAL_SYMBOL, "NIFTY")
        self.assertEqual(CANONICAL_EXCHANGE, "NSE")
        self.assertEqual(DISPLAY_SYMBOL, "NSE:NIFTY 50")
        self.assertEqual(KITE_TRADINGSYMBOL, "NIFTY 50")
        self.assertEqual(SYMBOL_NIFTY_50, "NIFTY")

    def test_canonical_identity_accepted_with_whitespace_and_case(self):
        self.assertTrue(is_canonical("NIFTY", "NSE"))
        self.assertTrue(is_canonical(" nifty ", "nse"))
        require_canonical("NIFTY", "NSE")  # must not raise

    def test_display_form_and_other_names_are_refused(self):
        for symbol in ("NSE:NIFTY 50", "NIFTY 50", "NIFTY50", "NIFTY500", "BANKNIFTY", "", None, 5):
            with self.subTest(symbol=symbol):
                self.assertFalse(is_canonical(symbol, "NSE"))
                with self.assertRaises(InvalidPaperSignalError):
                    require_canonical(symbol, "NSE")

    def test_wrong_exchange_is_refused(self):
        self.assertFalse(is_canonical("NIFTY", "BSE"))
        self.assertFalse(is_canonical("NIFTY", ""))
        with self.assertRaises(InvalidPaperSignalError):
            require_canonical("NIFTY", "BSE")

    def test_display_is_produced_only_for_canonical_key(self):
        self.assertEqual(to_display(), "NSE:NIFTY 50")
        with self.assertRaises(InvalidPaperSignalError):
            to_display("NSE:NIFTY 50")

    def test_constants_agree_with_kite_catalog_alias(self):
        # Test-only import: the paper package itself must not import src.integrations.
        from src.integrations.kite.instruments import BENCHMARK_ALIASES

        exchange, tradingsymbol, _segment_type, _segment = BENCHMARK_ALIASES[CANONICAL_SYMBOL]
        self.assertEqual(exchange, CANONICAL_EXCHANGE)
        self.assertEqual(tradingsymbol, KITE_TRADINGSYMBOL)


class EngineIdentityTests(unittest.TestCase):
    def setUp(self):
        self.session = date(2026, 12, 7)
        self.t0 = datetime(2026, 12, 7, 9, 15, tzinfo=IST)

    def _signal(self):
        return PaperSignal("id-1", self.session, DIRECTION_LONG, self.t0, D("5"), D("5"))

    def test_stored_shaped_nifty_bars_are_accepted(self):
        # Same shape as rows read back from market_bars: NIFTY / NSE / kite_historical / UNAVAILABLE.
        bars = [
            _bar("NIFTY", "NSE", self.t0),
            _bar("NIFTY", "NSE", self.t0 + timedelta(minutes=1), 100, 106, 100, 105),
        ]
        result, reason = simulate_paper_trade(self._signal(), bars, ZERO_COST)
        self.assertIsNone(reason)
        self.assertEqual(result.symbol, "NIFTY")
        self.assertEqual(result.gross_points, D("5"))

    def test_display_symbol_bars_are_refused_by_single_trade_simulator(self):
        bars = [_bar("NSE:NIFTY 50", "NSE", self.t0)]
        with self.assertRaises(InvalidPaperSignalError):
            simulate_paper_trade(self._signal(), bars, ZERO_COST)

    def test_other_instrument_bars_are_refused_by_session_simulator(self):
        bars = [_bar("NIFTY", "BSE", self.t0)]
        with self.assertRaises(InvalidPaperSignalError):
            simulate_paper_session(session_date=self.session, signals=[], bars_1m=bars, cost_model=ZERO_COST)

    def test_result_symbol_defaults_to_canonical_key(self):
        bars = [_bar("NIFTY", "NSE", self.t0), _bar("NIFTY", "NSE", self.t0 + timedelta(minutes=1), 100, 106, 100, 105)]
        result, _ = simulate_paper_trade(self._signal(), bars, ZERO_COST)
        self.assertEqual(result.symbol, "NIFTY")
        self.assertNotIn("NSE:NIFTY 50", result.symbol)


def _find_full_session(conn):
    """Most recent day before the 2026-08-03 zero-range anomaly with a full 1m session."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT (bar_time AT TIME ZONE 'Asia/Kolkata')::date AS d, count(*)
            FROM market_bars
            WHERE symbol = 'NIFTY' AND timeframe = '1m'
              AND bar_time < TIMESTAMPTZ '2026-08-03 00:00:00+05:30'
            GROUP BY d
            HAVING count(*) >= 370
            ORDER BY d DESC
            LIMIT 1
            """
        )
        row = cur.fetchone()
    return row[0] if row else None


class StoredNiftyObservationTests(unittest.TestCase):
    """Read-only: confirms the paper engine recognises the NIFTY bars already in market_bars."""

    def test_stored_nifty_session_is_recognised_and_simulated(self):
        conn = get_connection()
        try:
            conn.read_only = True
            session_day = _find_full_session(conn)
            self.assertIsNotNone(session_day, "no full stored NIFTY 1m session found")

            start = datetime(session_day.year, session_day.month, session_day.day, 9, 15, tzinfo=IST)
            end = datetime(session_day.year, session_day.month, session_day.day, 15, 30, tzinfo=IST)
            bars = list(PostgresMarketDataRepository(conn).get_historical_bars("NIFTY", "1m", start, end))

            self.assertGreaterEqual(len(bars), 370)
            self.assertTrue(all(b.symbol == "NIFTY" and b.exchange == "NSE" for b in bars))
            self.assertTrue(all(b.is_complete for b in bars))

            entry_bar = next(b for b in bars if b.timestamp.astimezone(IST).time().hour == 9
                             and b.timestamp.astimezone(IST).time().minute == 20)
            # Huge stop and target: no exit inside the session, so the entry is the only thing tested.
            signal = PaperSignal("stored-1", session_day, DIRECTION_LONG,
                                 entry_bar.timestamp, D("1000"), D("1000"))
            results, rejections = simulate_paper_session(
                session_date=session_day, signals=[signal], bars_1m=bars, cost_model=ZERO_COST
            )
            self.assertEqual(rejections, [])
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0].symbol, "NIFTY")
            # Next-bar execution: entry fills at the 09:20 bar's open, with zero slippage.
            self.assertEqual(results[0].entry_price, entry_bar.open)
        finally:
            conn.rollback()
            conn.close()


if __name__ == "__main__":
    unittest.main()
