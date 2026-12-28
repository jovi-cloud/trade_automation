"""M9R: on-disk runtime activation readiness. Restarts are not performed here."""

from __future__ import annotations

from pathlib import Path
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.execution.gates import (  # noqa: E402
    REAL_EXECUTION_AVAILABLE,
    broker_cancel_all_enabled,
    order_mutation_enabled,
)
from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED, READ_ONLY_ACCOUNT_ACCESS_ENABLED  # noqa: E402
from src.execution.m9.disabled_zerodha_adapter import DisabledZerodhaExecutionAdapter, DisabledExecutionError  # noqa: E402
from src.execution.m9.network_boundary import MutationNetworkSpy  # noqa: E402
from src.execution.m9.readiness import build_m9_execution_view  # noqa: E402

REPO = Path(__file__).resolve().parents[1]


class M9RSourceReadinessTests(unittest.TestCase):
    def test_on_disk_health_and_observation_publish_m9_fields(self) -> None:
        observation = (REPO / "src/desk_ops/engine_observation.py").read_text(encoding="utf-8")
        server = (REPO / "src/desk_ops/live_paper_app_server.py").read_text(encoding="utf-8")
        remote = (REPO / "src/desktop_app/remote_boundary.py").read_text(encoding="utf-8")
        screens = (REPO / "src/qorvex_ui/screens.py").read_text(encoding="utf-8")
        self.assertIn("m9_execution", observation)
        self.assertIn("m9_execution", server)
        self.assertIn("m9_execution", remote)
        self.assertIn("_m9_execution_rows", screens)

    def test_m9_view_keeps_execution_disabled(self) -> None:
        view = build_m9_execution_view()
        self.assertTrue(view["execution_disabled"])
        self.assertFalse(view["execution_ready"])
        self.assertEqual(view["adapter"], "DISABLED_ZERODHA")
        self.assertFalse(view["network_mutation_transmitted"])

    def test_disabled_adapter_refuses_mutation_locally(self) -> None:
        spy = MutationNetworkSpy()
        adapter = DisabledZerodhaExecutionAdapter(spy)
        with self.assertRaises(DisabledExecutionError):
            adapter.cancel_all()
        spy.assert_no_mutation_transmitted()
        self.assertEqual(spy.mutation_request_count, 0)

    def test_safety_switches_remain_closed(self) -> None:
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)
        self.assertIs(LIVE_BROKER_AUTH_ENABLED, False)
        self.assertIs(broker_cancel_all_enabled(), False)
        self.assertIs(READ_ONLY_ACCOUNT_ACCESS_ENABLED, True)
