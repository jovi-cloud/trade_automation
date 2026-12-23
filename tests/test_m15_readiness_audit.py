"""M15 readiness audit checks — isolated, offline, no live Kite.

Documents current P1 blockers for a controlled live-data PAPER continuous session.
Does not open WebSockets, touch production DB, or read session secrets.
"""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from src.desk_ops.cli import main
from src.desk_ops.feeds import SyntheticOptionsFeed
from src.desk_ops.replay import prepare_runtime, target_scenario
from src.market_data.session import IST
from datetime import datetime


START = datetime(2030, 1, 4, 10, 0, tzinfo=IST)


class M15ReadinessAuditTests(unittest.TestCase):
    def test_continuous_kite_live_cli_still_refuses_without_live_quotes(self):
        folder = tempfile.TemporaryDirectory(prefix="m15_audit_")
        try:
            path = Path(folder.name) / "paper.sqlite"
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = main(["--continuous", "--kite-live", "--paper-journal", str(path)])
            text = buffer.getvalue()
            self.assertEqual(code, 3)
            self.assertIn("command=continuous-kite-live", text)
            self.assertIn("execution_mode=PAPER", text)
            self.assertIn("orders_placed=0", text)
            self.assertIn("broker_order_apis=not_invoked", text)
            self.assertIn("live_quotes_reached_paper=false", text)
            self.assertIn("status=REFUSED", text)
            self.assertIn("confirm_live_market_data_paper_required", text)
            self.assertIn("admission_count=0", text)
        finally:
            folder.cleanup()

    def test_prepare_runtime_still_injects_synthetic_options_feed(self):
        """Default prepare_runtime remains synthetic; live mode must opt in explicitly."""
        observations = target_scenario(START)
        with prepare_runtime(observations) as runtime:
            self.assertIsInstance(runtime.options, SyntheticOptionsFeed)
            self.assertFalse(callable(getattr(runtime.options, "assess", None)))


if __name__ == "__main__":
    unittest.main()
