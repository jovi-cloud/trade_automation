"""Offline atomicity tests for options paper-trade admission.

Two offline models are used, and neither is a real PostgreSQL run:
  * an in-memory unit of work with injected failures at every operation and at commit;
  * a FAKE transactional PostgreSQL connection: statements act on a private copy of the database
    state, commit() publishes it, rollback() and any failure discard it. Its SQL handling covers only
    the statements the repository issues, so it is a model of transaction behaviour, not a verification
    of PostgreSQL itself. Real-database atomicity remains unverified.

SYNTHETIC_TEST data only. No database, Kite, collector or broker is used.
"""

import copy
import json
import unittest
from datetime import timedelta
from decimal import Decimal

from src.options_paper import service as svc
from src.options_paper.postgres_repository import DatabaseUnavailable, PostgresOptionsPaperRepository
from src.options_paper.repository import InMemoryOptionsPaperRepository
from tests.test_options_engine import NOW
from tests.test_options_paper import COSTS, MAX_AGE, _admit, _decision, _stop

DAY = NOW.date().isoformat()


# ---------------------------------------------------------------------------
# Fake transactional PostgreSQL
# ---------------------------------------------------------------------------

def _empty_state():
    return {"candidates": {}, "trades": {}, "events": [], "commits": 0, "rollbacks": 0}


class FakeTxDatabase:
    def __init__(self):
        self.state = _empty_state()
        self.fail_at = None          # 1-based index of the statement that fails, counted across connections
        self.statement_count = 0
        self.sequence = 0            # nextval counter; not part of transactional state
        self.fail_commit = False
        self.connect_error = None
        self.log = []                # every SQL statement issued, in order

    def connect(self):
        if self.connect_error is not None:
            raise self.connect_error
        return FakeTxConnection(self)

    def snapshot_state(self):
        return copy.deepcopy(self.state)

    def committed_trades(self):
        return sorted(self.state["trades"])


class FakeTxConnection:
    def __init__(self, db: FakeTxDatabase):
        self.db = db
        self.work = copy.deepcopy(db.state)  # this transaction's private view
        self.open = True

    def cursor(self):
        return FakeTxCursor(self)

    def commit(self):
        if self.db.fail_commit:
            raise RuntimeError("simulated commit failure")
        self.db.state = self.work
        self.db.state["commits"] += 1

    def rollback(self):
        if self.open:
            self.db.state["rollbacks"] += 1  # counted on the committed state, which is never replaced
        self.work = None

    def close(self):
        self.open = False


def _cand_row(params):
    return tuple(params[:7]) + (json.loads(params[7]),)


class FakeTxCursor:
    def __init__(self, conn: FakeTxConnection):
        self.conn = conn
        self._rows = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        db = self.conn.db
        db.statement_count += 1
        db.log.append(" ".join(sql.split()))
        if db.fail_at == db.statement_count:
            raise RuntimeError("simulated statement failure")
        self._rows = self._dispatch(" ".join(sql.split()), params or ())

    def _dispatch(self, s, params):
        w = self.conn.work
        if s.startswith("SELECT 1"):
            return [(1,)]
        if "pg_advisory_xact_lock" in s:
            return [(None,)]
        if s.startswith("INSERT INTO options_candidates"):
            w["candidates"][params[0]] = list(params)
            return []
        if s.startswith("SELECT trace_id, bias"):
            if "WHERE trace_id = %s" in s:
                cand = w["candidates"].get(params[0])
                return [] if cand is None else [_cand_row(cand)]
            return [_cand_row(c) for _, c in sorted(w["candidates"].items())]
        if s.startswith("INSERT INTO options_paper_trades"):
            w["trades"][params[0]] = list(params)
            return []
        if s.startswith("SELECT trade_id, trace_id"):
            trades = [tuple(t) for _, t in sorted(w["trades"].items())]
            if "WHERE trade_id = %s" in s:
                return [t for t in trades if t[0] == params[0]]
            if "WHERE trace_id = %s" in s:
                return [t for t in trades if t[1] == params[0]][:1]
            if "WHERE status = 'OPEN'" in s:
                return [t for t in trades if t[4] == "OPEN"][:1]
            return trades
        if "nextval(" in s:
            self.conn.db.sequence += 1  # outside transactional state: sequences are not rolled back
            return [(self.conn.db.sequence,)]
        if "COALESCE(MAX" in s:
            return [(max([int(k[6:]) for k in w["trades"]] or [0]) + 1,)]
        if s.startswith("INSERT INTO options_trade_events"):
            key = params[0]
            if any(e[1] == key for e in w["events"]):
                return []  # ON CONFLICT DO NOTHING
            seq = len(w["events"]) + 1
            w["events"].append((seq, key, json.loads(params[4])))
            return [(seq,)]
        if s.startswith("SELECT payload FROM options_trade_events"):
            found = [e for e in w["events"] if e[1] == params[0]]
            return [(found[0][2],)] if found else []
        if s.startswith("SELECT seq, event_key, payload"):
            return [tuple(e) for e in w["events"]]
        raise AssertionError(f"unhandled SQL in fake: {s[:80]}")

    def fetchone(self):
        return self._rows.pop(0) if self._rows else None

    def fetchall(self):
        rows, self._rows = self._rows, []
        return rows


def _pg_service(db: FakeTxDatabase) -> svc.OptionsPaperService:
    return svc.OptionsPaperService(PostgresOptionsPaperRepository(db.connect))


def _index_of(log, fragment, occurrence=1):
    seen = 0
    for i, sql in enumerate(log, start=1):
        if fragment in sql:
            seen += 1
            if seen == occurrence:
                return i
    raise AssertionError(f"no statement matching {fragment!r} occurrence {occurrence}")


def _pg_reference_run():
    """A successful admission on a clean fake database, used to learn the statement sequence."""
    db = FakeTxDatabase()
    led = _pg_service(db)
    ok, code, trade = _admit(led)
    assert ok and code == "APPROVED", (code, trade)
    return db.log[:]


class PostgresAtomicityTests(unittest.TestCase):
    """Every failure point must roll the whole admission back. The committed state is unchanged."""

    @classmethod
    def setUpClass(cls):
        cls.reference_log = _pg_reference_run()
        cls.n = len(cls.reference_log)

    def _assert_no_partial_admission(self, db: FakeTxDatabase, before):
        self.assertEqual(db.state["candidates"], before["candidates"])
        self.assertEqual(db.state["trades"], before["trades"])
        self.assertEqual(db.state["events"], before["events"])

    def test_successful_admission_commits_candidate_trade_and_journal_together(self):
        db = FakeTxDatabase()
        led = _pg_service(db)
        ok, code, trade = _admit(led)
        self.assertEqual((ok, code, trade), (True, "APPROVED", "PAPER-00001"))
        self.assertEqual(db.committed_trades(), ["PAPER-00001"])
        self.assertEqual(db.state["candidates"]["T1"][3], "ADMITTED")       # candidate status
        self.assertEqual(db.state["candidates"]["T1"][6], "PAPER-00001")    # candidate paper_trade_id
        keys = [e[1] for e in db.state["events"]]
        self.assertEqual(keys, ["PAPER-00001:ENTRY"])
        self.assertEqual(db.state["commits"], 1)

    def test_every_statement_failure_leaves_no_partial_admission(self):
        """Inject a failure at each statement of a successful admission in turn."""
        for k in range(1, self.n + 1):
            with self.subTest(failing_statement=k, sql=self.reference_log[k - 1][:60]):
                db = FakeTxDatabase()
                led = _pg_service(db)
                before = db.snapshot_state()
                db.fail_at = k
                with self.assertRaises(DatabaseUnavailable):
                    _admit(led)
                self._assert_no_partial_admission(db, before)
                self.assertEqual(db.state["rollbacks"], 1)  # the admission unit rolled back exactly once
                self.assertEqual(db.state["commits"], 0)

    def test_candidate_insertion_failure(self):
        db = FakeTxDatabase()
        led = _pg_service(db)
        before = db.snapshot_state()
        db.fail_at = _index_of(self.reference_log, "INSERT INTO options_candidates", 1)
        with self.assertRaises(DatabaseUnavailable):
            _admit(led)
        self._assert_no_partial_admission(db, before)

    def test_trade_insertion_failure(self):
        db = FakeTxDatabase()
        led = _pg_service(db)
        before = db.snapshot_state()
        db.fail_at = _index_of(self.reference_log, "INSERT INTO options_paper_trades")
        with self.assertRaises(DatabaseUnavailable):
            _admit(led)
        self._assert_no_partial_admission(db, before)

    def test_journal_insertion_failure(self):
        db = FakeTxDatabase()
        led = _pg_service(db)
        before = db.snapshot_state()
        db.fail_at = _index_of(self.reference_log, "INSERT INTO options_trade_events")
        with self.assertRaises(DatabaseUnavailable):
            _admit(led)
        self._assert_no_partial_admission(db, before)

    def test_candidate_status_update_failure_after_journal(self):
        db = FakeTxDatabase()
        led = _pg_service(db)
        before = db.snapshot_state()
        db.fail_at = _index_of(self.reference_log, "INSERT INTO options_candidates", 2)
        with self.assertRaises(DatabaseUnavailable):
            _admit(led)
        self._assert_no_partial_admission(db, before)

    def test_commit_failure_persists_nothing(self):
        db = FakeTxDatabase()
        led = _pg_service(db)
        before = db.snapshot_state()
        db.fail_commit = True
        with self.assertRaises(DatabaseUnavailable):
            _admit(led)
        self._assert_no_partial_admission(db, before)
        self.assertEqual(db.state["commits"], 0)

    def test_connection_failure_before_any_statement(self):
        db = FakeTxDatabase()
        led = _pg_service(db)
        before = db.snapshot_state()
        db.connect_error = OSError("refused")
        with self.assertRaises(DatabaseUnavailable):
            _admit(led)
        self.assertEqual(db.log, [])
        self._assert_no_partial_admission(db, before)

    def test_retry_after_each_failure_creates_exactly_one_trade_and_one_entry(self):
        for k in range(1, self.n + 1):
            with self.subTest(failing_statement=k):
                db = FakeTxDatabase()
                led = _pg_service(db)
                db.fail_at = k
                with self.assertRaises(DatabaseUnavailable):
                    _admit(led)
                db.fail_at = None
                ok, code, trade = _admit(led)
                self.assertEqual((ok, code, trade), (True, "APPROVED", "PAPER-00001"))
                self.assertEqual(db.committed_trades(), ["PAPER-00001"])
                self.assertEqual([e[1] for e in db.state["events"]], ["PAPER-00001:ENTRY"])
                self.assertEqual(led.daily_report(DAY)["journal_problems"], [])

    def test_retry_after_successful_admission_is_a_duplicate_with_no_new_rows(self):
        db = FakeTxDatabase()
        led = _pg_service(db)
        self.assertTrue(_admit(led)[0])
        before = db.snapshot_state()
        ok, code, trade = _admit(led)
        self.assertEqual((ok, code, trade), (False, svc.DUPLICATE_CANDIDATE, None))
        self.assertEqual(db.state["trades"], before["trades"])
        self.assertEqual(db.state["events"], before["events"])

    def test_second_trace_while_a_position_is_open_is_rejected_without_partial_rows(self):
        db = FakeTxDatabase()
        led = _pg_service(db)
        self.assertTrue(_admit(led, trace="T1")[0])
        before = db.snapshot_state()
        ok, code, trade = _admit(led, trace="T2")
        self.assertEqual((ok, code, trade), (False, svc.POSITION_ALREADY_OPEN, None))
        self.assertNotIn("T2", db.state["candidates"])
        self.assertEqual(db.state["trades"], before["trades"])
        self.assertEqual(db.state["events"], before["events"])

    def test_trade_numbers_are_gap_free_after_rollbacks(self):
        db = FakeTxDatabase()
        led = _pg_service(db)
        db.fail_at = _index_of(self.reference_log, "INSERT INTO options_paper_trades")
        with self.assertRaises(DatabaseUnavailable):
            _admit(led, trace="T1")
        db.fail_at = None
        self.assertEqual(_admit(led, trace="T1")[2], "PAPER-00001")     # no gap from the failed attempt
        led.mark(Decimal("44"), NOW + timedelta(minutes=1))              # stop hit: position closes
        self.assertEqual(_admit(led, trace="T2")[2], "PAPER-00002")
        self.assertEqual(db.committed_trades(), ["PAPER-00001", "PAPER-00002"])
        report = led.daily_report(DAY)
        self.assertTrue(report["journal_consistent"], report["journal_problems"])



class CountingInMemoryRepository(InMemoryOptionsPaperRepository):
    """Fails at the k-th unit-of-work guard call. Guard calls are: begin, every operation, and commit."""

    fail_at = None
    calls = 0

    def _uow_guard(self):
        self.calls += 1
        if self.calls == self.fail_at:
            raise RuntimeError("simulated failure")


class InMemoryAtomicityTests(unittest.TestCase):
    def _reference_calls(self):
        repo = CountingInMemoryRepository()
        led = svc.OptionsPaperService(repo)
        self.assertTrue(_admit(led)[0])
        return repo.calls

    def test_rollback_after_every_injected_failure_restores_state_exactly(self):
        n = self._reference_calls()
        self.assertGreaterEqual(n, 5)  # begin, at least candidate/trade/journal/candidate ops, commit
        for k in range(1, n + 1):
            with self.subTest(failing_call=k):
                repo = CountingInMemoryRepository()
                led = svc.OptionsPaperService(repo)
                before = repo.snapshot()
                repo.fail_at = k
                with self.assertRaises(RuntimeError):
                    _admit(led)
                self.assertEqual(repo.snapshot(), before)  # includes the trade-number counter
                self.assertIsNone(repo.open_trade())
                repo.fail_at = None
                ok, code, trade = _admit(led)
                self.assertEqual((ok, code, trade), (True, "APPROVED", "PAPER-00001"))
                self.assertEqual([t["trade_id"] for t in repo.list_trades()], ["PAPER-00001"])
                self.assertEqual([e["key"] for e in repo.list_events()], ["PAPER-00001:ENTRY"])

    def test_retry_after_success_is_idempotent(self):
        repo = InMemoryOptionsPaperRepository()
        led = svc.OptionsPaperService(repo)
        self.assertTrue(_admit(led)[0])
        before = repo.snapshot()
        self.assertEqual(_admit(led)[:2], (False, svc.DUPLICATE_CANDIDATE))
        self.assertEqual(repo.snapshot(), before)

    def test_unit_of_work_cannot_be_reused_after_commit_or_rollback(self):
        repo = InMemoryOptionsPaperRepository()
        uow = repo.begin_admission()
        uow.commit()
        with self.assertRaises(RuntimeError):
            uow.put_candidate("T9", {"status": "BLOCKED"})
        uow2 = repo.begin_admission()
        uow2.rollback()
        uow2.rollback()  # idempotent
        self.assertNotIn("T9", repo.candidates)

    def test_uncommitted_writes_are_invisible_outside_the_unit(self):
        repo = InMemoryOptionsPaperRepository()
        uow = repo.begin_admission()
        uow.put_candidate("T9", {"status": "ADMITTED", "bias": None})
        self.assertIsNotNone(uow.get_candidate("T9"))
        self.assertIsNone(repo.get_candidate("T9"))
        uow.rollback()
        self.assertIsNone(repo.get_candidate("T9"))

    def test_in_memory_results_match_the_postgres_model_for_one_admission(self):
        mem = svc.OptionsPaperService(InMemoryOptionsPaperRepository())
        db = FakeTxDatabase()
        pg = _pg_service(db)
        self.assertEqual(_admit(mem), _admit(pg))
        mem_trade = mem.repo.get_trade("PAPER-00001")
        pg_trade = pg.repo.get_trade("PAPER-00001")
        self.assertEqual(mem_trade, pg_trade)
        self.assertEqual(mem.daily_report(DAY)["journal_consistent"], pg.daily_report(DAY)["journal_consistent"])


if __name__ == "__main__":
    unittest.main()
