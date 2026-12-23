"""L11.1 pure tests: signal-source contract, synthetic fixtures, deterministic replay and
connection refusal. No database is contacted by any test in this module.

Everything produced here is SYNTHETIC test data. Nothing here establishes monetary risk
sizing, strategy validity, or any live feed or broker behaviour.
"""

import ast
import pathlib
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest import mock

from src.backtest.costs import PointCostModel
from src.market_data.session import IST
from src.monitoring import paper_test_connection as connection_module
from src.monitoring.paper_test_connection import PaperTestTargetError, check_dsn_target, connect_paper_test
from src.paper_trading import PaperSignal, simulate_paper_session
from src.paper_trading.feed_gate import REASON_FEED_UNHEALTHY, FeedGate
from src.paper_trading.incremental import REJECT_AFTER_EOD_CUTOFF, REJECT_POSITION_OPEN
from src.paper_trading.models import DIRECTION_LONG
from src.paper_trading.signal_source import (
    SYNTHETIC_LABEL,
    DeterministicTestSignalSource,
    SignalSource,
)
from src.paper_trading.synthetic_bars import flat_session_bars, synthetic_bar
from src.paper_trading.synthetic_feed import (
    FEED_STATE_SYNTHETIC_HEALTHY,
    FEED_STATE_SYNTHETIC_UNHEALTHY,
    SYNTHETIC_FEED_LABEL,
    SyntheticFeedFixture,
)

REPO = pathlib.Path(__file__).resolve().parent.parent
SESSION = date(2024, 1, 2)
D = Decimal


def _at(minute_of_day: int) -> datetime:
    return datetime(SESSION.year, SESSION.month, SESSION.day, tzinfo=IST) + timedelta(minutes=minute_of_day)


def _signal(signal_id: str, minute_of_day: int, *, stop: str = "30", target: str = "40",
            session: date = SESSION) -> PaperSignal:
    return PaperSignal(
        signal_id=signal_id,
        session_date=session,
        direction=DIRECTION_LONG,
        signal_time=_at(minute_of_day),
        stop_distance_points=D(stop),
        target_distance_points=D(target),
    )


def _imports_of(path: pathlib.Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


class SignalSourceContractTests(unittest.TestCase):
    def test_source_satisfies_the_signal_source_protocol(self):
        source = DeterministicTestSignalSource(signals=(_signal("SYNTH_L11_S1", 10),))
        self.assertIsInstance(source, SignalSource)
        self.assertEqual(source.label, SYNTHETIC_LABEL)

    def test_only_the_synthetic_label_is_accepted(self):
        with self.assertRaises(ValueError):
            DeterministicTestSignalSource(signals=(), label="LIVE_STRATEGY")

    def test_duplicate_signal_ids_are_refused(self):
        with self.assertRaises(ValueError):
            DeterministicTestSignalSource(signals=(_signal("SYNTH_L11_S1", 10), _signal("SYNTH_L11_S1", 20)))

    def test_unlabelled_signal_ids_are_refused(self):
        with self.assertRaises(ValueError):
            DeterministicTestSignalSource(signals=(_signal("S1", 10),))

    def test_non_signal_objects_are_refused(self):
        with self.assertRaises(TypeError):
            DeterministicTestSignalSource(signals=("not a signal",))

    def test_signals_for_session_filters_and_orders_deterministically(self):
        other = date(2024, 1, 3)
        source = DeterministicTestSignalSource(
            signals=(_signal("SYNTH_L11_B", 30), _signal("SYNTH_L11_A", 10), _signal("SYNTH_L11_X", 20, session=other))
        )
        first = source.signals_for_session(SESSION)
        second = source.signals_for_session(SESSION)
        self.assertEqual([s.signal_id for s in first], ["SYNTH_L11_A", "SYNTH_L11_B"])
        self.assertEqual(first, second)

    def test_invalid_signal_fields_are_still_refused_by_paper_signal(self):
        with self.assertRaises(Exception):
            _signal("BAD", 10, stop="0")

    def test_signal_source_module_has_no_database_or_runner_dependency(self):
        imports = _imports_of(REPO / "src" / "paper_trading" / "signal_source.py")
        for forbidden in ("psycopg", "src.paper_trading.runner", "src.monitoring", "src.integrations"):
            self.assertFalse(
                any(name == forbidden or name.startswith(forbidden + ".") for name in imports),
                f"signal_source must not import {forbidden}",
            )

    def test_signal_source_instances_hold_no_connection_or_runner(self):
        source = DeterministicTestSignalSource(signals=(_signal("SYNTH_L11_S1", 10),))
        self.assertEqual(set(vars(source)), {"signals", "label"})


class SyntheticFixtureTests(unittest.TestCase):
    def test_synthetic_bars_are_labelled_complete_and_valid(self):
        bars = flat_session_bars(SESSION)
        self.assertEqual(len(bars), 375)
        self.assertEqual(bars[0].timestamp, _at(9 * 60 + 15))
        self.assertEqual(bars[-1].timestamp, _at(15 * 60 + 29))
        for bar in bars:
            self.assertEqual(bar.source, SYNTHETIC_LABEL)
            self.assertTrue(bar.is_complete)
            self.assertLessEqual(bar.low, bar.open)
            self.assertLessEqual(bar.open, bar.high)

    def test_synthetic_bars_are_deterministic(self):
        overrides = {10: ("24000", "24005", "23995", "24001")}
        self.assertEqual(flat_session_bars(SESSION, overrides=overrides),
                         flat_session_bars(SESSION, overrides=overrides))

    def test_feed_fixture_is_labelled_synthetic_in_every_decision(self):
        now = _at(10)
        healthy = SyntheticFeedFixture().assess(observation_time=now, now=now)
        self.assertTrue(healthy.healthy)
        self.assertEqual(healthy.feed_state, FEED_STATE_SYNTHETIC_HEALTHY)
        self.assertIn(SYNTHETIC_FEED_LABEL, healthy.detail)
        blocked = SyntheticFeedFixture(healthy=False).assess(observation_time=now, now=now)
        self.assertFalse(blocked.healthy)
        self.assertEqual(blocked.reason_code, REASON_FEED_UNHEALTHY)
        self.assertEqual(blocked.feed_state, FEED_STATE_SYNTHETIC_UNHEALTHY)
        self.assertIn("not a Kite connection", blocked.detail)

    def test_feed_fixture_provides_the_feed_gate_interface(self):
        # FeedGate is a plain Protocol (not runtime-checkable), so check the interface directly.
        self.assertTrue(callable(getattr(SyntheticFeedFixture(), "assess", None)))
        self.assertIsNotNone(FeedGate)


class DeterministicReplayTests(unittest.TestCase):
    """Pure replay through the existing simulator. The database path is tested separately."""

    def _run(self, signals, bars):
        return simulate_paper_session(
            session_date=SESSION, signals=signals, bars_1m=bars, cost_model=PointCostModel(),
        )

    # Minutes of day (IST). Entry signal 09:25; target bar 09:35; second signal 09:27.
    SIGNAL_0925 = 9 * 60 + 25
    SIGNAL_0927 = 9 * 60 + 27
    BAR_0935 = 9 * 60 + 35
    SIGNAL_1512 = 15 * 60 + 12

    def test_accepted_signal_exits_on_target(self):
        bars = flat_session_bars(SESSION, overrides={self.BAR_0935: ("24000", "24050", "24000", "24040")})
        trades, rejections = self._run([_signal("ACCEPT", self.SIGNAL_0925)], bars)
        self.assertEqual(rejections, [])
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0].exit_reason, "TARGET")

    def test_accepted_signal_exits_on_stop(self):
        bars = flat_session_bars(SESSION, overrides={self.BAR_0935: ("24000", "24000", "23960", "23965")})
        trades, _ = self._run([_signal("STOPPED", self.SIGNAL_0925)], bars)
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0].exit_reason, "STOP")

    def test_second_signal_while_position_open_is_rejected(self):
        bars = flat_session_bars(SESSION, overrides={self.BAR_0935: ("24000", "24050", "24000", "24040")})
        trades, rejections = self._run(
            [_signal("FIRST", self.SIGNAL_0925), _signal("SECOND", self.SIGNAL_0927)], bars,
        )
        self.assertEqual(len(trades), 1)
        self.assertEqual([r.reason for r in rejections], [REJECT_POSITION_OPEN])

    def test_signal_after_eod_cutoff_is_rejected(self):
        bars = flat_session_bars(SESSION)
        trades, rejections = self._run([_signal("LATE", self.SIGNAL_1512)], bars)
        self.assertEqual(trades, [])
        self.assertEqual([r.reason for r in rejections], [REJECT_AFTER_EOD_CUTOFF])

    def test_replay_is_deterministic(self):
        bars = flat_session_bars(SESSION, overrides={self.BAR_0935: ("24000", "24050", "23960", "24000")})
        signals = [_signal("A", self.SIGNAL_0925), _signal("B", self.SIGNAL_0927)]
        self.assertEqual(self._run(signals, bars), self._run(signals, bars))


class PaperTestConnectionRefusalTests(unittest.TestCase):
    """Every refusal happens before any connection is opened. psycopg.connect must not run."""

    GOOD = "host=127.0.0.1 port=55432 dbname=paper_test user=test_user password=unused"

    def _refuse(self, environ):
        with mock.patch.object(connection_module.psycopg, "connect") as connect:
            with self.assertRaises(PaperTestTargetError) as ctx:
                connect_paper_test(environ)
        connect.assert_not_called()
        return str(ctx.exception)

    def test_missing_variable_refuses(self):
        self._refuse({})

    def test_empty_variable_refuses(self):
        self._refuse({"PAPER_L11_TEST_DSN": ""})

    def test_other_database_name_refuses(self):
        self._refuse({"PAPER_L11_TEST_DSN": self.GOOD.replace("paper_test", "trading_desk")})

    def test_localhost_is_refused_because_host_must_be_explicit_loopback(self):
        self._refuse({"PAPER_L11_TEST_DSN": self.GOOD.replace("127.0.0.1", "localhost")})

    def test_missing_host_refuses(self):
        self._refuse({"PAPER_L11_TEST_DSN": "port=55432 dbname=paper_test user=u"})

    def test_other_port_refuses(self):
        self._refuse({"PAPER_L11_TEST_DSN": self.GOOD.replace("55432", "5432")})

    def test_unparseable_dsn_refuses_without_echoing_it(self):
        message = self._refuse({"PAPER_L11_TEST_DSN": "host=127.0.0.1 password=SECRET dbname='unterminated"})
        self.assertNotIn("SECRET", message)

    def test_db_star_settings_are_ignored(self):
        # DB_* must not substitute for the explicit DSN: with none set, the call refuses.
        self._refuse({"DB_HOST": "127.0.0.1", "DB_NAME": "paper_test", "DB_PORT": "55432"})

    def test_valid_target_passes_the_dsn_check(self):
        check_dsn_target(self.GOOD)  # no exception, no connection

    def test_connector_module_does_not_load_dotenv_or_use_get_connection(self):
        imports = _imports_of(REPO / "src" / "monitoring" / "paper_test_connection.py")
        self.assertFalse(any("dotenv" in name for name in imports))
        self.assertFalse(any("database.connection" in name for name in imports))
        # Check code identifiers only (the module docstring legitimately mentions the names).
        tree = ast.parse((REPO / "src" / "monitoring" / "paper_test_connection.py").read_text(encoding="utf-8"))
        identifiers = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        identifiers |= {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        self.assertNotIn("get_connection", identifiers)
        self.assertNotIn("load_dotenv", identifiers)


if __name__ == "__main__":
    unittest.main()
