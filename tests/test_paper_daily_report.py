"""Pure tests for the L10.4.3 daily report aggregates (no database)."""

import random
import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal

from src.market_data.session import IST
from src.paper_trading.daily_report import (
    STATUS_BLOCKED,
    STATUS_FINAL,
    STATUS_INCOMPLETE,
    STATUS_PROVISIONAL,
    classify,
    format_report,
    order_trades,
    summarise_trades,
)
from src.paper_trading.models import PaperTradeResult

SESSION = date(2026, 12, 7)
D = Decimal


def _trade(signal_id, net, minute_exit, gross=None, cost=D("0")):
    exit_time = datetime(2026, 12, 7, 9, 15, tzinfo=IST) + timedelta(minutes=minute_exit)
    net = D(str(net))
    gross = net if gross is None else D(str(gross))
    return PaperTradeResult(
        signal_id=signal_id, session_date=SESSION, direction="LONG",
        signal_time=exit_time - timedelta(minutes=1), entry_time=exit_time - timedelta(minutes=1),
        entry_price=D("100"), stop_price=D("90"), target_price=D("150"),
        exit_time=exit_time, exit_price=D("100") + net, exit_reason="TARGET" if net > 0 else "STOP",
        gross_points=gross, cost_points=cost, net_points=net, same_bar_conflict=False,
    )


class SummaryTests(unittest.TestCase):
    def test_empty_completed_session_has_real_zero_counts_and_unavailable_averages(self):
        s = summarise_trades([])
        self.assertEqual((s.completed_trades, s.wins, s.losses, s.breakevens), (0, 0, 0, 0))
        self.assertEqual(s.total_net_points, D("0"))
        self.assertIsNone(s.average_net_points_per_trade)
        self.assertIsNone(s.max_realised_drawdown_points)

    def test_single_winning_trade(self):
        s = summarise_trades([_trade("w", 50, 20)])
        self.assertEqual((s.wins, s.losses, s.breakevens), (1, 0, 0))
        self.assertEqual(s.total_net_points, D("50"))
        self.assertEqual(s.average_net_points_per_trade, D("50"))
        self.assertEqual(s.gross_winning_points, D("50"))
        self.assertEqual(s.gross_losing_points, D("0"))
        self.assertEqual(s.max_realised_drawdown_points, D("0"))

    def test_single_losing_trade_counts_initial_loss_as_drawdown(self):
        s = summarise_trades([_trade("l", -10, 9)])
        self.assertEqual((s.wins, s.losses, s.breakevens), (0, 1, 0))
        self.assertEqual(s.total_net_points, D("-10"))
        self.assertEqual(s.max_realised_drawdown_points, D("10"))

    def test_breakeven_is_neither_win_nor_loss(self):
        s = summarise_trades([_trade("b", 0, 355)])
        self.assertEqual((s.wins, s.losses, s.breakevens), (0, 0, 1))
        self.assertEqual(s.total_net_points, D("0"))
        self.assertEqual(s.average_net_points_per_trade, D("0"))
        self.assertEqual(classify(D("0")), "BREAKEVEN")

    def test_multiple_trades_aggregates(self):
        trades = [_trade("a", -10, 9), _trade("b", 50, 20), _trade("c", 0, 355)]
        s = summarise_trades(trades)
        self.assertEqual((s.completed_trades, s.wins, s.losses, s.breakevens), (3, 1, 1, 1))
        self.assertEqual(s.total_net_points, D("40"))
        self.assertEqual(s.total_gross_points, D("40"))
        self.assertEqual(s.total_cost_points, D("0"))
        self.assertEqual(s.gross_winning_points, D("50"))
        self.assertEqual(s.gross_losing_points, D("-10"))
        self.assertEqual(s.max_realised_drawdown_points, D("10"))
        self.assertEqual(s.average_net_points_per_trade, D("40") / D("3"))

    def test_costs_are_reported_and_included_in_net(self):
        s = summarise_trades([_trade("c", 45, 20, gross=50, cost=5)])
        self.assertEqual(s.total_gross_points, D("50"))
        self.assertEqual(s.total_cost_points, D("5"))
        self.assertEqual(s.total_net_points, D("45"))


class OrderingAndDrawdownTests(unittest.TestCase):
    def test_drawdown_depends_on_exit_order_and_is_defined_by_it(self):
        # Exit order: +30 then -60 then +40. Peak 30, trough -30 (fall 60).
        trades = [_trade("x", 30, 10), _trade("y", -60, 20), _trade("z", 40, 30)]
        self.assertEqual(summarise_trades(trades).max_realised_drawdown_points, D("60"))

    def test_order_is_by_exit_time_then_signal_id(self):
        a = _trade("a", -10, 9)
        b = _trade("b", 50, 20)
        same_exit_1 = _trade("m2", 5, 20)
        same_exit_2 = _trade("m1", 5, 20)
        ordered = [t.signal_id for t in order_trades([b, same_exit_1, a, same_exit_2])]
        # Same exit minute (20) for b, m1, m2: ties broken by signal id.
        self.assertEqual(ordered, ["a", "b", "m1", "m2"])

    def test_aggregates_do_not_depend_on_input_order(self):
        trades = [_trade("a", -10, 9), _trade("b", 50, 20), _trade("c", 0, 355), _trade("d", 12, 100)]
        expected = summarise_trades(trades)
        rng = random.Random(7)
        for _ in range(25):
            shuffled = list(trades)
            rng.shuffle(shuffled)
            self.assertEqual(summarise_trades(shuffled), expected)


class FormattingTests(unittest.TestCase):
    def test_provisional_status_constants_are_distinct(self):
        self.assertEqual(len({STATUS_PROVISIONAL, STATUS_FINAL, STATUS_INCOMPLETE, STATUS_BLOCKED}), 4)


if __name__ == "__main__":
    unittest.main()
