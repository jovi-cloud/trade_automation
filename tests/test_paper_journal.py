"""Durable paper journal. SQLite files are temporary and are not production data."""

from __future__ import annotations

import gc
import io
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from src.desk_ops.cli import main
from src.options_paper.service import OptionsPaperService
from src.options_paper.sqlite_repository import PaperJournalError, SqliteOptionsPaperRepository
from tests.test_options_paper import NOW, _admit

_FOLDERS: list[tempfile.TemporaryDirectory] = []


def _path() -> Path:
    folder = tempfile.TemporaryDirectory(prefix="paper_journal_", ignore_cleanup_errors=True)
    _FOLDERS.append(folder)
    return Path(folder.name) / "paper.sqlite"


def _run(argv: list[str]) -> tuple[int, str]:
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = main(argv)
    return code, buffer.getvalue()


class PaperJournalTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        gc.collect()
        for folder in _FOLDERS:
            folder.cleanup()

    def _service(self, path: Path) -> tuple[SqliteOptionsPaperRepository, OptionsPaperService]:
        repo = SqliteOptionsPaperRepository(path)
        repo.open_session()
        return repo, OptionsPaperService(repo)

    def test_new_trade_is_still_there_after_reopen(self):
        path = _path()
        repo, ledger = self._service(path)
        admitted, _reason, trade_id = _admit(ledger)
        self.assertTrue(admitted)
        symbol = ledger.open.symbol
        repo.close_session()
        repo.close()
        restored = SqliteOptionsPaperRepository(path)
        recovery = restored.open_session()
        trade = restored.get_trade(trade_id)
        self.assertFalse(recovery.resumed)
        self.assertEqual(recovery.trade_count, 1)
        self.assertEqual(trade["status"], "OPEN")
        self.assertEqual(trade["symbol"], symbol)
        self.assertIsNone(trade["exit_reason"])
        restored.close()

    def test_position_mark_is_persisted(self):
        path = _path()
        repo, ledger = self._service(path)
        _admit(ledger)
        marked = ledger.mark(Decimal("52"), NOW + timedelta(minutes=1))
        self.assertIsNone(marked)
        repo.close()
        restored = SqliteOptionsPaperRepository(path)
        restored.open_session()
        trade = restored.list_trades()[0]
        marks = [event for event in restored.list_events() if event["event"] == "MARK"]
        self.assertEqual(trade["last_mark_at"], (NOW + timedelta(minutes=1)).isoformat())
        self.assertEqual(marks[0]["price"], "52")
        self.assertIsNone(trade["exit_reason"])
        restored.close()

    def test_target_exit_is_persisted(self):
        from src.options_paper.service import TargetInput

        path = _path()
        repo, ledger = self._service(path)
        _admit(ledger, target=TargetInput(Decimal("60"), "SYNTHETIC_TEST"))
        result = ledger.mark(Decimal("60"), NOW + timedelta(minutes=1))
        self.assertEqual(result.exit_reason, "TARGET_PREMIUM")
        repo.close_session()
        repo.close()
        restored = SqliteOptionsPaperRepository(path)
        restored.open_session()
        trade = restored.list_trades()[0]
        self.assertEqual(trade["exit_reason"], "TARGET_PREMIUM")
        self.assertEqual(Decimal(trade["net_pnl"]), Decimal("1267.50"))
        restored.close()

    def test_stop_loss_exit_is_persisted(self):
        path = _path()
        repo, ledger = self._service(path)
        _admit(ledger)
        result = ledger.mark(Decimal("45"), NOW + timedelta(minutes=1))
        self.assertEqual(result.exit_reason, "STOP_PREMIUM")
        repo.close()
        restored = SqliteOptionsPaperRepository(path)
        restored.open_session()
        trade = restored.list_trades()[0]
        self.assertEqual(trade["exit_reason"], "STOP_PREMIUM")
        self.assertEqual(trade["exit_premium"], "45")
        self.assertEqual(Decimal(trade["net_pnl"]), Decimal("-982.50"))
        restored.close()

    def test_net_pnl_reconstructs_gross_costs_and_net(self):
        path = _path()
        repo, ledger = self._service(path)
        from src.options_paper.service import TargetInput

        _admit(ledger, target=TargetInput(Decimal("60"), "SYNTHETIC_TEST"))
        result = ledger.mark(Decimal("60"), NOW + timedelta(minutes=1))
        repo.close()
        restored = SqliteOptionsPaperRepository(path)
        restored.open_session()
        trade = restored.list_trades()[0]
        gross = Decimal(trade["gross_pnl"])
        costs = Decimal(trade["costs"])
        net = Decimal(trade["net_pnl"])
        self.assertEqual(net, gross - costs)
        self.assertEqual(net, result.net_pnl)
        self.assertEqual(gross, result.gross_pnl)
        self.assertEqual(costs, result.costs)
        restored.close()

    def test_restart_recovers_a_closed_trade_without_a_new_exit(self):
        path = _path()
        repo, ledger = self._service(path)
        _admit(ledger)
        ledger.mark(Decimal("45"), NOW + timedelta(minutes=1))
        repo.close_session()
        repo.close()
        restored = SqliteOptionsPaperRepository(path)
        recovery = restored.open_session()
        trade = restored.list_trades()[0]
        exits = [event for event in restored.list_events() if event["event"] == "EXIT"]
        self.assertEqual(recovery.open_positions, 0)
        self.assertEqual(trade["status"], "CLOSED")
        self.assertEqual(len(exits), 1)
        self.assertEqual(exits[0]["exit_reason"], "STOP_PREMIUM")
        restored.close()

    def test_restart_keeps_an_open_trade_open(self):
        path = _path()
        repo, ledger = self._service(path)
        _admit(ledger)
        repo.abandon()
        restored = SqliteOptionsPaperRepository(path)
        recovery = restored.open_session()
        trade = restored.list_trades()[0]
        self.assertTrue(recovery.resumed)
        self.assertEqual(recovery.open_positions, 1)
        self.assertEqual(trade["status"], "OPEN")
        self.assertIsNone(trade["exit_time"])
        self.assertIsNone(trade["exit_premium"])
        self.assertIsNone(trade["exit_reason"])
        self.assertIsNone(trade["net_pnl"])
        restored.close()

    def test_same_signal_is_not_admitted_twice_after_restart(self):
        path = _path()
        repo, ledger = self._service(path)
        _admit(ledger, trace="SAME")
        repo.close_session()
        repo.close()
        restored = SqliteOptionsPaperRepository(path)
        restored.open_session()
        again = OptionsPaperService(restored)
        admitted, reason, _trade_id = _admit(again, trace="SAME")
        self.assertFalse(admitted)
        self.assertEqual(reason, "DUPLICATE_CANDIDATE")
        self.assertEqual(len(restored.list_trades()), 1)
        restored.close()

    def test_interrupted_admission_is_discarded(self):
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        repo.open_session()
        repo.commit_guard = lambda: (_ for _ in ()).throw(RuntimeError("interrupted"))
        ledger = OptionsPaperService(repo)
        with self.assertRaises(RuntimeError):
            _admit(ledger)
        self.assertEqual(repo.list_trades(), [])
        self.assertEqual(repo.list_events(), [])
        repo.close()
        reopened = SqliteOptionsPaperRepository(path)
        reopened.open_session()
        self.assertEqual(reopened.list_trades(), [])
        reopened.close()

    def test_corrupt_or_incomplete_journal_refuses_recovery(self):
        corrupt = _path()
        corrupt.write_bytes(b"this is not a database")
        with self.assertRaises(PaperJournalError):
            SqliteOptionsPaperRepository(corrupt)
        path = _path()
        repo, ledger = self._service(path)
        _admit(ledger)
        repo.close()
        connection = sqlite3.connect(path)
        try:
            connection.execute("DELETE FROM options_paper_events")
            connection.commit()
        finally:
            connection.close()
        broken = SqliteOptionsPaperRepository(path)
        try:
            with self.assertRaises(PaperJournalError):
                broken.open_session()
        finally:
            broken.close()

    def test_synthetic_and_paired_commands_stay_unchanged_without_a_journal(self):
        code, text = _run(["--replay", "--synthetic-test"])
        self.assertEqual(code, 0, text)
        self.assertIn("database_target=in-memory", text)
        self.assertNotIn("journal=sqlite", text)
        self.assertIn("net_pnl=1267.50", text)
        self.assertIn("net_pnl=276.00", text)
        code, paired = _run(["--replay", "--dataset", str(
            Path(__file__).resolve().parents[1] / "src" / "desk_ops" / "fixtures" / "paired_session"
        )])
        self.assertEqual(code, 0, paired)
        self.assertIn("observation_source=paired-dataset", paired)
        self.assertIn("database_target=in-memory", paired)
        self.assertNotIn("src.integrations.kite", sys.modules)
        self.assertNotIn("src.database.connection", sys.modules)

    def test_replay_journal_survives_a_second_process(self):
        path = _path()
        code, first = _run(["--replay", "--synthetic-test", "--paper-journal", str(path)])
        self.assertEqual(code, 0, first)
        self.assertIn("journal=sqlite", first)
        self.assertIn("journal_resumed=false", first)
        self.assertIn("database_target=sqlite-paper-journal", first)
        self.assertIn("exit=TARGET_PREMIUM", first)
        self.assertIn("orders_placed=0", first)
        code, second = _run(["--once", "--synthetic-test", "--paper-journal", str(path)])
        self.assertEqual(code, 0, second)
        self.assertIn("journal_resumed=false", second)
        self.assertIn("journal_trades=2", second)
        self.assertIn("journal_open_positions=0", second)
        self.assertNotIn("journal_open_exit=", second)
        restored = SqliteOptionsPaperRepository(path)
        restored.open_session()
        closed = [trade for trade in restored.list_trades() if trade["status"] == "CLOSED"]
        self.assertEqual(len(closed), 2)
        self.assertEqual({Decimal(trade["net_pnl"]) for trade in closed}, {Decimal("1267.50"), Decimal("276.00")})
        restored.close()
