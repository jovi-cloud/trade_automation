"""CLI behaviour for PROVISIONAL and BLOCKED reports (L10.4.3 verification).

Database-backed; runs only against the disposable paper_test database
(PAPER_RUNNER_TEST_DSN). Proves that the CLI displays non-FINAL reports without
persisting them, and that --persist-final refuses them.
"""

import contextlib
import io
import os
import unittest
import uuid

from src.backtest.costs import PointCostModel
from src.paper_trading.daily_report_cli import main as cli_main
from src.paper_trading.daily_report import ReportConflictError, load_stored_final
from src.paper_trading.runner import PostgresPaperRunner
from tests import test_paper_feed_gate_integration as fg
from tests.test_paper_daily_report_integration import (
    _ids,
    _run_full,
    _scenario_bars,
    _signals_for,
)
from tests.test_paper_runner_integration import _connect

DSN = os.getenv("PAPER_RUNNER_TEST_DSN")


def _stored_count(conn, session):
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM paper_daily_reports WHERE session_date = %s", (session,))
        return cur.fetchone()[0]


def _run_cli(conn, argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()) as err:
        rc = cli_main(argv, connection=conn)
    return rc, out.getvalue(), err.getvalue()


@unittest.skipUnless(DSN, "set PAPER_RUNNER_TEST_DSN to the disposable paper_test database")
class DailyReportCliTests(unittest.TestCase):
    def setUp(self):
        self.conn = _connect()
        self.session = fg._pick_session(self.conn)
        self.ids = _ids(self.session)

    def tearDown(self):
        self.conn.close()

    def test_provisional_report_is_displayed_and_not_persisted(self):
        runner = PostgresPaperRunner(self.conn, cost_model=PointCostModel())
        for s in _signals_for(self.session, self.ids, "B"):
            runner.register_signal(s)
        bars = _scenario_bars(self.session)
        for b in bars[:18]:  # open position, session still ACTIVE
            runner.process_observation(b)
        self.assertEqual(_stored_count(self.conn, self.session), 0)

        rc, out, _ = _run_cli(self.conn, ["--session", self.session.isoformat()])
        self.assertEqual(rc, 0)
        self.assertIn("status: PROVISIONAL", out)
        self.assertEqual(_stored_count(self.conn, self.session), 0)

        rc, _, err = _run_cli(self.conn, ["--session", self.session.isoformat(), "--persist-final"])
        self.assertEqual(rc, 2)
        self.assertIn("persistence REFUSED", err)
        self.assertEqual(_stored_count(self.conn, self.session), 0)

        for b in bars[18:]:  # finish so the open-position slot is released
            runner.process_observation(b)
        runner.finalize_session(self.session, bars[-1])

    def test_blocked_report_is_displayed_and_not_persisted(self):
        _run_full(self.conn, self.session, _signals_for(self.session, self.ids, "B"))
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO paper_feed_incidents (incident_key, session_date, incident_kind, incident_type, "
                "started_at, status) VALUES (%s, %s, 'FEED_HEALTH', 'FEED_STALE', NOW(), 'OPEN')",
                (f"cli-blocked|{uuid.uuid4().hex}", self.session),
            )
        rc, out, _ = _run_cli(self.conn, ["--session", self.session.isoformat()])
        self.assertEqual(rc, 0)
        self.assertIn("status: BLOCKED", out)
        self.assertEqual(_stored_count(self.conn, self.session), 0)

        rc, _, err = _run_cli(self.conn, ["--session", self.session.isoformat(), "--persist-final"])
        self.assertEqual(rc, 2)
        self.assertIn("persistence REFUSED", err)
        self.assertEqual(_stored_count(self.conn, self.session), 0)

    @unittest.skip("P0.2: --persist-final is refused until an operational target is approved; refusal is covered in tests/test_paper_p02_containment.py")
    def test_persist_final_stores_once_repeats_without_duplicate_and_protects_conflict(self):
        _run_full(self.conn, self.session, _signals_for(self.session, self.ids, "B"))
        iso = self.session.isoformat()
        self.assertEqual(_stored_count(self.conn, self.session), 0)

        rc, _, err = _run_cli(self.conn, ["--session", iso, "--persist-final"])
        self.assertEqual(rc, 0)
        self.assertIn("newly written: True", err)
        self.assertEqual(_stored_count(self.conn, self.session), 1)
        stored = load_stored_final(self.conn, self.session)
        self.assertIsNotNone(stored)
        self.assertEqual(stored["status"], "FINAL")

        rc, _, err = _run_cli(self.conn, ["--session", iso, "--persist-final"])
        self.assertEqual(rc, 0)
        self.assertIn("newly written: False", err)
        self.assertEqual(_stored_count(self.conn, self.session), 1)
        self.assertEqual(load_stored_final(self.conn, self.session), stored)

        # A conflicting stored FINAL record must be refused and left unchanged.
        with self.conn.cursor() as cur:
            cur.execute(
                "UPDATE paper_daily_reports SET source_fingerprint = %s WHERE session_date = %s",
                ("0" * 64, self.session),
            )
        before = load_stored_final(self.conn, self.session)
        with self.assertRaises(ReportConflictError):
            _run_cli(self.conn, ["--session", iso, "--persist-final"])
        self.assertEqual(load_stored_final(self.conn, self.session), before)
        self.assertEqual(_stored_count(self.conn, self.session), 1)


if __name__ == "__main__":
    unittest.main()
