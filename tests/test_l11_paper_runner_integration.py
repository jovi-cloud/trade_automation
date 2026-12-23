"""L11.1 database tests: synthetic signals replayed through the existing PostgresPaperRunner.

These WRITE rows, so they run only against the disposable ``paper_test`` database, reached
through ``PAPER_L11_TEST_DSN`` and verified by ``connect_paper_test`` (database name, 127.0.0.1,
port 55432, and the server's own identity). ``.env`` and ``get_connection()`` are never used.
Without the variable the whole class is skipped. Everything written is SYNTHETIC.
"""

import os
import random
import unittest
from datetime import date, timedelta
from decimal import Decimal

from src.backtest.costs import PointCostModel
from src.monitoring.paper_test_connection import PAPER_TEST_DSN_ENV, connect_paper_test
from src.paper_trading.errors import FeedGateBlockedError
from src.paper_trading.feed_gate import REASON_FEED_UNHEALTHY, STATUS_BLOCKED, GatedOutcome
from src.paper_trading.models import DIRECTION_LONG, PaperSignal
from src.paper_trading.runner import PostgresPaperRunner
from src.paper_trading.signal_source import DeterministicTestSignalSource
from src.paper_trading.synthetic_bars import flat_session_bars, synthetic_bar
from src.paper_trading.synthetic_feed import (
    FEED_STATE_SYNTHETIC_HEALTHY,
    FEED_STATE_SYNTHETIC_UNHEALTHY,
    SyntheticFeedFixture,
)
from src.market_data.session import IST
from datetime import datetime

HAS_DSN = bool(os.getenv(PAPER_TEST_DSN_ENV))
D = Decimal


def _fresh_session(conn) -> date:
    """An unused past session date (signals must be registered after their signal_time)."""
    rng = random.SystemRandom()
    while True:
        candidate = date(2000, 1, 1) + timedelta(days=rng.randrange(0, 8800))
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM paper_runner_state WHERE session_date = %s", (candidate,))
            if cur.fetchone()[0] == 0:
                return candidate


def _signal(session: date, label: str, minute_of_day: int) -> PaperSignal:
    signal_time = datetime(session.year, session.month, session.day, tzinfo=IST) + timedelta(minutes=minute_of_day)
    return PaperSignal(
        signal_id=f"SYNTH_L11_{session:%Y%m%d}_{label}",
        session_date=session,
        direction=DIRECTION_LONG,
        signal_time=signal_time,
        stop_distance_points=D("30"),
        target_distance_points=D("40"),
    )


@unittest.skipUnless(HAS_DSN, f"set {PAPER_TEST_DSN_ENV} to the disposable paper_test database to run")
class L11RunnerReplayIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.conn = connect_paper_test()
        self.session = _fresh_session(self.conn)

    def tearDown(self):
        self.conn.close()

    def _decisions(self, signal_id: str):
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT decision, reason_code, feed_state FROM paper_signal_decisions "
                "WHERE signal_key = %s ORDER BY observation_time",
                (signal_id,),
            )
            return cur.fetchall()

    def _count(self, sql: str, params: tuple) -> int:
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()[0]

    def _runner_state(self, session_date: date):
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT symbol, feed_state, run_status, reconciliation_state "
                "FROM paper_runner_state WHERE session_date = %s",
                (session_date,),
            )
            return cur.fetchone()

    def test_healthy_replay_persists_an_accepted_decision_labelled_synthetic(self):
        signal = _signal(self.session, "ACC", 9 * 60 + 25)
        source = DeterministicTestSignalSource(signals=(signal,))
        runner = PostgresPaperRunner(
            self.conn, cost_model=PointCostModel(), feed_gate=SyntheticFeedFixture(healthy=True),
        )
        for test_signal in source.signals_for_session(self.session):
            self.assertTrue(runner.register_signal(test_signal))
        bars = flat_session_bars(self.session, overrides={9 * 60 + 35: ("24000", "24050", "24000", "24040")})
        for bar in bars:
            runner.process_observation(bar)

        rows = self._decisions(signal.signal_id)
        self.assertTrue(rows, "replay must persist at least one decision")
        self.assertEqual(rows[0][0], "ACCEPTED")
        self.assertEqual(rows[0][2], FEED_STATE_SYNTHETIC_HEALTHY)

    def test_unhealthy_fixture_blocks_observations_without_entering(self):
        signal = _signal(self.session, "BLK", 9 * 60 + 25)
        runner = PostgresPaperRunner(
            self.conn, cost_model=PointCostModel(), feed_gate=SyntheticFeedFixture(healthy=False),
        )
        # Registration is refused by the unhealthy gate. Nothing is registered.
        with self.assertRaises(FeedGateBlockedError) as ctx:
            runner.register_signal(signal)
        self.assertEqual(ctx.exception.reason_code, REASON_FEED_UNHEALTHY)

        first_bar = synthetic_bar(self.session, 9 * 60 + 15, ("24000", "24001", "23999", "24000"))
        outcome = runner.process_observation(first_bar)
        self.assertIsInstance(outcome, GatedOutcome)
        self.assertEqual(outcome.status, STATUS_BLOCKED)

        # No signal, decision, or position is persisted for this exact signal key.
        self.assertEqual(
            self._count("SELECT count(*) FROM paper_signals WHERE signal_key = %s", (signal.signal_id,)), 0,
        )
        self.assertEqual(self._decisions(signal.signal_id), [])
        self.assertEqual(
            self._count("SELECT count(*) FROM paper_positions WHERE signal_key = %s", (signal.signal_id,)), 0,
        )

        # The session records the block, and no incident is written (the fixture has no incident kind).
        self.assertEqual(
            self._runner_state(self.session),
            ("NIFTY", REASON_FEED_UNHEALTHY, "ACTIVE", "CLEAN"),
        )
        self.assertEqual(
            self._count("SELECT count(*) FROM paper_feed_incidents WHERE session_date = %s", (self.session,)), 0,
        )

    def test_signal_source_cannot_write_decisions_directly(self):
        # The source is a plain value object with no connection; only the runner inserts rows.
        source = DeterministicTestSignalSource(signals=(_signal(self.session, "NOW", 9 * 60 + 25),))
        self.assertEqual(set(vars(source)), {"signals", "label"})
        self.assertEqual(self._decisions("SYNTH_L11_NEVER_REGISTERED"), [])


if __name__ == "__main__":
    unittest.main()
