"""P0.2 containment tests: pure fakes and mocks only. No database, no .env, no network.

Covers: identity is verified before any application write; each bar's gap and observation share one
transaction; a database failure never writes a HALTED status; recovery is idempotent; the daily report
CLI refuses without an approved target; the dry run reaches only the approved test connection; the
session CLI refuses without an approved target.
"""

from __future__ import annotations

import ast
import contextlib
import io
import os
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import psycopg

from src.market_data.models import VOLUME_UNAVAILABLE
from src.market_data.session import IST
from src.monitoring import paper_session_cli
from src.monitoring.db_target import IDENTITY_SQL, DbTargetError, verify_connection_identity
from src.monitoring.paper_session import (
    STATUS_HALTED_DATABASE,
    STATUS_HALTED_INTEGRITY,
    STATUS_RUNNING,
    STATUS_WAITING_FOR_FEED,
    PaperSession,
    SessionRefused,
    SessionWindow,
    record_gap,
)
from src.monitoring.paper_test_connection import PAPER_TEST_TARGET
from src.paper_trading.daily_report_cli import main as report_main
from src.paper_trading.errors import PaperTradingPersistenceError
from src.paper_trading.feed_gate import STATUS_BLOCKED, GatedOutcome

ROOT = Path(__file__).resolve().parents[1]
SESSION = date(2026, 12, 7)
OPEN_AT = datetime(2026, 12, 7, 9, 15, tzinfo=IST)
PAPER_TEST = ("paper_test", "127.0.0.1", 55432)
TRADING_DESK = ("trading_desk", "127.0.0.1", 5432)


def _window():
    return SessionWindow(
        session_date=SESSION,
        open_at=OPEN_AT,
        close_at=datetime(2026, 12, 7, 15, 30, tzinfo=IST),
        eod_cutoff_at=datetime(2026, 12, 7, 15, 20, tzinfo=IST),
    )


def _row(minute):
    t = OPEN_AT + timedelta(minutes=minute)
    return (t, Decimal("100"), Decimal("101"), Decimal("99"), Decimal("100"), 0,
            VOLUME_UNAVAILABLE, "DETERMINISTIC_TEST_DATA", True)


class _FakeConnection:
    """Records every statement and transaction event. Nothing leaves the process."""

    def __init__(self, *, identity=PAPER_TEST, bar_minutes=(), gap_rowcount=1, fail_on=None,
                 identity_error=False):
        self.identity = identity
        self.bar_rows = [_row(m) for m in bar_minutes]
        self.gap_rowcount = gap_rowcount
        self.fail_on = fail_on
        self.identity_error = identity_error
        self.statements = []
        self.events = []
        self.autocommit = True

    def cursor(self):
        return _FakeCursor(self)

    @contextlib.contextmanager
    def transaction(self):
        self.events.append("BEGIN")
        try:
            yield self
        except BaseException:
            self.events.append("ROLLBACK")
            raise
        self.events.append("COMMIT")


class _FakeCursor:
    def __init__(self, conn):
        self.conn = conn
        self.rowcount = 0
        self._rows = []

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def execute(self, sql, params=None):
        conn = self.conn
        conn.statements.append(sql)
        if conn.fail_on and conn.fail_on in sql:
            raise psycopg.OperationalError("simulated connection failure")
        self.rowcount = 1
        if IDENTITY_SQL in sql:
            if conn.identity_error:
                raise psycopg.OperationalError("simulated identity failure")
            self._rows = [conn.identity]
        elif "FROM market_bars" in sql:
            self._rows = conn.bar_rows
        elif "INSERT INTO paper_feed_incidents" in sql:
            conn.events.append("GAP")
            self.rowcount = conn.gap_rowcount
            self._rows = []
        elif "count(*) FROM paper_positions" in sql:
            self._rows = [(0,)]
        else:
            self._rows = []

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class _Runner:
    """Stands in for PostgresPaperRunner. ``script`` gives one result per call: an outcome or an exception."""

    def __init__(self, conn, script=()):
        self.conn = conn
        self.script = list(script)
        self.calls = 0

    @property
    def connection(self):
        return self.conn

    def load_state(self, session_date):
        return SimpleNamespace(last_bar_time=None), None

    def process_observation(self, bar):
        self.conn.events.append("RUNNER")
        self.calls += 1
        result = self.script.pop(0) if self.script else SimpleNamespace(status="PROCESSED")
        if isinstance(result, BaseException):
            raise result
        return result


def _session(conn, runner):
    now = OPEN_AT + timedelta(minutes=30)
    return PaperSession(connection=conn, runner=runner, window=_window(), clock=lambda: now,
                        target=PAPER_TEST_TARGET)


class RunnerConnectionIdentityTests(unittest.TestCase):
    def test_runner_and_session_sharing_one_connection_are_accepted(self):
        conn = _FakeConnection()
        session = _session(conn, _Runner(conn))
        self.assertIs(session._runner.connection, conn)
        self.assertEqual(conn.statements, [])  # construction itself touches no database

    def test_runner_on_another_connection_is_rejected_before_any_write(self):
        verified = _FakeConnection(bar_minutes=(0,))
        other = _FakeConnection(bar_minutes=(0,))  # same paper_test identity, different connection
        runner = _Runner(other)
        with self.assertRaises(SessionRefused) as ctx:
            _session(verified, runner)
        self.assertEqual(ctx.exception.reason_code, "RUNNER_CONNECTION_MISMATCH")
        self.assertEqual(verified.statements, [])
        self.assertEqual(other.statements, [])
        self.assertEqual(runner.calls, 0)

    def test_runner_without_a_connection_attribute_is_rejected(self):
        conn = _FakeConnection()
        bare = SimpleNamespace(process_observation=lambda bar: None)
        with self.assertRaises(SessionRefused) as ctx:
            PaperSession(connection=conn, runner=bare, window=_window(), clock=lambda: OPEN_AT,
                         target=PAPER_TEST_TARGET)
        self.assertEqual(ctx.exception.reason_code, "RUNNER_CONNECTION_MISMATCH")
        self.assertEqual(conn.statements, [])

    def test_real_runner_exposes_the_connection_it_writes_through(self):
        from src.paper_trading.runner import PostgresPaperRunner
        conn = _FakeConnection()
        self.assertIs(PostgresPaperRunner(conn).connection, conn)

    def test_real_runner_on_another_connection_is_rejected(self):
        from src.paper_trading.runner import PostgresPaperRunner
        verified = _FakeConnection()
        with self.assertRaises(SessionRefused):
            PaperSession(connection=verified, runner=PostgresPaperRunner(_FakeConnection()), window=_window(),
                         clock=lambda: OPEN_AT, target=PAPER_TEST_TARGET)
        self.assertEqual(verified.statements, [])


class IdentityBeforeWriteTests(unittest.TestCase):
    def test_wrong_database_is_refused_by_the_verifier(self):
        with self.assertRaises(DbTargetError):
            verify_connection_identity(_FakeConnection(identity=TRADING_DESK), PAPER_TEST_TARGET)

    def test_identity_query_failure_is_refused(self):
        with self.assertRaises(DbTargetError):
            verify_connection_identity(_FakeConnection(identity_error=True), PAPER_TEST_TARGET)

    def test_matching_identity_is_accepted_by_the_verifier(self):
        verify_connection_identity(_FakeConnection(), PAPER_TEST_TARGET)

    def test_step_refuses_mismatch_before_any_write(self):
        conn = _FakeConnection(identity=TRADING_DESK, bar_minutes=(0, 1))
        runner = _Runner(conn)
        result = _session(conn, runner).step()
        self.assertEqual(result.status, STATUS_HALTED_INTEGRITY)
        self.assertEqual(runner.calls, 0)
        self.assertEqual(conn.statements, [IDENTITY_SQL])
        self.assertEqual(conn.events, [])

    def test_preflight_refuses_mismatch_before_any_other_read_or_write(self):
        conn = _FakeConnection(identity=TRADING_DESK)
        with self.assertRaises(SessionRefused) as ctx:
            _session(conn, _Runner(conn)).preflight()
        self.assertEqual(ctx.exception.reason_code, "IDENTITY_REFUSED")
        self.assertEqual(conn.statements, [IDENTITY_SQL])

    def test_identity_is_verified_once_for_a_matching_session(self):
        conn = _FakeConnection(bar_minutes=(0, 1))
        session = _session(conn, _Runner(conn))
        self.assertEqual(session.step().status, STATUS_RUNNING)
        self.assertEqual(session.step().status, STATUS_RUNNING)
        self.assertEqual(conn.statements.count(IDENTITY_SQL), 1)


class BarAndGapTransactionTests(unittest.TestCase):
    def test_gap_and_its_bar_commit_in_one_transaction(self):
        conn = _FakeConnection(bar_minutes=(0, 3))  # 09:16 and 09:17 missing
        result = _session(conn, _Runner(conn)).step()
        self.assertEqual(result.status, STATUS_RUNNING)
        self.assertEqual(result.gaps_recorded, 1)
        self.assertEqual(conn.events,
                         ["BEGIN", "RUNNER", "COMMIT", "BEGIN", "GAP", "RUNNER", "COMMIT"])

    def test_failed_observation_rolls_back_its_gap(self):
        conn = _FakeConnection(bar_minutes=(0, 3))
        runner = _Runner(conn, script=[SimpleNamespace(status="PROCESSED"),
                                       PaperTradingPersistenceError("simulated")])
        result = _session(conn, runner).step()
        self.assertEqual(result.status, STATUS_HALTED_DATABASE)
        self.assertEqual(result.gaps_recorded, 0)
        self.assertEqual(conn.events,
                         ["BEGIN", "RUNNER", "COMMIT", "BEGIN", "GAP", "RUNNER", "ROLLBACK"])

    def test_gap_insert_failure_halts_before_its_bar_reaches_the_runner(self):
        conn = _FakeConnection(bar_minutes=(0, 3), fail_on="INSERT INTO paper_feed_incidents")
        runner = _Runner(conn)
        result = _session(conn, runner).step()
        self.assertEqual(result.status, STATUS_HALTED_DATABASE)
        self.assertEqual(runner.calls, 1)  # only the first, gap-free bar reached the runner
        self.assertEqual(conn.events, ["BEGIN", "RUNNER", "COMMIT", "BEGIN", "ROLLBACK"])

    def test_gated_observation_commits_its_gap_with_the_block(self):
        gated = GatedOutcome(status=STATUS_BLOCKED, observation_time=OPEN_AT,
                             reason_code="FEED_UNHEALTHY", detail="simulated")
        conn = _FakeConnection(bar_minutes=(0, 3))
        runner = _Runner(conn, script=[SimpleNamespace(status="PROCESSED"), gated])
        result = _session(conn, runner).step()
        self.assertEqual(result.status, STATUS_WAITING_FOR_FEED)
        self.assertEqual(result.gaps_recorded, 1)
        self.assertEqual(conn.events[-2:], ["RUNNER", "COMMIT"])

    def test_database_failure_writes_no_halted_marker_and_touches_no_run_state(self):
        conn = _FakeConnection(bar_minutes=(0,))
        runner = _Runner(conn, script=[psycopg.OperationalError("simulated outage")])
        result = _session(conn, runner).step()
        self.assertEqual(result.status, STATUS_HALTED_DATABASE)
        self.assertFalse(any("paper_runner_state" in sql for sql in conn.statements))

    def test_recovery_after_a_gap_already_recorded_is_idempotent(self):
        conn = _FakeConnection(bar_minutes=(0, 3), gap_rowcount=0)  # ON CONFLICT DO NOTHING
        result = _session(conn, _Runner(conn)).step()
        self.assertEqual(result.status, STATUS_RUNNING)
        self.assertEqual(result.gaps_recorded, 0)
        self.assertEqual(conn.events,
                         ["BEGIN", "RUNNER", "COMMIT", "BEGIN", "GAP", "RUNNER", "COMMIT"])


class RecordGapTests(unittest.TestCase):
    def test_newly_written_gap_is_reported_and_a_repeat_is_not(self):
        start, end = OPEN_AT + timedelta(minutes=1), OPEN_AT + timedelta(minutes=3)
        self.assertTrue(record_gap(_FakeConnection(gap_rowcount=1), _window(), start, end, after_bar=OPEN_AT))
        self.assertFalse(record_gap(_FakeConnection(gap_rowcount=0), _window(), start, end, after_bar=OPEN_AT))


class DailyReportContainmentTests(unittest.TestCase):
    def test_environment_dsn_is_ignored_and_nothing_connects(self):
        env = {"PAPER_REPORT_DSN": "host=127.0.0.1 port=5432 dbname=trading_desk user=svc password=unused"}
        err = io.StringIO()
        with mock.patch.dict(os.environ, env), mock.patch("psycopg.connect") as connect:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                rc = report_main(["--session", "2026-12-07"])
        self.assertEqual(rc, 2)
        connect.assert_not_called()
        self.assertNotIn("trading_desk", err.getvalue())

    def test_report_without_an_injected_connection_never_connects(self):
        with mock.patch("psycopg.connect") as connect, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            rc = report_main(["--session", "2026-12-07"])
        self.assertEqual(rc, 2)
        connect.assert_not_called()

    def test_persist_final_is_refused_before_any_database_access(self):
        conn = _FakeConnection()
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            rc = report_main(["--session", "2026-12-07", "--persist-final"], connection=conn)
        self.assertEqual(rc, 2)
        self.assertIn("persistence REFUSED", err.getvalue())
        self.assertEqual(conn.statements, [])


class DryRunContainmentTests(unittest.TestCase):
    PATH = ROOT / "scripts" / "paper_l1044" / "dry_run.py"

    def _tree(self):
        return ast.parse(self.PATH.read_text(encoding="utf-8"))

    def test_dry_run_never_calls_connect_directly(self):
        calls = [node for node in ast.walk(self._tree())
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                 and node.func.attr == "connect"]
        self.assertEqual(calls, [])

    def test_dry_run_reaches_the_database_only_through_the_approved_test_connection(self):
        imported = {alias.name for node in ast.walk(self._tree())
                    if isinstance(node, ast.ImportFrom) and node.module == "src.monitoring.paper_test_connection"
                    for alias in node.names}
        self.assertIn("connect_paper_test", imported)

    def test_dry_run_no_longer_reads_the_old_variable(self):
        constants = {node.value for node in ast.walk(self._tree())
                     if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        self.assertNotIn("PAPER_RUNNER_TEST_DSN", constants)


class SessionCliTargetTests(unittest.TestCase):
    CLOCK = datetime(2026, 12, 7, 9, 30, tzinfo=IST)

    def _run(self, conn, target):
        startup = SimpleNamespace(connection=conn, runner=_Runner(conn), close=lambda: None)
        out = io.StringIO()
        with mock.patch.object(paper_session_cli, "build_paper_runner_session", return_value=startup), \
                contextlib.redirect_stdout(out):
            rc = paper_session_cli.main(["--run", "--session-date", "2026-12-07"], clock=lambda: self.CLOCK,
                                        target=target, should_stop=lambda: True)
        return rc, out.getvalue()

    def test_no_approved_target_refuses_before_any_session_work(self):
        conn = _FakeConnection()
        rc, out = self._run(conn, None)
        self.assertEqual(rc, paper_session_cli.EXIT_CONFIG)
        self.assertIn("NO_APPROVED_TARGET", out)
        self.assertEqual(conn.statements, [])

    def test_wrong_identity_is_refused_by_the_session_with_no_write(self):
        conn = _FakeConnection(identity=TRADING_DESK, bar_minutes=(0,))
        rc, out = self._run(conn, PAPER_TEST_TARGET)
        self.assertEqual(rc, paper_session_cli.EXIT_HEALTH_OR_REFUSED)
        self.assertIn("IDENTITY_REFUSED", out)
        self.assertEqual(conn.statements, [IDENTITY_SQL])


if __name__ == "__main__":
    unittest.main()
