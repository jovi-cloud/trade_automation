"""Focused tests for the one-shot synthetic NIFTY options desk command.

No PostgreSQL, Kite, or broker. Run this module on its own.
"""

from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stdout
from decimal import Decimal

from src.desk_ops.cli import CommandError, MemoryStore, main
from src.desk_ops.config import DeskConfig
from src.desk_ops.feeds import FEED_CONNECTED, FeedStatus
from src.options_paper.service import ManualStop


class _FailingOptionsFeed:
    name = "synthetic_options"

    def status(self, now):
        return FeedStatus(self.name, FEED_CONNECTED, now, "SYNTHETIC_TEST")

    def snapshot(self, now):
        raise RuntimeError("synthetic evaluation failure")


def _run(argv, **kwargs):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = main(argv, **kwargs)
    return code, buffer.getvalue()


class CommandTests(unittest.TestCase):
    def test_arguments_require_the_synthetic_command(self):
        for argv in ([], ["--once"], ["--synthetic-test"], ["--once", "--live"], ["--once", "--synthetic-test", "--live"]):
            code, text = _run(argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("status=REJECTED", text)
            self.assertIn("Live mode is not available", text)

    def test_either_flag_order_is_accepted(self):
        code, text = _run(["--synthetic-test", "--once"])
        self.assertEqual(code, 0, text)
        self.assertIn("operating_mode=SYNTHETIC_TEST", text)

    def test_synthetic_pass_prints_one_evaluation_and_shuts_down(self):
        code, text = _run(["--once", "--synthetic-test"])
        self.assertEqual(code, 0, text)
        self.assertIn("operating_mode=SYNTHETIC_TEST", text)
        self.assertIn("Not a live recommendation", text)
        self.assertIn("runtime_state=TRADING", text)
        self.assertIn("trace_status=ADMITTED", text)
        self.assertIn("admission_count=1", text)
        self.assertIn("dashboard_overall=", text)
        self.assertIn("shutdown=complete", text)
        self.assertIn("orders_placed=0", text)
        self.assertIn("paper_only=true", text)

    def test_session_enters_holds_and_exits_on_target(self):
        code, text = _run(["--session", "--synthetic-test"])
        self.assertEqual(code, 0, text)
        self.assertIn("command=session", text)
        self.assertIn("operating_mode=SYNTHETIC_TEST", text)
        self.assertIn("autonomous_execution=disabled", text)
        self.assertIn("execution_mode=PAPER", text)
        self.assertIn("trace_status=ADMITTED", text)
        self.assertIn("step=2 action=MARK premium=52 position=OPEN exit=none", text)
        self.assertIn("step=3 action=MARK premium=60 position=CLOSED exit=TARGET_PREMIUM", text)
        self.assertIn("session_closed=1", text)
        self.assertIn("session_open=0", text)
        self.assertIn("orders_placed=0", text)
        self.assertIn("shutdown=complete", text)
        self.assertNotIn("session_status=FAILED", text)

    def test_session_without_admission_does_not_invent_an_exit(self):
        code, text = _run(
            ["--session", "--synthetic-test"],
            stop=ManualStop(None, None, None, None),
        )
        self.assertEqual(code, 0, text)
        self.assertIn("admission_count=0", text)
        self.assertIn("step=2 action=MARK premium=52 position=FLAT exit=none", text)
        self.assertIn("step=3 action=MARK premium=60 position=FLAT exit=none", text)
        self.assertIn("session_closed=0", text)
        self.assertIn("orders_placed=0", text)

    def test_session_refuses_when_startup_ping_fails(self):
        code, text = _run(["--session", "--synthetic-test"], database_ping=lambda: False)
        self.assertEqual(code, 3, text)
        self.assertIn("trace_status=NOT_RUN", text)
        self.assertNotIn("step=2", text)
        self.assertIn("shutdown=complete", text)

    def test_once_and_session_together_are_rejected(self):
        code, text = _run(["--once", "--session", "--synthetic-test"])
        self.assertEqual(code, 2, text)
        self.assertIn("Live mode is not available", text)

    def test_incomplete_configuration_stays_monitor_only(self):
        code, text = _run(["--once", "--synthetic-test"], config=DeskConfig())
        self.assertEqual(code, 0, text)
        self.assertIn("operating_mode=SYNTHETIC_TEST", text)
        self.assertIn("runtime_state=MONITOR_ONLY", text)
        self.assertIn("trace_status=BLOCKED", text)
        self.assertIn("admission_count=0", text)
        self.assertIn("shutdown=complete", text)

    def test_failed_stop_gate_admits_nothing(self):
        code, text = _run(
            ["--once", "--synthetic-test"],
            stop=ManualStop(None, None, None, None),
        )
        self.assertEqual(code, 0, text)
        self.assertIn("runtime_state=TRADING", text)
        self.assertIn("trace_status=BLOCKED", text)
        self.assertIn("admission_count=0", text)

    def test_failed_database_ping_refuses_startup(self):
        store = MemoryStore()
        code, text = _run(
            ["--once", "--synthetic-test"],
            database_ping=lambda: False,
            store=store,
        )
        self.assertEqual(code, 3, text)
        self.assertIn("status=REFUSED", text)
        self.assertIn("trace_status=NOT_RUN", text)
        self.assertIn("admission_count=0", text)
        self.assertIn("shutdown=complete", text)
        self.assertIsNotNone(store.state)
        self.assertEqual(store.state["trades"], {})

    def test_restore_does_not_admit_the_same_trace_twice(self):
        store = MemoryStore()
        first, first_text = _run(["--once", "--synthetic-test"], store=store)
        second, second_text = _run(["--once", "--synthetic-test"], store=store)
        self.assertEqual(first, 0, first_text)
        self.assertEqual(second, 0, second_text)
        self.assertIn("trace_status=ADMITTED", first_text)
        self.assertIn("admission_count=1", first_text)
        self.assertIn("trace_status=DUPLICATE", second_text)
        self.assertIn("admission_count=1", second_text)

    def test_shutdown_runs_when_evaluation_fails(self):
        store = MemoryStore()
        code, text = _run(
            ["--once", "--synthetic-test"],
            options=_FailingOptionsFeed(),
            store=store,
        )
        self.assertEqual(code, 1, text)
        self.assertIn("trace_status=EVALUATION_FAILED reason=RuntimeError", text)
        self.assertIn("admission_count=0", text)
        self.assertIn("shutdown=complete", text)
        self.assertIsNotNone(store.state)

    def test_live_config_is_rejected(self):
        code, text = _run(
            ["--once", "--synthetic-test"],
            config=DeskConfig(environment="LIVE"),
        )
        self.assertEqual(code, 2, text)
        self.assertIn("LIVE mode is not available", text)

    def test_database_and_kite_are_not_loaded_and_no_order_method_is_used(self):
        import inspect

        import src.desk_ops.cli as cli

        source = inspect.getsource(cli)
        self.assertNotIn("get_connection", source)
        self.assertNotIn("load_kite_config", source)
        self.assertNotIn("KiteOptionsFeed", source)
        self.assertNotIn("place_order", source)
        code, _text = _run(["--once", "--synthetic-test"])
        self.assertEqual(code, 0)
        self.assertNotIn("src.database.connection", sys.modules)
        self.assertNotIn("src.integrations.kite", sys.modules)
        self.assertNotIn("src.integrations.kite.config", sys.modules)
        self.assertFalse(hasattr(cli, "place_order"))


class GuardTests(unittest.TestCase):
    def test_parser_rejects_a_database_argument(self):
        with self.assertRaises(CommandError):
            from src.desk_ops.cli import _parse

            _parse(["--once", "--synthetic-test", "--database"])


if __name__ == "__main__":
    unittest.main()
