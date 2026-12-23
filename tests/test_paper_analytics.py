"""Isolated PAPER performance analytics from the SQLite journal."""

from __future__ import annotations

import gc
import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from src.desk_ops.analytics import (
    AnalyticsError,
    analyze_sqlite_journal,
    analyze_trades,
    format_performance_report,
)
from src.desk_ops.cli import main
from src.options_paper.service import OptionsPaperService, TargetInput
from src.options_paper.sqlite_repository import SqliteOptionsPaperRepository
from tests.test_options_paper import NOW, _admit

IST = ZoneInfo("Asia/Kolkata")
_FOLDERS: list[tempfile.TemporaryDirectory] = []


def _path() -> Path:
    folder = tempfile.TemporaryDirectory(prefix="paper_analytics_", ignore_cleanup_errors=True)
    _FOLDERS.append(folder)
    return Path(folder.name) / "paper.sqlite"


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _closed(
    trade_id: str,
    *,
    net: str,
    gross: str,
    costs: str,
    exit_time: datetime,
    trace_id: str | None = None,
) -> dict:
    return {
        "trade_id": trade_id,
        "trace_id": trace_id or trade_id,
        "status": "CLOSED",
        "exit_time": exit_time.isoformat(),
        "exit_premium": "60",
        "exit_reason": "TARGET_PREMIUM",
        "net_pnl": net,
        "gross_pnl": gross,
        "costs": costs,
    }


def _open(trade_id: str = "PAPER-OPEN") -> dict:
    return {
        "trade_id": trade_id,
        "trace_id": trade_id,
        "status": "OPEN",
        "entry_time": NOW.isoformat(),
        "exit_time": None,
        "exit_premium": None,
        "exit_reason": None,
        "net_pnl": None,
        "gross_pnl": None,
        "costs": None,
    }


def _seed(path: Path, trades: list[dict]) -> None:
    repo = SqliteOptionsPaperRepository(path)
    try:
        for trade in trades:
            repo.put_trade(trade["trade_id"], trade)
    finally:
        repo.close()


class PaperAnalyticsTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        gc.collect()
        for folder in _FOLDERS:
            folder.cleanup()

    def test_empty_journal(self):
        path = _path()
        SqliteOptionsPaperRepository(path).close()
        report = analyze_sqlite_journal(path)
        self.assertEqual(report.closed_trades, 0)
        self.assertEqual(report.open_trades_excluded, 0)
        self.assertEqual(report.total_net_pnl, Decimal("0"))
        self.assertEqual(report.total_gross_pnl, Decimal("0"))
        self.assertEqual(report.total_charges, Decimal("0"))
        self.assertIsNone(report.win_rate)
        self.assertIsNone(report.profit_factor)
        self.assertEqual(report.max_drawdown, Decimal("0"))
        self.assertIsNone(report.max_drawdown_pct)
        self.assertEqual(report.equity_curve, ())

    def test_all_winning_trades(self):
        trades = [
            _closed("PAPER-00001", net="100.00", gross="120.00", costs="20.00", exit_time=NOW),
            _closed(
                "PAPER-00002",
                net="50.00",
                gross="60.00",
                costs="10.00",
                exit_time=NOW + timedelta(minutes=1),
            ),
        ]
        report = analyze_trades(trades)
        self.assertEqual(report.winning_trades, 2)
        self.assertEqual(report.losing_trades, 0)
        self.assertEqual(report.breakeven_trades, 0)
        self.assertEqual(report.win_rate, Decimal("1.0000"))
        self.assertEqual(report.average_win, Decimal("75.00"))
        self.assertIsNone(report.average_loss)
        self.assertEqual(report.largest_winner, Decimal("100.00"))
        self.assertIsNone(report.largest_loser)
        self.assertIsNone(report.profit_factor)
        self.assertEqual(report.total_net_pnl, Decimal("150.00"))

    def test_all_losing_trades(self):
        trades = [
            _closed("PAPER-00001", net="-40.00", gross="-20.00", costs="20.00", exit_time=NOW),
            _closed(
                "PAPER-00002",
                net="-60.00",
                gross="-40.00",
                costs="20.00",
                exit_time=NOW + timedelta(minutes=1),
            ),
        ]
        report = analyze_trades(trades)
        self.assertEqual(report.winning_trades, 0)
        self.assertEqual(report.losing_trades, 2)
        self.assertEqual(report.win_rate, Decimal("0.0000"))
        self.assertIsNone(report.average_win)
        self.assertEqual(report.average_loss, Decimal("-50.00"))
        self.assertEqual(report.largest_loser, Decimal("-60.00"))
        self.assertEqual(report.profit_factor, Decimal("0.0000"))
        self.assertEqual(report.total_net_pnl, Decimal("-100.00"))

    def test_mixed_winning_losing_and_breakeven(self):
        trades = [
            _closed("PAPER-00001", net="100.00", gross="120.00", costs="20.00", exit_time=NOW),
            _closed(
                "PAPER-00002",
                net="-40.00",
                gross="-20.00",
                costs="20.00",
                exit_time=NOW + timedelta(minutes=1),
            ),
            _closed(
                "PAPER-00003",
                net="0.00",
                gross="20.00",
                costs="20.00",
                exit_time=NOW + timedelta(minutes=2),
            ),
        ]
        report = analyze_trades(trades)
        self.assertEqual(report.closed_trades, 3)
        self.assertEqual(report.winning_trades, 1)
        self.assertEqual(report.losing_trades, 1)
        self.assertEqual(report.breakeven_trades, 1)
        self.assertEqual(report.win_rate, Decimal("0.3333"))
        self.assertEqual(report.average_win, Decimal("100.00"))
        self.assertEqual(report.average_loss, Decimal("-40.00"))
        self.assertEqual(report.largest_winner, Decimal("100.00"))
        self.assertEqual(report.largest_loser, Decimal("-40.00"))
        self.assertEqual(report.total_gross_pnl, Decimal("120.00"))
        self.assertEqual(report.total_charges, Decimal("60.00"))
        self.assertEqual(report.total_net_pnl, Decimal("60.00"))
        self.assertEqual(report.average_net_pnl, Decimal("20.00"))
        self.assertEqual(report.profit_factor, Decimal("2.5000"))

    def test_open_trade_excluded_from_realized_metrics(self):
        trades = [
            _closed("PAPER-00001", net="100.00", gross="120.00", costs="20.00", exit_time=NOW),
            _open("PAPER-00002"),
        ]
        report = analyze_trades(trades)
        self.assertEqual(report.closed_trades, 1)
        self.assertEqual(report.open_trades_excluded, 1)
        self.assertEqual(report.total_net_pnl, Decimal("100.00"))
        self.assertEqual(len(report.equity_curve), 1)

    def test_gross_charges_and_net_aggregation(self):
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        ledger = OptionsPaperService(repo)
        _admit(ledger, target=TargetInput(Decimal("60"), "SYNTHETIC_TEST"), trace="T1")
        first = ledger.mark(Decimal("60"), NOW + timedelta(minutes=1))
        _admit(ledger, target=TargetInput(Decimal("60"), "SYNTHETIC_TEST"), trace="T2")
        second = ledger.mark(Decimal("45"), NOW + timedelta(minutes=2))
        repo.close()
        report = analyze_sqlite_journal(path)
        self.assertEqual(report.closed_trades, 2)
        self.assertEqual(report.total_gross_pnl, first.gross_pnl + second.gross_pnl)
        self.assertEqual(report.total_charges, first.costs + second.costs)
        self.assertEqual(report.total_net_pnl, first.net_pnl + second.net_pnl)
        self.assertEqual(report.total_net_pnl, report.total_gross_pnl - report.total_charges)

    def test_profit_factor(self):
        report = analyze_trades(
            [
                _closed("A", net="90.00", gross="100.00", costs="10.00", exit_time=NOW),
                _closed(
                    "B",
                    net="-30.00",
                    gross="-20.00",
                    costs="10.00",
                    exit_time=NOW + timedelta(minutes=1),
                ),
            ]
        )
        self.assertEqual(report.profit_factor, Decimal("3.0000"))

    def test_chronological_equity_curve_and_tie_break(self):
        later = NOW + timedelta(minutes=5)
        earlier = NOW
        same = NOW + timedelta(minutes=1)
        trades = [
            _closed("PAPER-00002", net="20.00", gross="30.00", costs="10.00", exit_time=same),
            _closed("PAPER-00001", net="10.00", gross="20.00", costs="10.00", exit_time=same),
            _closed("PAPER-00003", net="-5.00", gross="5.00", costs="10.00", exit_time=later),
            _closed("PAPER-00000", net="50.00", gross="60.00", costs="10.00", exit_time=earlier),
        ]
        report = analyze_trades(trades)
        ids = [point.trade_id for point in report.equity_curve]
        self.assertEqual(ids, ["PAPER-00000", "PAPER-00001", "PAPER-00002", "PAPER-00003"])
        self.assertEqual(
            [point.equity for point in report.equity_curve],
            [Decimal("50.00"), Decimal("60.00"), Decimal("80.00"), Decimal("75.00")],
        )

    def test_maximum_drawdown(self):
        report = analyze_trades(
            [
                _closed("A", net="100.00", gross="110.00", costs="10.00", exit_time=NOW),
                _closed(
                    "B",
                    net="-40.00",
                    gross="-30.00",
                    costs="10.00",
                    exit_time=NOW + timedelta(minutes=1),
                ),
                _closed(
                    "C",
                    net="-30.00",
                    gross="-20.00",
                    costs="10.00",
                    exit_time=NOW + timedelta(minutes=2),
                ),
            ]
        )
        self.assertEqual(report.max_drawdown, Decimal("70.00"))
        self.assertIsNone(report.max_drawdown_pct)
        self.assertIsNone(report.starting_equity)

    def test_drawdown_percentage_requires_starting_equity(self):
        trades = [
            _closed("A", net="100.00", gross="110.00", costs="10.00", exit_time=NOW),
            _closed(
                "B",
                net="-50.00",
                gross="-40.00",
                costs="10.00",
                exit_time=NOW + timedelta(minutes=1),
            ),
        ]
        without = analyze_trades(trades)
        self.assertEqual(without.max_drawdown, Decimal("50.00"))
        self.assertIsNone(without.max_drawdown_pct)
        with_capital = analyze_trades(trades, starting_equity=Decimal("1000"))
        self.assertEqual(with_capital.max_drawdown, Decimal("50.00"))
        self.assertEqual(with_capital.max_drawdown_pct, Decimal("5.00"))
        self.assertEqual(with_capital.starting_equity, Decimal("1000"))
        text = "\n".join(format_performance_report(without))
        self.assertIn("max_drawdown_pct=unavailable", text)

    def test_duplicate_events_do_not_inflate_metrics(self):
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        trade = _closed("PAPER-00001", net="100.00", gross="120.00", costs="20.00", exit_time=NOW)
        repo.put_trade("PAPER-00001", trade)
        repo.append_event(
            "PAPER-00001:EXIT",
            {
                "event": "EXIT",
                "trace_id": "PAPER-00001",
                "exit_premium": "60",
                "exit_reason": "TARGET_PREMIUM",
                "net_pnl": "100.00",
            },
        )
        repo.append_event(
            "PAPER-00001:MARK:extra",
            {"event": "MARK", "trace_id": "PAPER-00001", "price": "55"},
        )
        repo.append_event(
            "PAPER-00001:MARK:extra2",
            {"event": "MARK", "trace_id": "PAPER-00001", "price": "56"},
        )
        repo.close()
        report = analyze_sqlite_journal(path)
        self.assertEqual(report.closed_trades, 1)
        self.assertEqual(report.total_net_pnl, Decimal("100.00"))

    def test_invalid_financial_fields_are_not_treated_as_zero(self):
        with self.assertRaises(AnalyticsError) as missing:
            analyze_trades(
                [
                    {
                        "trade_id": "PAPER-00001",
                        "trace_id": "T1",
                        "status": "CLOSED",
                        "exit_time": NOW.isoformat(),
                        "exit_premium": "60",
                        "exit_reason": "TARGET_PREMIUM",
                        "net_pnl": None,
                        "gross_pnl": "100.00",
                        "costs": "10.00",
                    }
                ]
            )
        self.assertIn("missing net_pnl", str(missing.exception))
        with self.assertRaises(AnalyticsError) as bad:
            analyze_trades(
                [
                    _closed("PAPER-00001", net="not-a-number", gross="10", costs="1", exit_time=NOW)
                ]
            )
        self.assertIn("not a valid decimal", str(bad.exception))

    def test_analytics_command_is_read_only(self):
        path = _path()
        _seed(
            path,
            [_closed("PAPER-00001", net="100.00", gross="120.00", costs="20.00", exit_time=NOW)],
        )
        before = _digest(path)
        before_trades = SqliteOptionsPaperRepository(path)
        snapshot = before_trades.snapshot()
        before_trades.close()
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(["--analytics", "--paper-journal", str(path)])
        text = buffer.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("report=PAPER_PERFORMANCE", text)
        self.assertIn("closed_trades=1", text)
        self.assertIn("open_trades_excluded=0", text)
        self.assertIn("total_net_pnl=100.00", text)
        self.assertIn("execution_mode=PAPER", text)
        self.assertIn("orders_placed=0", text)
        self.assertEqual(_digest(path), before)
        after = SqliteOptionsPaperRepository(path)
        self.assertEqual(after.snapshot(), snapshot)
        after.close()

    def test_repeated_analytics_are_deterministic(self):
        path = _path()
        _seed(
            path,
            [
                _closed("PAPER-00002", net="-20.00", gross="-10.00", costs="10.00", exit_time=NOW + timedelta(minutes=1)),
                _closed("PAPER-00001", net="50.00", gross="60.00", costs="10.00", exit_time=NOW),
            ],
        )
        first = format_performance_report(analyze_sqlite_journal(path))
        second = format_performance_report(analyze_sqlite_journal(path))
        self.assertEqual(first, second)

    def test_analytics_requires_journal_path(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(["--analytics"])
        self.assertEqual(code, 2)
        self.assertIn("status=REJECTED", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
