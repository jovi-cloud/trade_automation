"""Offline atomicity tests for options paper-trade exits.

Two offline models, neither a real PostgreSQL run:
  * the in-memory unit of work, with a failure injected at each guard call (begin, each operation, commit);
  * a FAKE transactional PostgreSQL connection (from the admission suite): statements act on a private copy,
    commit() publishes it, rollback()/failure discards it. Real-database atomicity remains unverified.

SYNTHETIC_TEST data only. No database, Kite, collector or broker is used.
"""

import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from src.options_paper import service as svc
from src.options_paper.postgres_repository import DatabaseUnavailable, PostgresOptionsPaperRepository
from src.options_paper.repository import InMemoryOptionsPaperRepository
from tests.test_options_admission_atomicity import FakeTxConnection, FakeTxCursor, FakeTxDatabase
from tests.test_options_admission_atomicity import CountingInMemoryRepository  # noqa: F401 (re-exported helper)
from tests.test_options_engine import NOW
from tests.test_options_paper import COSTS, MAX_AGE, _admit, _stop

IST = ZoneInfo("Asia/Kolkata")
DAY = NOW.date().isoformat()
ENTRY = NOW
STOP_HIT_AT = NOW + timedelta(minutes=1)
TARGET_AT = NOW + timedelta(minutes=2)


class ExitCountingRepository(InMemoryOptionsPaperRepository):
    """Fails at the k-th guard call. Guard calls are: begin, every unit operation, and commit."""

    fail_at = None
    calls = 0

    def _uow_guard(self):
        self.calls += 1
        if self.calls == self.fail_at:
            raise RuntimeError("simulated failure")


class TaggingCursor(FakeTxCursor):
    def execute(self, sql, params=None):
        self.conn.db.exec_log.append((id(self.conn), " ".join(sql.split())))
        super().execute(sql, params)


class TaggingConnection(FakeTxConnection):
    def cursor(self):
        return TaggingCursor(self)


class ExitFakeDatabase(FakeTxDatabase):
    def __init__(self):
        super().__init__()
        self.exec_log = []  # (connection id, sql) for every statement on every connection

    def connect(self):
        if self.connect_error is not None:
            raise self.connect_error
        return TaggingConnection(self)


def _pg(db):
    return svc.OptionsPaperService(PostgresOptionsPaperRepository(db.connect))


def _expected_pnl(price: str, lots=15, qty=150):  # the sizing for the synthetic decision: 15 lots, quantity 150, multiplier 1
    gross = ((Decimal(price) - Decimal("50.05")) * qty).quantize(Decimal("0.01"))
    costs = ((COSTS.transaction_costs + COSTS.slippage) * lots).quantize(Decimal("0.01"))
    return gross, costs, (gross - costs).quantize(Decimal("0.01"))


def _exit_events(led):
    return [e for e in led.repo.list_events() if e["event"] == "EXIT"]


class InMemoryExitAtomicityTests(unittest.TestCase):
    def _admitted(self, repo=None):
        repo = repo or ExitCountingRepository()
        led = svc.OptionsPaperService(repo)
        self.assertTrue(_admit(led)[0])
        return repo, led

    def _exit_guard_calls(self):
        repo, led = self._admitted()
        repo.calls = 0
        self.assertIsNotNone(led.mark(Decimal("44"), STOP_HIT_AT))
        return repo.calls

    def test_successful_stop_exit_writes_exactly_one_exit_event(self):
        repo, led = self._admitted()
        result = led.mark(Decimal("44"), STOP_HIT_AT)
        self.assertEqual(result.exit_reason, svc.EXIT_STOP_PREMIUM)
        self.assertEqual(len(_exit_events(led)), 1)
        self.assertEqual(repo.get_trade("PAPER-00001")["status"], "CLOSED")
        self.assertEqual(led.daily_report(DAY)["journal_problems"], [])

    def test_failure_at_every_guard_call_rolls_back_the_entire_exit(self):
        n = self._exit_guard_calls()
        self.assertGreaterEqual(n, 4)  # begin, read, trade update, EXIT event, commit
        for k in range(1, n + 1):
            with self.subTest(failing_call=k):
                repo, led = self._admitted(ExitCountingRepository())
                before = repo.snapshot()
                repo.calls = 0
                repo.fail_at = k
                with self.assertRaises(RuntimeError):
                    led.mark(Decimal("44"), STOP_HIT_AT)
                self.assertEqual(repo.snapshot(), before)
                self.assertEqual(repo.get_trade("PAPER-00001")["status"], "OPEN")
                self.assertEqual(_exit_events(led), [])
                # retry succeeds: one closed trade, one EXIT event
                repo.fail_at = None
                repo.calls = 0
                self.assertEqual(led.mark(Decimal("44"), STOP_HIT_AT).exit_reason, svc.EXIT_STOP_PREMIUM)
                self.assertEqual(repo.get_trade("PAPER-00001")["status"], "CLOSED")
                self.assertEqual(len(_exit_events(led)), 1)
                self.assertEqual(led.daily_report(DAY)["journal_problems"], [])

    def test_repeated_mark_after_success_is_safe(self):
        repo, led = self._admitted()
        led.mark(Decimal("44"), STOP_HIT_AT)
        before = repo.snapshot()
        self.assertIsNone(led.mark(Decimal("30"), STOP_HIT_AT + timedelta(minutes=1)))
        self.assertEqual(repo.snapshot(), before)
        self.assertEqual(len(_exit_events(led)), 1)

    def test_stale_close_of_an_already_closed_trade_writes_nothing(self):
        repo, led = self._admitted()
        stale = repo.get_trade("PAPER-00001")  # still OPEN when read
        led.mark(Decimal("44"), STOP_HIT_AT)
        before = repo.snapshot()
        self.assertIsNone(led._close(stale, Decimal("43"), STOP_HIT_AT + timedelta(minutes=1), svc.EXIT_STOP_PREMIUM))
        self.assertEqual(repo.snapshot(), before)
        self.assertEqual(len(_exit_events(led)), 1)
        self.assertEqual(repo.get_trade("PAPER-00001")["exit_premium"], "44")

    def test_target_exit_keeps_its_behaviour(self):
        from tests.test_options_paper import _decision
        led = svc.OptionsPaperService(InMemoryOptionsPaperRepository())
        target = svc.TargetInput(Decimal("60"), "SYNTHETIC_TEST")
        self.assertTrue(led.admit("T1", _decision(), entry_time=NOW, stop=_stop(), target=target,
                                  cost_per_lot=COSTS, option_type="CE", max_stop_age_seconds=MAX_AGE)[0])
        result = led.mark(Decimal("60"), TARGET_AT)
        self.assertEqual(result.exit_reason, svc.EXIT_TARGET_PREMIUM)
        self.assertEqual((result.gross_pnl, result.costs, result.net_pnl), _expected_pnl("60"))
        self.assertEqual(len(_exit_events(led)), 1)

    def test_eod_exit_keeps_its_behaviour(self):
        from datetime import time as dtime
        led = svc.OptionsPaperService(InMemoryOptionsPaperRepository())
        self.assertTrue(_admit(led)[0])
        eod_at = datetime(2030, 1, 4, 16, 0, tzinfo=IST)  # NOW (entry) is 15:30 IST; the cutoff is 15:35 IST
        result = led.mark(Decimal("51"), eod_at, eod_time=dtime(15, 35))
        self.assertEqual(result.exit_reason, svc.EXIT_EOD_CUTOFF)
        self.assertEqual(result.net_pnl, _expected_pnl("51")[2])

    def test_stop_exit_pnl_matches_the_charge_model(self):
        led = svc.OptionsPaperService(InMemoryOptionsPaperRepository())
        self.assertTrue(_admit(led)[0])
        result = led.mark(Decimal("44"), STOP_HIT_AT)
        self.assertEqual((result.gross_pnl, result.costs, result.net_pnl), _expected_pnl("44"))


class PostgresExitAtomicityTests(unittest.TestCase):
    def _admitted(self):
        db = ExitFakeDatabase()
        led = _pg(db)
        self.assertTrue(_admit(led)[0])
        return db, led

    def _exit_statement_indices(self, db, led):
        """Run a successful exit on a fresh copy and report which statements it issued."""
        before = len(db.exec_log)
        led.mark(Decimal("44"), STOP_HIT_AT)
        return list(range(before + 1, len(db.exec_log) + 1)), db.exec_log[before:]

    def _reference_exit_count(self):
        db, led = self._admitted()
        _, stmts = self._exit_statement_indices(db, led)
        return len(stmts)

    def test_successful_exit_writes_exactly_one_exit_event(self):
        db, led = self._admitted()
        led.mark(Decimal("44"), STOP_HIT_AT)
        exits = [e for e in db.state["events"] if e[1] == "PAPER-00001:EXIT"]
        self.assertEqual(len(exits), 1)
        self.assertEqual(db.state["trades"]["PAPER-00001"][4], "CLOSED")
        self.assertEqual(led.daily_report(DAY)["journal_problems"], [])

    def test_exit_trade_update_and_journal_share_one_connection(self):
        db, led = self._admitted()
        mark_at = len(db.exec_log)
        led.mark(Decimal("44"), STOP_HIT_AT)
        exit_stmts = db.exec_log[mark_at:]
        writes = [(cid, sql) for cid, sql in exit_stmts
                  if sql.startswith("INSERT INTO options_paper_trades") or sql.startswith("INSERT INTO options_trade_events")]
        self.assertEqual(len(writes), 2)
        self.assertEqual(len({cid for cid, _ in writes}), 1)

    def test_failure_at_every_exit_statement_rolls_back_the_entire_exit(self):
        n = self._reference_exit_count()
        self.assertGreaterEqual(n, 4)
        for k in range(1, n + 1):
            with self.subTest(failing_statement=k):
                db, led = self._admitted()
                before = db.snapshot_state()
                start = db.statement_count
                db.fail_at = start + k  # statement k of the exit; counter runs across the whole session
                with self.assertRaises(DatabaseUnavailable):
                    led.mark(Decimal("44"), STOP_HIT_AT)
                self.assertEqual(db.state["trades"], before["trades"])
                self.assertEqual(db.state["events"], before["events"])
                self.assertEqual(db.state["trades"]["PAPER-00001"][4], "OPEN")
                db.fail_at = None
                self.assertEqual(led.mark(Decimal("44"), STOP_HIT_AT).exit_reason, svc.EXIT_STOP_PREMIUM)
                self.assertEqual(db.state["trades"]["PAPER-00001"][4], "CLOSED")
                self.assertEqual(len([e for e in db.state["events"] if e[1] == "PAPER-00001:EXIT"]), 1)
                self.assertEqual(led.daily_report(DAY)["journal_problems"], [])

    def test_commit_failure_during_exit_rolls_back_entirely(self):
        db, led = self._admitted()
        before = db.snapshot_state()
        db.fail_commit = True
        with self.assertRaises(DatabaseUnavailable):
            led.mark(Decimal("44"), STOP_HIT_AT)
        self.assertEqual(db.state["trades"], before["trades"])
        self.assertEqual(db.state["events"], before["events"])
        db.fail_commit = False
        self.assertEqual(led.mark(Decimal("44"), STOP_HIT_AT).exit_reason, svc.EXIT_STOP_PREMIUM)
        self.assertEqual(len([e for e in db.state["events"] if e[1] == "PAPER-00001:EXIT"]), 1)

    def test_repeated_mark_after_success_is_safe(self):
        db, led = self._admitted()
        led.mark(Decimal("44"), STOP_HIT_AT)
        before = db.snapshot_state()
        self.assertIsNone(led.mark(Decimal("30"), STOP_HIT_AT + timedelta(minutes=1)))
        self.assertEqual(db.state["trades"], before["trades"])
        self.assertEqual(db.state["events"], before["events"])

    def test_stop_and_target_exits_match_the_in_memory_results(self):
        from tests.test_options_paper import _decision
        target = svc.TargetInput(Decimal("60"), "SYNTHETIC_TEST")
        results = {}
        for name, repo in (("memory", InMemoryOptionsPaperRepository()), ("pg", None)):
            led = svc.OptionsPaperService(repo) if repo is not None else _pg(ExitFakeDatabase())
            self.assertTrue(led.admit("T1", _decision(), entry_time=NOW, stop=_stop(), target=target,
                                      cost_per_lot=COSTS, option_type="CE", max_stop_age_seconds=MAX_AGE)[0])
            r = led.mark(Decimal("60"), TARGET_AT)
            results[name] = (r.exit_reason, r.gross_pnl, r.costs, r.net_pnl)
            self.assertEqual(led.daily_report(DAY)["journal_problems"], [])
        self.assertEqual(results["memory"], results["pg"])
        self.assertEqual(results["pg"][0], svc.EXIT_TARGET_PREMIUM)

    def test_retry_after_failure_then_admission_numbering_is_unchanged(self):
        db, led = self._admitted()
        db.fail_at = db.statement_count + 2
        with self.assertRaises(DatabaseUnavailable):
            led.mark(Decimal("44"), STOP_HIT_AT)
        db.fail_at = None
        led.mark(Decimal("44"), STOP_HIT_AT)
        self.assertEqual(led.daily_report(DAY)["journal_consistent"], True)


if __name__ == "__main__":
    unittest.main()
