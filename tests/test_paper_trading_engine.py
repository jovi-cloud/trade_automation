"""DB-free tests for L10.4 NIFTY index-point shadow paper trading."""

import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal

from src.backtest.costs import PointCostModel
from src.market_data.models import MarketBar, VOLUME_UNAVAILABLE
from src.market_data.session import IST
from src.paper_trading import (
    InvalidPaperSignalError,
    PaperSignal,
    PaperTradeResult,
    build_points_report,
    format_points_report,
    simulate_paper_session,
    simulate_paper_trade,
)
from src.paper_trading.models import (
    DIRECTION_LONG,
    DIRECTION_SHORT,
    EXIT_DATA_END,
    EXIT_EOD,
    EXIT_GAP_STOP,
    EXIT_STOP,
    EXIT_TARGET,
    REJECT_AFTER_EOD_CUTOFF,
    REJECT_ENTRY_OPEN_BEYOND_STOP,
    REJECT_MAX_TRADES_PER_DAY,
    REJECT_NO_ENTRY_BAR,
    REJECT_POSITION_OPEN,
)

SESSION = date(2026, 12, 7)
ZERO_COST = PointCostModel()
D = Decimal


def ist(hour, minute):
    return datetime(SESSION.year, SESSION.month, SESSION.day, hour, minute, tzinfo=IST)


def bar(hour, minute, o, h, l, c):
    return MarketBar(
        symbol="NIFTY",
        exchange="NSE",
        timeframe="1m",
        timestamp=ist(hour, minute),
        open=D(str(o)),
        high=D(str(h)),
        low=D(str(l)),
        close=D(str(c)),
        volume=0,
        source="historical_csv",
        is_complete=True,
        volume_status=VOLUME_UNAVAILABLE,
    )


def signal(sig_id, hour, minute, direction, stop, target):
    return PaperSignal(
        signal_id=sig_id,
        session_date=SESSION,
        direction=direction,
        signal_time=ist(hour, minute),
        stop_distance_points=D(str(stop)),
        target_distance_points=D(str(target)),
    )


def flat_day(price=100, until=(15, 10)):
    """1m bars from 09:15 through the cutoff, all flat at price."""
    bars = []
    t = ist(9, 15)
    end = ist(*until)
    while t <= end:
        bars.append(
            MarketBar(
                symbol="NIFTY", exchange="NSE", timeframe="1m", timestamp=t,
                open=D(str(price)), high=D(str(price)), low=D(str(price)), close=D(str(price)),
                volume=0, source="historical_csv", is_complete=True,
                volume_status=VOLUME_UNAVAILABLE,
            )
        )
        t += timedelta(minutes=1)
    return bars


class SingleTradeTests(unittest.TestCase):
    def test_long_target_hit_gives_positive_points(self):
        bars = [bar(9, 15, 100, 101, 99, 100), bar(9, 16, 100, 121, 100, 120)]
        result, reason = simulate_paper_trade(signal("s1", 9, 15, DIRECTION_LONG, 10, 20), bars, ZERO_COST)
        self.assertIsNone(reason)
        self.assertEqual(result.exit_reason, EXIT_TARGET)
        self.assertEqual(result.exit_price, D("120"))
        self.assertEqual(result.gross_points, D("20"))
        self.assertEqual(result.net_points, D("20"))

    def test_short_stop_hit_gives_negative_points(self):
        bars = [bar(9, 15, 100, 100, 99, 100), bar(9, 16, 100, 106, 99, 105)]
        result, _ = simulate_paper_trade(signal("s2", 9, 15, DIRECTION_SHORT, 5, 20), bars, ZERO_COST)
        self.assertEqual(result.exit_reason, EXIT_STOP)
        self.assertEqual(result.exit_price, D("105"))
        self.assertEqual(result.gross_points, D("-5"))

    def test_same_bar_stop_and_target_resolves_stop_first(self):
        bars = [bar(9, 15, 100, 100, 100, 100), bar(9, 16, 100, 125, 85, 100)]
        result, _ = simulate_paper_trade(signal("s3", 9, 15, DIRECTION_LONG, 10, 20), bars, ZERO_COST)
        self.assertEqual(result.exit_reason, EXIT_STOP)
        self.assertTrue(result.same_bar_conflict)
        self.assertEqual(result.gross_points, D("-10"))

    def test_gap_through_stop_fills_at_open(self):
        bars = [bar(9, 15, 100, 100, 100, 100), bar(9, 16, 90, 91, 89, 90)]
        result, _ = simulate_paper_trade(signal("s4", 9, 15, DIRECTION_LONG, 5, 20), bars, ZERO_COST)
        self.assertEqual(result.exit_reason, EXIT_GAP_STOP)
        self.assertEqual(result.exit_price, D("90"))
        self.assertEqual(result.gross_points, D("-10"))

    def test_costs_and_slippage_are_applied_once(self):
        cost = PointCostModel(cost_per_side=D("1"), slippage_per_side=D("1"))
        bars = [bar(9, 15, 100, 100, 100, 100), bar(9, 16, 100, 112, 100, 112)]
        result, _ = simulate_paper_trade(signal("s5", 9, 15, DIRECTION_LONG, 10, 10), bars, cost)
        self.assertEqual(result.entry_price, D("101"))
        self.assertEqual(result.target_price, D("111"))
        self.assertEqual(result.exit_price, D("110"))
        self.assertEqual(result.gross_points, D("9"))
        self.assertEqual(result.cost_points, D("2"))
        self.assertEqual(result.net_points, D("7"))

    def test_open_trade_exits_at_eod_cutoff_bar_open(self):
        bars = flat_day(100)
        result, _ = simulate_paper_trade(signal("s6", 9, 15, DIRECTION_LONG, 50, 50), bars, ZERO_COST)
        self.assertEqual(result.exit_reason, EXIT_EOD)
        self.assertEqual(result.exit_time, ist(15, 10))

    def test_data_ending_before_exit_closes_at_last_close(self):
        bars = [bar(9, 15, 100, 100, 100, 100), bar(9, 16, 100, 101, 99, 103)]
        result, _ = simulate_paper_trade(signal("s7", 9, 15, DIRECTION_LONG, 50, 50), bars, ZERO_COST)
        self.assertEqual(result.exit_reason, EXIT_DATA_END)
        self.assertEqual(result.exit_price, D("103"))

    def test_signal_with_no_later_bar_is_rejected(self):
        bars = [bar(9, 15, 100, 100, 100, 100)]
        result, reason = simulate_paper_trade(signal("s8", 16, 0, DIRECTION_LONG, 5, 5), bars, ZERO_COST)
        self.assertIsNone(result)
        self.assertEqual(reason, REJECT_NO_ENTRY_BAR)

    def test_signal_at_or_after_cutoff_is_rejected(self):
        bars = flat_day(100)
        result, reason = simulate_paper_trade(signal("s9", 15, 10, DIRECTION_LONG, 5, 5), bars, ZERO_COST)
        self.assertIsNone(result)
        self.assertEqual(reason, REJECT_AFTER_EOD_CUTOFF)

    def test_entry_bar_already_beyond_stop_is_rejected(self):
        # Stops sit relative to the fill, so this only happens when slippage exceeds the stop distance:
        # open 100 + slippage 5 = fill 105; stop 105 - 3 = 102; open 100 <= 102 -> reject.
        bars = [bar(9, 15, 100, 101, 99, 100)]
        slip_cost = PointCostModel(slippage_per_side=D("5"))
        result, reason = simulate_paper_trade(signal("s10", 9, 15, DIRECTION_LONG, 3, 5), bars, slip_cost)
        self.assertIsNone(result)
        self.assertEqual(reason, REJECT_ENTRY_OPEN_BEYOND_STOP)


class SessionTests(unittest.TestCase):
    def test_max_three_trades_per_day_is_enforced(self):
        # Flat 100 bars with a 1 point target: each entry hits target on its own bar.
        bars = [bar(9, m, 100, 101, 99, 100) for m in range(15, 60)]
        signals = [
            signal("a", 9, 15, DIRECTION_LONG, 5, 1),
            signal("b", 9, 20, DIRECTION_LONG, 5, 1),
            signal("c", 9, 25, DIRECTION_LONG, 5, 1),
            signal("d", 9, 30, DIRECTION_LONG, 5, 1),
        ]
        results, rejections = simulate_paper_session(
            session_date=SESSION, signals=signals, bars_1m=bars, cost_model=ZERO_COST
        )
        self.assertEqual(len(results), 3)
        self.assertEqual([r.signal_id for r in rejections], ["d"])
        self.assertEqual(rejections[0].reason, REJECT_MAX_TRADES_PER_DAY)

    def test_only_one_position_open_at_a_time(self):
        bars = flat_day(100)
        signals = [
            signal("first", 9, 15, DIRECTION_LONG, 50, 50),  # runs to EOD
            signal("second", 10, 0, DIRECTION_SHORT, 5, 5),  # arrives while first is open
        ]
        results, rejections = simulate_paper_session(
            session_date=SESSION, signals=signals, bars_1m=bars, cost_model=ZERO_COST
        )
        self.assertEqual([r.signal_id for r in results], ["first"])
        self.assertEqual(rejections[0].reason, REJECT_POSITION_OPEN)

    def test_unsorted_bars_are_refused(self):
        bars = [bar(9, 16, 100, 100, 100, 100), bar(9, 15, 100, 100, 100, 100)]
        with self.assertRaises(InvalidPaperSignalError):
            simulate_paper_session(session_date=SESSION, signals=[], bars_1m=bars, cost_model=ZERO_COST)


class SignalValidationTests(unittest.TestCase):
    def test_rejects_naive_signal_time(self):
        with self.assertRaises(InvalidPaperSignalError):
            PaperSignal("x", SESSION, DIRECTION_LONG, datetime(2026, 12, 7, 9, 15), D("5"), D("5"))

    def test_rejects_unknown_direction(self):
        with self.assertRaises(InvalidPaperSignalError):
            PaperSignal("x", SESSION, "BUY", ist(9, 15), D("5"), D("5"))

    def test_rejects_non_positive_distance(self):
        with self.assertRaises(InvalidPaperSignalError):
            PaperSignal("x", SESSION, DIRECTION_LONG, ist(9, 15), D("0"), D("5"))


def _result(sig_id, net, minute):
    entry = ist(9, 15) + timedelta(minutes=minute)
    return PaperTradeResult(
        signal_id=sig_id, session_date=SESSION, direction=DIRECTION_LONG,
        signal_time=entry, entry_time=entry, entry_price=D("100"),
        stop_price=D("95"), target_price=D("110"), exit_time=entry,
        exit_price=D("100") + D(str(net)), exit_reason=EXIT_TARGET,
        gross_points=D(str(net)), cost_points=D("0"), net_points=D(str(net)),
        same_bar_conflict=False,
    )


class ReporterTests(unittest.TestCase):
    def test_summary_numbers_in_points(self):
        results = [_result("a", 10, 0), _result("b", -4, 5), _result("c", 6, 10), _result("d", -8, 15)]
        report = build_points_report(results, session_date=SESSION)
        self.assertEqual(report.trades, 4)
        self.assertEqual(report.wins, 2)
        self.assertEqual(report.losses, 2)
        self.assertEqual(report.net_points, D("4"))
        self.assertEqual(report.win_rate, D("0.5"))
        self.assertEqual(report.expectancy_net_points, D("1"))
        # Equity path 10, 6, 12, 4: largest peak-to-trough fall is 12 -> 4 = 8.
        self.assertEqual(report.max_drawdown_points, D("8"))

    def test_empty_report_has_no_rates(self):
        report = build_points_report([])
        self.assertEqual(report.trades, 0)
        self.assertIsNone(report.win_rate)
        self.assertIsNone(report.expectancy_net_points)

    def test_text_report_is_labelled_as_points(self):
        text = format_points_report(build_points_report([_result("a", 10, 0)], session_date=SESSION))
        self.assertIn("INDEX_POINTS", text)
        self.assertIn("not rupees", text)
        self.assertNotIn("₹", text)


if __name__ == "__main__":
    unittest.main()


class VerificationDefectTests(unittest.TestCase):
    """Regression tests added during L10.4 verification."""

    def test_signal_stamped_at_prior_exit_bar_is_blocked(self):
        # Trade A stops out inside the 10:00 bar. Trade B is stamped 10:00 and must not
        # enter at that bar's open, because the stop was not yet known at that time.
        bars = flat_day(100)
        index = next(i for i, b in enumerate(bars) if _ist_time(b) == ist(10, 0))
        bars[index] = bar(10, 0, 100, 100, 90, 100)
        signals = [
            signal("A", 9, 15, DIRECTION_LONG, 5, 50),
            signal("B", 10, 0, DIRECTION_LONG, 5, 5),
        ]
        results, rejections = simulate_paper_session(
            session_date=SESSION, signals=signals, bars_1m=bars, cost_model=ZERO_COST
        )
        self.assertEqual([r.signal_id for r in results], ["A"])
        self.assertEqual(results[0].exit_time, ist(10, 0))
        self.assertEqual(rejections[0].reason, REJECT_POSITION_OPEN)

    def test_incomplete_bar_is_refused_by_single_trade_simulator(self):
        forming = MarketBar(
            symbol="NIFTY", exchange="NSE", timeframe="1m", timestamp=ist(9, 16),
            open=D("100"), high=D("101"), low=D("99"), close=D("100"), volume=0,
            source="historical_csv", is_complete=False, volume_status=VOLUME_UNAVAILABLE,
        )
        bars = [bar(9, 15, 100, 100, 100, 100), forming]
        with self.assertRaises(InvalidPaperSignalError):
            simulate_paper_trade(signal("F", 9, 15, DIRECTION_LONG, 5, 5), bars, ZERO_COST)

    def test_incomplete_bar_is_refused_by_session_simulator(self):
        forming = MarketBar(
            symbol="NIFTY", exchange="NSE", timeframe="1m", timestamp=ist(9, 15),
            open=D("100"), high=D("101"), low=D("99"), close=D("100"), volume=0,
            source="historical_csv", is_complete=False, volume_status=VOLUME_UNAVAILABLE,
        )
        with self.assertRaises(InvalidPaperSignalError):
            simulate_paper_session(
                session_date=SESSION, signals=[], bars_1m=[forming], cost_model=ZERO_COST
            )


def _ist_time(b):
    return b.timestamp.astimezone(IST)


class MonetaryGuardIsolationTests(unittest.TestCase):
    def test_monetary_sizing_still_rejects_nifty_index(self):
        from src.operational_risk.sizing import INDEX_ONLY_SYMBOLS, InstrumentSizingRegistry, TradableInstrumentSpec
        from src.risk.config import TradeCosts

        self.assertIn("NSE:NIFTY 50", INDEX_ONLY_SYMBOLS)
        evaluation = InstrumentSizingRegistry().evaluate(
            symbol="NSE:NIFTY 50", direction="LONG", quantity=1,
            entry_price=D("22000"), stop_price=D("21990"),
            estimated_costs=TradeCosts(transaction_costs=D("0"), slippage=D("0")),
        )
        self.assertFalse(evaluation.is_valid)
        self.assertEqual(evaluation.reason_code, "UNSUPPORTED_INSTRUMENT")
        with self.assertRaises(ValueError):
            InstrumentSizingRegistry().register(
                TradableInstrumentSpec(symbol="NSE:NIFTY 50", lot_size=75, contract_multiplier=D("1"),
                                       is_verified=True, instrument_kind="INDEX")
            )

    def test_paper_package_imports_no_broker_or_monetary_modules(self):
        import pathlib
        import re

        root = pathlib.Path(__file__).resolve().parents[1] / "src" / "paper_trading"
        forbidden = re.compile(r"^\s*(from|import)\s+(src\.integrations|src\.operational_risk|src\.risk|kiteconnect|kite)", re.M)
        for path in root.glob("*.py"):
            self.assertIsNone(forbidden.search(path.read_text(encoding="utf-8")), path.name)
