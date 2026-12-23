"""PostgreSQL integration tests for the L10.4.3 daily report.

These tests WRITE to the database, so they run only against the disposable paper_test database,
using the same guard as the other paper integration tests:

    PAPER_RUNNER_TEST_DSN="host=127.0.0.1 port=55432 dbname=paper_test user=... password=..."

Requires migrations 006 to 009 applied. Without the variable the class is skipped.

Deterministic scenario (index points, zero cost model, long signals, stop 10, target 50):
- A: signal 09:20. Entry 100. Minute 9 low 80 -> stop at 90. Net -10. Exit 09:24.
- B: signal 09:30. Entry 100. Minute 20 high 160 -> target at 150. Net +50. Exit 09:35.
- C: signal 10:00. Entry 100. Flat to the 15:10 end-of-day exit at open 100. Net 0 (breakeven).
Exit order is A, B, C. Multi-trade aggregates: net 40, wins 1, losses 1, breakeven 1, max drawdown 10.
"""

import hashlib
import os
import unittest
import uuid
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal

import psycopg

from src.backtest.costs import PointCostModel
from src.market_data.session import IST
from src.paper_trading.daily_report import (
    STATUS_BLOCKED,
    STATUS_FINAL,
    STATUS_INCOMPLETE,
    STATUS_PROVISIONAL,
    ReportConflictError,
    build_report,
    format_report,
    load_stored_final,
    persist_final_report,
    summarise_trades,
)
from src.paper_trading.errors import PaperTradingPersistenceError
from src.paper_trading.models import PaperSignal, PaperTradeResult
from src.paper_trading.repository import PostgresPaperTradeRepository
from src.paper_trading.runner import PostgresPaperRunner
from tests import test_paper_feed_gate_integration as fg
from tests.test_paper_runner_integration import _bar, _connect

DSN = os.getenv("PAPER_RUNNER_TEST_DSN")
LAST_MINUTE = 355  # 15:10, the end-of-day exit bar
TRADING_TABLES = ("paper_signals", "paper_signal_decisions", "paper_feed_incidents", "paper_positions",
                  "paper_trade_events", "paper_runner_state", "paper_shadow_trades")


def _ts(session, minute):
    return datetime(session.year, session.month, session.day, 9, 15, tzinfo=IST) + timedelta(minutes=minute)


def _scenario_bars(session):
    bars = [_bar(session, m, 100, 101, 99, 100) for m in range(0, LAST_MINUTE + 1)]
    bars[9] = _bar(session, 9, 100, 100, 80, 85)      # A stop
    bars[20] = _bar(session, 20, 100, 160, 99, 150)   # B target
    return bars


def _signal(session, sid, minute):
    return PaperSignal(
        signal_id=sid, session_date=session, direction="LONG", signal_time=_ts(session, minute),
        stop_distance_points=Decimal("10"), target_distance_points=Decimal("50"),
    )


def _ids(session):
    tag = uuid.uuid4().hex[:8]
    return {"A": f"A-{tag}", "B": f"B-{tag}", "C": f"C-{tag}"}


def _signals_for(session, ids, names):
    minute = {"A": 5, "B": 15, "C": 45}
    return [_signal(session, ids[n], minute[n]) for n in names]


def _runner(conn):
    return PostgresPaperRunner(conn, cost_model=PointCostModel())


def _run_full(conn, session, signals, bars=None):
    """Register signals, process every bar, and finalise the session (no feed gate)."""
    bars = bars or _scenario_bars(session)
    runner = _runner(conn)
    for s in signals:
        runner.register_signal(s)
    for b in bars:
        runner.process_observation(b)
    runner.finalize_session(session, bars[-1])
    return runner


def _snapshot(conn):
    out = {}
    with conn.cursor() as cur:
        for t in TRADING_TABLES:
            cur.execute(f"SELECT count(*), md5(coalesce(string_agg(x::text, '|' ORDER BY x::text), '')) FROM {t} x")
            out[t] = cur.fetchone()
    return out


@unittest.skipUnless(DSN, "set PAPER_RUNNER_TEST_DSN to the disposable paper_test database")
class DailyReportIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.conn = _connect()
        self.session = fg._pick_session(self.conn)
        self.ids = _ids(self.session)

    def tearDown(self):
        self.conn.close()

    # 1. empty session
    def test_empty_completed_session(self):
        _run_full(self.conn, self.session, [])
        r = build_report(self.conn, self.session)
        self.assertEqual(r.status, STATUS_FINAL, r.blockers)
        self.assertEqual(r.summary.completed_trades, 0)
        self.assertEqual(r.summary.total_net_points, Decimal("0"))
        self.assertIsNone(r.summary.average_net_points_per_trade)
        self.assertIsNone(r.summary.max_realised_drawdown_points)
        self.assertEqual(r.trades, ())
        self.assertEqual(r.open_positions, ())

    # 2. single winning trade
    def test_single_winning_trade(self):
        _run_full(self.conn, self.session, _signals_for(self.session, self.ids, "B"))
        r = build_report(self.conn, self.session)
        self.assertEqual(r.status, STATUS_FINAL, r.blockers)
        self.assertEqual((r.summary.wins, r.summary.losses, r.summary.breakevens), (1, 0, 0))
        self.assertEqual(r.summary.total_net_points, Decimal("50"))
        self.assertEqual(r.trades[0].outcome, "WIN")
        self.assertEqual(r.trades[0].exit_reason, "TARGET")

    # 3. single losing trade
    def test_single_losing_trade(self):
        _run_full(self.conn, self.session, _signals_for(self.session, self.ids, "A"))
        r = build_report(self.conn, self.session)
        self.assertEqual((r.summary.wins, r.summary.losses, r.summary.breakevens), (0, 1, 0))
        self.assertEqual(r.summary.total_net_points, Decimal("-10"))
        self.assertEqual(r.summary.max_realised_drawdown_points, Decimal("10"))
        self.assertEqual(r.trades[0].outcome, "LOSS")

    # 4. multiple trades and aggregates
    def test_multiple_trades_aggregates(self):
        _run_full(self.conn, self.session, _signals_for(self.session, self.ids, "ABC"))
        r = build_report(self.conn, self.session)
        self.assertEqual(r.status, STATUS_FINAL, r.blockers)
        s = r.summary
        self.assertEqual((s.completed_trades, s.wins, s.losses, s.breakevens), (3, 1, 1, 1))
        self.assertEqual(s.total_net_points, Decimal("40"))
        self.assertEqual(s.total_gross_points, Decimal("40"))
        self.assertEqual(s.total_cost_points, Decimal("0"))
        self.assertEqual(s.gross_winning_points, Decimal("50"))
        self.assertEqual(s.gross_losing_points, Decimal("-10"))
        self.assertEqual(s.max_realised_drawdown_points, Decimal("10"))
        self.assertEqual(s.average_net_points_per_trade, Decimal("40") / Decimal("3"))

    # 5. breakeven trade
    def test_breakeven_trade(self):
        _run_full(self.conn, self.session, _signals_for(self.session, self.ids, "C"))
        r = build_report(self.conn, self.session)
        self.assertEqual((r.summary.wins, r.summary.losses, r.summary.breakevens), (0, 0, 1))
        self.assertEqual(r.summary.total_net_points, Decimal("0"))
        self.assertEqual(r.summary.average_net_points_per_trade, Decimal("0"))
        self.assertEqual(r.trades[0].outcome, "BREAKEVEN")

    # 6. deterministic ordering and drawdown
    def test_deterministic_ordering_and_drawdown(self):
        _run_full(self.conn, self.session, _signals_for(self.session, self.ids, "CAB"))  # registration order differs
        first = build_report(self.conn, self.session)
        second = build_report(self.conn, self.session)
        self.assertEqual([t.signal_id for t in first.trades], [self.ids["A"], self.ids["B"], self.ids["C"]])
        self.assertEqual(first.to_payload(), second.to_payload())
        self.assertEqual(first.summary.max_realised_drawdown_points, Decimal("10"))
        pure = summarise_trades([
            PaperTradeResult(
                signal_id=t.signal_id, session_date=self.session, direction="LONG", signal_time=t.entry_time,
                entry_time=t.entry_time, entry_price=t.entry_price, stop_price=Decimal("90"),
                target_price=Decimal("150"), exit_time=t.exit_time, exit_price=t.exit_price,
                exit_reason=t.exit_reason, gross_points=t.gross_points, cost_points=t.cost_points,
                net_points=t.net_points, same_bar_conflict=False,
            )
            for t in first.trades
        ])
        self.assertEqual(pure, first.summary)

    # 7. open position without invented exit
    def test_open_position_has_no_exit_and_report_is_provisional(self):
        runner = _runner(self.conn)
        signals = _signals_for(self.session, self.ids, "B")
        for s in signals:
            runner.register_signal(s)
        bars = _scenario_bars(self.session)
        for b in bars[:18]:  # entry at 09:30 (minute 15); target not yet reached
            runner.process_observation(b)
        r = build_report(self.conn, self.session)
        self.assertEqual(r.status, STATUS_PROVISIONAL)
        self.assertEqual(len(r.open_positions), 1)
        self.assertEqual(r.open_positions[0].state, "OPEN")
        self.assertEqual(r.trades, ())
        self.assertIn("unrealised", r.to_payload()["open_positions"][0])
        self.assertEqual(r.to_payload()["open_positions"][0]["unrealised"], "not reported")
        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM paper_shadow_trades WHERE session_date = %s", (self.session,))
            self.assertEqual(cur.fetchone()[0], 0)
        with self.assertRaises(PaperTradingPersistenceError):
            persist_final_report(self.conn, r)
        for b in bars[18:]:  # finish the session so it does not hold the open-position slot
            runner.process_observation(b)
        runner.finalize_session(self.session, bars[-1])

    # 8. feed incident and recovery
    def test_feed_incident_and_recovery_are_reported_and_session_can_be_final(self):
        feed = fg.Feed()
        clock = fg.Clock()
        runner = PostgresPaperRunner(self.conn, cost_model=PointCostModel(), feed_gate=fg._gate(feed), clock=clock)
        bars = _scenario_bars(self.session)
        signal = _signals_for(self.session, self.ids, "B")[0]
        clock.now = _ts(self.session, 31)
        runner.register_signal(signal)
        for b in bars[:18]:
            clock.now = b.timestamp + timedelta(seconds=1)
            runner.process_observation(b)
        feed.tick_age = 25
        for b in bars[18:20]:
            clock.now = b.timestamp + timedelta(seconds=1)
            runner.process_observation(b)  # blocked
        feed.tick_age = 2
        for b in bars[20:]:
            clock.now = b.timestamp + timedelta(seconds=1)
            runner.process_observation(b)
        clock.now = bars[-1].timestamp + timedelta(seconds=1)
        runner.finalize_session(self.session, bars[-1])
        r = build_report(self.conn, self.session)
        self.assertEqual(r.status, STATUS_FINAL, r.blockers)
        self.assertEqual([(i.incident_type, i.status) for i in r.incidents], [("FEED_STALE", "RESOLVED")])
        kinds = [e.event_type for e in r.events]
        self.assertIn("RECONCILE_REQUIRED", kinds)
        self.assertIn("RECONCILED", kinds)
        self.assertEqual(r.summary.total_net_points, Decimal("50"))

    # 9. unresolved incident prevents final status
    def test_unresolved_incident_prevents_final_status(self):
        _run_full(self.conn, self.session, _signals_for(self.session, self.ids, "B"))
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO paper_feed_incidents (incident_key, session_date, incident_kind, incident_type, "
                "started_at, status) VALUES (%s, %s, 'FEED_HEALTH', 'FEED_STALE', NOW(), 'OPEN')",
                (f"unresolved|{self.session.isoformat()}|{uuid.uuid4().hex}", self.session),
            )
        r = build_report(self.conn, self.session)
        self.assertEqual(r.status, STATUS_BLOCKED)
        self.assertTrue(any(b.startswith("OPEN_INCIDENT") for b in r.blockers))
        with self.assertRaises(PaperTradingPersistenceError):
            persist_final_report(self.conn, r)

    # 10. missing or inconsistent persisted data
    def test_missing_runner_record_is_incomplete_with_no_metrics(self):
        r = build_report(self.conn, self.session)
        self.assertEqual(r.status, STATUS_INCOMPLETE)
        self.assertTrue(any(b.startswith("NO_RUNNER_RECORD") for b in r.blockers))
        self.assertIsNone(r.summary)
        self.assertIsNone(r.runner_status)

    def test_undecided_signal_in_completed_session_is_incomplete(self):
        _run_full(self.conn, self.session, [])
        with self.conn.cursor() as cur:
            cur.execute(
                "INSERT INTO paper_signals (signal_key, symbol, session_date, direction, signal_time, registered_at, "
                "stop_distance_points, target_distance_points, content_hash, source) "
                "VALUES (%s, 'NIFTY', %s, 'LONG', %s, NOW(), 10, 50, %s, 'test')",
                (f"orphan-{uuid.uuid4().hex[:8]}", self.session, _ts(self.session, 50),
                 hashlib.sha256(b"orphan").hexdigest()),
            )
        r = build_report(self.conn, self.session)
        self.assertEqual(r.status, STATUS_INCOMPLETE)
        self.assertTrue(any(b.startswith("UNDECIDED_SIGNALS") for b in r.blockers))

    def test_trade_without_closed_position_is_incomplete(self):
        _run_full(self.conn, self.session, [])
        orphan = PaperTradeResult(
            signal_id=f"orphan-trade-{uuid.uuid4().hex[:8]}", session_date=self.session, direction="LONG",
            signal_time=_ts(self.session, 15), entry_time=_ts(self.session, 15), entry_price=Decimal("100"),
            stop_price=Decimal("90"), target_price=Decimal("150"), exit_time=_ts(self.session, 20),
            exit_price=Decimal("150"), exit_reason="TARGET", gross_points=Decimal("50"),
            cost_points=Decimal("0"), net_points=Decimal("50"), same_bar_conflict=False,
        )
        PostgresPaperTradeRepository(self.conn).record_result(orphan)
        r = build_report(self.conn, self.session)
        self.assertEqual(r.status, STATUS_INCOMPLETE)
        self.assertTrue(any(b.startswith("TRADE_RECORD_MISMATCH") for b in r.blockers))

    # 11. repeated report generation
    def test_repeated_generation_is_idempotent_and_conflict_is_refused(self):
        _run_full(self.conn, self.session, _signals_for(self.session, self.ids, "B"))
        r1 = build_report(self.conn, self.session)
        r2 = build_report(self.conn, self.session)
        self.assertEqual(r1.source_fingerprint, r2.source_fingerprint)
        self.assertEqual(r1.to_payload(), r2.to_payload())
        _, written_first = persist_final_report(self.conn, r1)
        _, written_second = persist_final_report(self.conn, r2)
        self.assertTrue(written_first)
        self.assertFalse(written_second)
        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM paper_daily_reports WHERE session_date = %s", (self.session,))
            self.assertEqual(cur.fetchone()[0], 1)
        self.assertEqual(load_stored_final(self.conn, self.session), r1.to_payload())
        changed = replace(r1, source_fingerprint="0" * 64)
        with self.assertRaises(ReportConflictError):
            persist_final_report(self.conn, changed)
        self.assertEqual(load_stored_final(self.conn, self.session), r1.to_payload())

    # 12. restart and database reload consistency
    def test_restart_reload_gives_identical_report(self):
        _run_full(self.conn, self.session, _signals_for(self.session, self.ids, "ABC"))
        before = build_report(self.conn, self.session)
        persist_final_report(self.conn, before)
        self.conn.close()
        fresh = _connect()
        try:
            after = build_report(fresh, self.session)
            self.assertEqual(after.to_payload(), before.to_payload())
            self.assertEqual(after.source_fingerprint, before.source_fingerprint)
            self.assertEqual(load_stored_final(fresh, self.session), before.to_payload())
        finally:
            fresh.close()
        self.conn = _connect()  # so tearDown has a connection to close

    # 13. report generation does not modify trading state
    def test_report_generation_does_not_modify_trading_state(self):
        _run_full(self.conn, self.session, _signals_for(self.session, self.ids, "ABC"))
        before = _snapshot(self.conn)
        build_report(self.conn, self.session)
        build_report(self.conn, self.session)
        self.assertEqual(_snapshot(self.conn), before)
        persist_final_report(self.conn, build_report(self.conn, self.session))
        self.assertEqual(_snapshot(self.conn), before)

    def test_format_report_labels_points_and_marks_unavailable_values(self):
        _run_full(self.conn, self.session, [])
        text = format_report(build_report(self.conn, self.session))
        self.assertIn("INDEX POINTS", text.upper())
        self.assertIn("Blocked observations: unavailable", text)
        self.assertIn("unavailable (no trades)", text)


if __name__ == "__main__":
    unittest.main()
