"""PostgreSQL options repository tested with a FAKE connection only.

These tests check statement shape, parameterisation, transaction boundaries, error mapping
and row normalisation. They do NOT prove the SQL runs on PostgreSQL. Real-database
integration is untested: no approved isolated database exists and migration 010 is not applied.
"""

import unittest
from datetime import datetime, timezone
from decimal import Decimal

from src.options_paper.postgres_repository import DatabaseUnavailable, PostgresOptionsPaperRepository
from src.options_paper.repository import DuplicateKeyError


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.conn.statements.append((sql, params))
        if self.conn.fail_on is not None and self.conn.fail_on in sql:
            raise RuntimeError("simulated statement failure")
        self.conn.last_sql = sql

    def fetchone(self):
        return self.conn.next_one.pop(0) if self.conn.next_one else None

    def fetchall(self):
        out, self.conn.next_all = self.conn.next_all, []
        return out


class FakeConnection:
    def __init__(self, fail_on=None, connect_error=None):
        self.statements = []
        self.next_one = []
        self.next_all = []
        self.fail_on = fail_on
        self.connect_error = connect_error
        self.commits = 0
        self.rollbacks = 0
        self.closed = False
        self.last_sql = None

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


def _repo(conn):
    def connect():
        if conn.connect_error:
            raise conn.connect_error
        return conn
    return PostgresOptionsPaperRepository(connect)


TRADE = {
    "trade_id": "PAPER-00001", "trace_id": "OPT-abc", "symbol": "SYNTH_CE", "option_type": "CE",
    "status": "OPEN", "entry_time": "2030-01-04T10:00:00+00:00", "entry_premium": "50.05",
    "stop_premium": "45", "stop_source": "SYNTHETIC_TEST", "stop_set_at": "2030-01-04T10:00:00+00:00",
    "target_premium": None, "target_source": None, "lots": 14, "quantity": 140, "multiplier": "1",
    "cost_tx": "10", "cost_slip": "5", "last_mark_at": None, "exit_time": None, "exit_premium": None,
    "exit_reason": None, "net_pnl": None,
}


class ConnectionAndTransactionTests(unittest.TestCase):
    def test_connection_failure_maps_to_database_unavailable(self):
        conn = FakeConnection(connect_error=OSError("refused"))
        with self.assertRaises(DatabaseUnavailable):
            _repo(conn).list_trades()
        self.assertEqual(conn.statements, [])

    def test_successful_write_commits_and_closes(self):
        conn = FakeConnection()
        _repo(conn).put_trade("PAPER-00001", TRADE)
        self.assertEqual(conn.commits, 1)
        self.assertEqual(conn.rollbacks, 0)
        self.assertTrue(conn.closed)

    def test_statement_failure_rolls_back_and_maps_error(self):
        conn = FakeConnection(fail_on="INSERT INTO options_paper_trades")
        with self.assertRaises(DatabaseUnavailable):
            _repo(conn).put_trade("PAPER-00001", TRADE)
        self.assertEqual(conn.rollbacks, 1)
        self.assertEqual(conn.commits, 0)
        self.assertTrue(conn.closed)

    def test_ping_success(self):
        conn = FakeConnection()
        conn.next_one = [(1,)]
        self.assertTrue(_repo(conn).ping())


class ParameterisationTests(unittest.TestCase):
    def test_values_are_bound_not_interpolated(self):
        conn = FakeConnection()
        hostile = "x'); DROP TABLE options_candidates; --"
        _repo(conn).put_candidate("OPT-1", {"status": "BLOCKED", "reason_detail": hostile})
        sql, params = conn.statements[-1]
        self.assertNotIn(hostile, sql)
        self.assertIn(hostile, params)
        self.assertIn("%s", sql)

    def test_trade_insert_binds_every_column(self):
        conn = FakeConnection()
        _repo(conn).put_trade("PAPER-00001", TRADE)
        sql, params = conn.statements[-1]
        self.assertEqual(len(params), 22)
        self.assertEqual(sql.count("%s"), 22)

    def test_trade_number_uses_database_sequence(self):
        conn = FakeConnection()
        conn.next_one = [(7,)]
        self.assertEqual(_repo(conn).next_trade_number(), 7)
        self.assertIn("options_trade_number_seq", conn.statements[-1][0])


class JournalTests(unittest.TestCase):
    def test_new_event_inserted_once(self):
        conn = FakeConnection()
        conn.next_one = [(1,)]  # RETURNING seq
        self.assertTrue(_repo(conn).append_event("PAPER-00001:ENTRY", {"event": "ENTRY", "trace_id": "OPT-1"}))
        self.assertIn("ON CONFLICT (event_key) DO NOTHING", conn.statements[-1][0])

    def test_identical_replay_returns_false(self):
        conn = FakeConnection()
        conn.next_one = [None, ({"event": "ENTRY", "trace_id": "OPT-1"},)]
        self.assertFalse(_repo(conn).append_event("PAPER-00001:ENTRY", {"event": "ENTRY", "trace_id": "OPT-1"}))

    def test_conflicting_replay_raises_and_rolls_back(self):
        conn = FakeConnection()
        conn.next_one = [None, ({"event": "ENTRY", "trace_id": "OPT-1", "quantity": 1},)]
        with self.assertRaises(DuplicateKeyError):
            _repo(conn).append_event("PAPER-00001:ENTRY", {"event": "ENTRY", "trace_id": "OPT-1", "quantity": 2})
        self.assertEqual(conn.rollbacks, 1)


class RowNormalisationTests(unittest.TestCase):
    def test_open_trade_rows_return_strings_like_the_service_expects(self):
        conn = FakeConnection()
        ts = datetime(2030, 1, 4, 10, 0, tzinfo=timezone.utc)
        row = (
            "PAPER-00001", "OPT-abc", "SYNTH_CE", "CE", "OPEN", ts, Decimal("50.0500"), Decimal("45"),
            "SYNTHETIC_TEST", ts, None, None, 14, 140, Decimal("1"), Decimal("10"), Decimal("5"),
            None, None, None, None, None,
        )
        conn.next_one = [row]
        trade = _repo(conn).open_trade()
        self.assertEqual(trade["entry_time"], ts.isoformat())
        self.assertEqual(trade["entry_premium"], "50.0500")
        self.assertIsNone(trade["target_premium"])
        self.assertIsInstance(trade["quantity"], int)


if __name__ == "__main__":
    unittest.main()
