"""E2E-02: real PostgreSQL integration tests for the options-paper repository.

Target: the explicitly validated disposable database ``paper_test`` (127.0.0.1:55432, role paper_test_admin),
reached only through ``PAPER_L11_TEST_DSN`` via ``src.monitoring.paper_test_connection``. Without that variable
the whole module is SKIPPED: nothing here runs against any other database.

Rules enforced by this module:
* Identity, role, schema and emptiness are verified before any write. Any pre-existing record refuses the run.
* Every test connection has autocommit OFF, so the repository's unit of work is a real transaction.
* Failures are real server-side errors (CHECK, FOREIGN KEY, UNIQUE violations, and a backend terminated before
  commit). None is a mock.
* Cleanup deletes only the rows the tests created, tracked explicitly, then checks the tables are empty.
"""

import os
import unittest
from datetime import time, timedelta
from decimal import Decimal

from src.desk_ops.config import synthetic_test_config
from src.monitoring.paper_test_connection import PAPER_TEST_DSN_ENV, connect_paper_test
from src.options_engine import engine as eng
from src.options_engine import pipeline as pl
from src.options_paper.postgres_repository import DatabaseUnavailable, PostgresOptionsPaperRepository
from src.options_paper.service import ManualStop, OptionsPaperService, TargetInput
from tests.test_desk_ops import BULL_CLOSES, CE, NOW, SPOT, _bars
from tests.test_options_engine import _quote

LIVE = bool(os.environ.get(PAPER_TEST_DSN_ENV))
TABLES = ("options_candidates", "options_paper_trades", "options_trade_events")
EXPECTED_ROLE = "paper_test_admin"
EXPECTED_DB = "paper_test"
EXPECTED_HOST = "127.0.0.1"
EXPECTED_PORT = 55432
MISSING_TRADE = "PAPER-99999"  # never exists: forces a real foreign-key failure on trade_id
SYMBOL = CE.symbol
SKIP_REASON = f"{PAPER_TEST_DSN_ENV} not set: real PostgreSQL integration tests not run"


def _connect():
    """A new validated connection with autocommit OFF: the repository's unit of work needs a real transaction."""
    conn = connect_paper_test()
    conn.autocommit = False
    return conn


def _trade(trade_id, trace_id, **over):
    rec = {
        "trade_id": trade_id, "trace_id": trace_id, "symbol": SYMBOL, "option_type": "CE", "status": "OPEN",
        "entry_time": NOW.isoformat(), "entry_premium": "50.05", "stop_premium": "45",
        "stop_source": "SYNTHETIC_TEST", "stop_set_at": NOW.isoformat(), "target_premium": None,
        "target_source": None, "lots": 1, "quantity": 10, "multiplier": "1", "cost_tx": "10",
        "cost_slip": "5", "last_mark_at": None, "exit_time": None, "exit_premium": None,
        "exit_reason": None, "net_pnl": None,
    }
    rec.update(over)
    return rec


def _closed(open_rec, **over):
    closed = dict(open_rec, status="CLOSED", exit_time=(NOW + timedelta(minutes=2)).isoformat(),
                  exit_premium="44", exit_reason="STOP_PREMIUM", net_pnl="-100")
    closed.update(over)
    return closed


def _candidate(trade_id=None, **over):
    rec = {"status": "ADMITTED", "bias": "BULLISH", "selected_symbol": SYMBOL, "reason_code": None,
           "reason_detail": "integration", "paper_trade_id": trade_id}
    rec.update(over)
    return rec


class _LiveBase(unittest.TestCase):
    admin = None  # autocommit admin connection: verification, cleanup and backend termination only

    @classmethod
    def setUpClass(cls):
        if not LIVE:
            return
        cls.admin = connect_paper_test()
        cls.admin.autocommit = True
        cls._verify_identity()
        cls._verify_schema()
        cls._verify_empty()

    @classmethod
    def tearDownClass(cls):
        if cls.admin is None:
            return
        try:
            cls._verify_empty()  # cleanup verification: nothing this module created may remain
        finally:
            cls.admin.close()
            cls.admin = None

    def setUp(self):
        self.traces = set()
        self.trades = set()

    def tearDown(self):
        if self.admin is None:
            return
        cur = self.admin.cursor()
        traces, trades = list(self.traces), list(self.trades)
        cur.execute("DELETE FROM options_trade_events WHERE trace_id = ANY(%s) OR trade_id = ANY(%s)",
                    (traces, trades))
        cur.execute("DELETE FROM options_paper_trades WHERE trade_id = ANY(%s) OR trace_id = ANY(%s)",
                    (trades, traces))
        cur.execute("DELETE FROM options_candidates WHERE trace_id = ANY(%s)", (traces,))

    def track(self, trace_id=None, trade_id=None):
        if trace_id:
            self.traces.add(trace_id)
        if trade_id:
            self.trades.add(trade_id)

    # ---- verification helpers ------------------------------------------------------------------
    @classmethod
    def _verify_identity(cls):
        cur = cls.admin.cursor()
        database, host, port = cur.execute(
            "SELECT current_database(), host(inet_server_addr()), inet_server_port()").fetchone()
        role = cur.execute("SELECT current_user").fetchone()[0]
        assert database == EXPECTED_DB, "database identity mismatch"
        assert host == EXPECTED_HOST and int(port) == EXPECTED_PORT, "server address/port identity mismatch"
        assert role == EXPECTED_ROLE, "role identity mismatch"

    @classmethod
    def _verify_schema(cls):
        cur = cls.admin.cursor()
        present = {r[0] for r in cur.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_name = ANY(%s)",
            (list(TABLES),)).fetchall()}
        assert present == set(TABLES), f"migration 010 tables missing: {sorted(set(TABLES) - present)}"
        assert cur.execute("SELECT to_regclass('public.options_trade_number_seq') IS NOT NULL").fetchone()[0]
        assert cur.execute("SELECT to_regclass('public.options_one_open_position') IS NOT NULL").fetchone()[0]
        assert cur.execute("SELECT count(*) FROM pg_constraint WHERE conname = 'options_trade_closed_fields'"
                           ).fetchone()[0] == 1

    @classmethod
    def _verify_empty(cls):
        cur = cls.admin.cursor()
        counts = {t: cur.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES}
        assert all(v == 0 for v in counts.values()), f"records present in options tables: {counts}"

    # ---- repository and workflow helpers ---------------------------------------------------------
    def repo(self):
        return PostgresOptionsPaperRepository(_connect)

    def admit_through_workflow(self, repo):
        """Real pipeline: underlying assessment, chain evaluation, sizing, admission through the service."""
        cfg = synthetic_test_config()
        t = pl.run_workflow(
            bars=_bars(BULL_CLOSES), chain=[eng.ChainRow(CE, _quote(CE, "50.00", "50.10"))], spot=SPOT, now=NOW,
            ledger=OptionsPaperService(repo), stop=ManualStop(Decimal("45"), "SYNTHETIC_TEST", NOW, SYMBOL),
            target=None, max_stop_age_seconds=cfg.stop_freshness_seconds, settings=cfg.risk_settings,
            bounds=cfg.risk_bounds, cost_per_lot=cfg.cost_per_lot,
        )
        self.track(trace_id=t.trace_id, trade_id=t.paper_trade_id)
        return t

    def open_trade(self):
        repo = self.repo()
        t = self.admit_through_workflow(repo)
        self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
        return repo, t.paper_trade_id, t.trace_id

    def count_rows(self, sql, params):
        return self.admin.cursor().execute(sql, params).fetchone()[0]


@unittest.skipUnless(LIVE, SKIP_REASON)
class CandidatePersistenceTests(_LiveBase):
    def test_candidate_persists_retrieves_and_updates(self):
        trace = "itest-cand-001"
        self.track(trace_id=trace)
        self.repo().put_candidate(trace, _candidate(reason_detail="first"))
        got = self.repo().get_candidate(trace)
        self.assertEqual(got["status"], "ADMITTED")
        self.assertEqual(got["reason_detail"], "first")
        self.repo().put_candidate(trace, _candidate(status="REJECTED", reason_code="NO_SUITABLE_CANDIDATE",
                                                    reason_detail="second"))
        updated = self.repo().get_candidate(trace)  # fresh connection each call
        self.assertEqual(updated["status"], "REJECTED")
        self.assertEqual(updated["reason_code"], "NO_SUITABLE_CANDIDATE")
        self.assertIn(trace, [c["trace_id"] for c in self.repo().list_candidates()])


@unittest.skipUnless(LIVE, SKIP_REASON)
class AtomicAdmissionTests(_LiveBase):
    def test_successful_admission_commits_candidate_trade_and_entry_together(self):
        trade_id, trace = "PAPER-IT-001", "itest-adm-001"
        self.track(trace_id=trace, trade_id=trade_id)
        uow = self.repo().begin_admission()
        uow.put_candidate(trace, _candidate(trade_id))
        uow.put_trade(trade_id, _trade(trade_id, trace))
        uow.append_event(f"{trade_id}:ENTRY", {"event": "ENTRY", "trace_id": trace, "trade_id": trade_id})
        uow.commit()
        fresh = self.repo()
        self.assertEqual(fresh.get_candidate(trace)["paper_trade_id"], trade_id)
        self.assertEqual(fresh.get_trade(trade_id)["trace_id"], trace)
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_trade_events WHERE event = 'ENTRY' "
                                         "AND trace_id = %s", (trace,)), 1)

    def _assert_nothing_persisted(self, trace, trade_id):
        fresh = self.repo()
        self.assertIsNone(fresh.get_candidate(trace), "candidate leaked from a rolled-back admission")
        self.assertIsNone(fresh.get_trade(trade_id), "trade leaked from a rolled-back admission")
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_trade_events WHERE trace_id = %s", (trace,)),
                         0, "ENTRY event leaked from a rolled-back admission")

    def test_rollback_when_candidate_update_fails(self):
        trace, trade_id = "itest-adm-cand", "PAPER-IT-CAND"
        self.track(trace_id=trace, trade_id=trade_id)
        uow = self.repo().begin_admission()
        with self.assertRaises(DatabaseUnavailable):
            uow.put_candidate(trace, _candidate(trade_id, status="BOGUS_STATUS"))  # real CHECK violation
        uow.rollback()
        self._assert_nothing_persisted(trace, trade_id)

    def test_rollback_when_trade_insertion_fails_after_candidate_write(self):
        trace, trade_id = "itest-adm-trade", "PAPER-IT-TRD"
        self.track(trace_id=trace, trade_id=trade_id)
        uow = self.repo().begin_admission()
        uow.put_candidate(trace, _candidate(trade_id))
        with self.assertRaises(DatabaseUnavailable):
            uow.put_trade(trade_id, _trade(trade_id, trace, lots=0))  # real CHECK violation: lots > 0
        uow.rollback()
        self._assert_nothing_persisted(trace, trade_id)

    def test_rollback_when_candidate_to_trade_link_fails(self):
        trace, trade_id = "itest-adm-link", "PAPER-IT-LNK"
        self.track(trace_id=trace, trade_id=trade_id)
        uow = self.repo().begin_admission()
        uow.put_candidate(trace, _candidate(trade_id))
        with self.assertRaises(DatabaseUnavailable):
            uow.put_trade(trade_id, _trade(trade_id, "itest-no-such-candidate"))  # real FK violation
        uow.rollback()
        self._assert_nothing_persisted(trace, trade_id)

    def test_rollback_when_entry_event_insertion_fails(self):
        trace, trade_id = "itest-adm-entry", "PAPER-IT-ENT"
        self.track(trace_id=trace, trade_id=trade_id)
        uow = self.repo().begin_admission()
        uow.put_candidate(trace, _candidate(trade_id))
        uow.put_trade(trade_id, _trade(trade_id, trace))
        with self.assertRaises(DatabaseUnavailable):
            # The journal's trade_id column comes from the key prefix, so the key names a trade that does not exist.
            uow.append_event(f"{MISSING_TRADE}:ENTRY", {"event": "ENTRY", "trace_id": trace, "trade_id": MISSING_TRADE})
        uow.rollback()
        self._assert_nothing_persisted(trace, trade_id)

    def test_rollback_when_backend_dies_before_commit(self):
        # Real failure at commit: the backend is terminated after every write, before COMMIT.
        trace, trade_id = "itest-adm-commit", "PAPER-IT-COM"
        self.track(trace_id=trace, trade_id=trade_id)
        uow = self.repo().begin_admission()
        uow.put_candidate(trace, _candidate(trade_id))
        uow.put_trade(trade_id, _trade(trade_id, trace))
        uow.append_event(f"{trade_id}:ENTRY", {"event": "ENTRY", "trace_id": trace, "trade_id": trade_id})
        self.admin.cursor().execute("SELECT pg_terminate_backend(%s)", (uow._conn.info.backend_pid,)).fetchone()
        with self.assertRaises(DatabaseUnavailable):
            uow.commit()
        self._assert_nothing_persisted(trace, trade_id)

    def test_workflow_admission_creates_exactly_one_trade_and_one_entry(self):
        t = self.admit_through_workflow(self.repo())
        self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_paper_trades WHERE trace_id = %s",
                                         (t.trace_id,)), 1)
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_trade_events WHERE trace_id = %s "
                                         "AND event = 'ENTRY'", (t.trace_id,)), 1)

    def test_duplicate_admission_is_prevented_against_persisted_history(self):
        repo = self.repo()
        first = self.admit_through_workflow(repo)
        self.assertEqual(first.status, pl.STATUS_ADMITTED, first.reason_detail)
        # Same inputs give the same trace id; the duplicate check must read the database, not a fresh in-memory ledger.
        second = self.admit_through_workflow(self.repo())
        self.assertEqual(second.trace_id, first.trace_id)
        self.assertEqual(second.status, pl.STATUS_DUPLICATE)
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_paper_trades", ()), 1)
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_trade_events WHERE event = 'ENTRY'", ()), 1)

    def test_open_position_constraint_refuses_a_second_open_trade(self):
        trace_a, trace_b = "itest-open-a", "itest-open-b"
        trade_a, trade_b = "PAPER-IT-OA", "PAPER-IT-OB"
        self.track(trace_id=trace_a, trade_id=trade_a)
        self.track(trace_id=trace_b, trade_id=trade_b)
        repo = self.repo()
        uow = repo.begin_admission()
        uow.put_candidate(trace_a, _candidate(trade_a))
        uow.put_trade(trade_a, _trade(trade_a, trace_a))
        uow.commit()
        uow = repo.begin_admission()
        uow.put_candidate(trace_b, _candidate(trade_b))
        with self.assertRaises(DatabaseUnavailable):
            uow.put_trade(trade_b, _trade(trade_b, trace_b))  # real UNIQUE violation: options_one_open_position
        uow.rollback()
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_paper_trades WHERE status = 'OPEN'", ()), 1)
        self.assertIsNone(self.repo().get_trade(trade_b))


@unittest.skipUnless(LIVE, SKIP_REASON)
class AtomicExitTests(_LiveBase):
    def test_stop_exit_commits_trade_closure_and_exit_event_together(self):
        _, trade_id, _ = self.open_trade()
        result = OptionsPaperService(self.repo()).mark(Decimal("44"), NOW + timedelta(minutes=2))
        self.assertIsNotNone(result)
        self.assertEqual(result.exit_reason, "STOP_PREMIUM")
        self.assertEqual(self.repo().get_trade(trade_id)["status"], "CLOSED")
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_trade_events WHERE event = 'EXIT' "
                                         "AND trade_id = %s", (trade_id,)), 1)

    def test_target_exit_commits_and_records_reason(self):
        cfg = synthetic_test_config()
        repo = self.repo()
        t = pl.run_workflow(
            bars=_bars(BULL_CLOSES), chain=[eng.ChainRow(CE, _quote(CE, "50.00", "50.10"))], spot=SPOT, now=NOW,
            ledger=OptionsPaperService(repo), stop=ManualStop(Decimal("45"), "SYNTHETIC_TEST", NOW, SYMBOL),
            target=TargetInput(Decimal("56"), "SYNTHETIC_TEST"), max_stop_age_seconds=cfg.stop_freshness_seconds,
            settings=cfg.risk_settings, bounds=cfg.risk_bounds, cost_per_lot=cfg.cost_per_lot,
        )
        self.track(trace_id=t.trace_id, trade_id=t.paper_trade_id)
        self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
        result = OptionsPaperService(self.repo()).mark(Decimal("56.50"), NOW + timedelta(minutes=2))
        self.assertEqual(result.exit_reason, "TARGET_PREMIUM")
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_trade_events WHERE event = 'EXIT' "
                                         "AND trade_id = %s", (t.paper_trade_id,)), 1)

    def test_end_of_day_exit_commits(self):
        _, trade_id, _ = self.open_trade()
        # NOW is 15:30 IST, which is past the 15:20 cutoff; the mark is one minute later and still past it.
        result = OptionsPaperService(self.repo()).mark(Decimal("50.50"), NOW + timedelta(minutes=1),
                                                       eod_time=time(15, 20))
        self.assertEqual(result.exit_reason, "EOD_CUTOFF")
        self.assertEqual(self.repo().get_trade(trade_id)["status"], "CLOSED")

    def test_rollback_when_trade_closure_fails(self):
        _, trade_id, _ = self.open_trade()
        repo = self.repo()
        open_rec = repo.get_trade(trade_id)
        uow = repo.begin_exit()
        with self.assertRaises(DatabaseUnavailable):
            uow.put_trade(trade_id, _closed(open_rec, exit_time=None))  # real CHECK violation: closed needs exit_time
        uow.rollback()
        self.assertEqual(self.repo().get_trade(trade_id)["status"], "OPEN")
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_trade_events WHERE event = 'EXIT' "
                                         "AND trade_id = %s", (trade_id,)), 0)

    def test_rollback_when_exit_event_insertion_fails(self):
        _, trade_id, trace = self.open_trade()
        repo = self.repo()
        open_rec = repo.get_trade(trade_id)
        uow = repo.begin_exit()
        uow.put_trade(trade_id, _closed(open_rec))
        with self.assertRaises(DatabaseUnavailable):
            uow.append_event(f"{MISSING_TRADE}:EXIT", {"event": "EXIT", "trace_id": trace, "trade_id": MISSING_TRADE})
        uow.rollback()
        self.assertEqual(self.repo().get_trade(trade_id)["status"], "OPEN",
                         "trade closure must roll back with the failed EXIT event")

    def test_rollback_when_backend_dies_before_exit_commit(self):
        _, trade_id, trace = self.open_trade()
        repo = self.repo()
        open_rec = repo.get_trade(trade_id)
        uow = repo.begin_exit()
        uow.put_trade(trade_id, _closed(open_rec))
        uow.append_event(f"{trade_id}:EXIT", {"event": "EXIT", "trace_id": trace, "trade_id": trade_id})
        self.admin.cursor().execute("SELECT pg_terminate_backend(%s)", (uow._conn.info.backend_pid,)).fetchone()
        with self.assertRaises(DatabaseUnavailable):
            uow.commit()
        self.assertEqual(self.repo().get_trade(trade_id)["status"], "OPEN")
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_trade_events WHERE event = 'EXIT' "
                                         "AND trade_id = %s", (trade_id,)), 0)

    def test_retry_after_failed_exit_succeeds_exactly_once(self):
        _, trade_id, trace = self.open_trade()
        repo = self.repo()
        open_rec = repo.get_trade(trade_id)
        uow = repo.begin_exit()
        uow.put_trade(trade_id, _closed(open_rec))
        with self.assertRaises(DatabaseUnavailable):
            uow.append_event(f"{MISSING_TRADE}:EXIT", {"event": "EXIT", "trace_id": trace, "trade_id": MISSING_TRADE})
        uow.rollback()
        self.assertIsNotNone(OptionsPaperService(self.repo()).mark(Decimal("44"), NOW + timedelta(minutes=2)))
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_trade_events WHERE event = 'EXIT' "
                                         "AND trade_id = %s", (trade_id,)), 1)

    def test_repeated_exit_attempts_do_not_duplicate_closure(self):
        _, trade_id, _ = self.open_trade()
        svc = OptionsPaperService(self.repo())
        self.assertIsNotNone(svc.mark(Decimal("44"), NOW + timedelta(minutes=2)))
        self.assertIsNone(OptionsPaperService(self.repo()).mark(Decimal("43"), NOW + timedelta(minutes=3)))
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_trade_events WHERE event = 'EXIT' "
                                         "AND trade_id = %s", (trade_id,)), 1)

    def test_duplicate_exit_event_key_with_same_payload_is_not_written_twice(self):
        repo = self.repo()
        _, trade_id, trace = self.open_trade()
        key = f"{trade_id}:EXIT"
        record = {"event": "EXIT", "trade_id": trade_id, "trace_id": trace}
        uow = repo.begin_exit()
        self.assertTrue(uow.append_event(key, record))
        uow.commit()
        uow = self.repo().begin_exit()
        self.assertFalse(uow.append_event(key, record))
        uow.rollback()
        self.assertEqual(self.count_rows("SELECT count(*) FROM options_trade_events WHERE event_key = %s", (key,)), 1)


@unittest.skipUnless(LIVE, SKIP_REASON)
class RestartAndReportTests(_LiveBase):
    def test_restart_restores_open_position_and_history_from_persisted_data(self):
        _, trade_id, trace = self.open_trade()
        # A brand-new service and repository read only what the database holds.
        restarted = OptionsPaperService(self.repo())
        self.assertIsNotNone(restarted.open)
        self.assertEqual(restarted.open.trade_id, trade_id)
        self.assertEqual(restarted.trade_count, 1)
        # The journal's trade id lives in the event key (and its trade_id column), not in the payload.
        events = [e["event"] for e in self.repo().list_events() if e["key"] == f"{trade_id}:ENTRY"]
        self.assertIn("ENTRY", events)

    def test_restart_then_exit_closes_once_and_daily_report_is_consistent(self):
        _, trade_id, _ = self.open_trade()
        self.assertIsNotNone(OptionsPaperService(self.repo()).mark(Decimal("44"), NOW + timedelta(minutes=2)))
        report = OptionsPaperService(self.repo()).daily_report(NOW.date().isoformat())
        self.assertTrue(report["journal_consistent"], report["journal_problems"])
        self.assertEqual(report["trades_closed"], 1)
        self.assertIsNotNone(report["realised_net_pnl"])


if __name__ == "__main__":
    unittest.main()
