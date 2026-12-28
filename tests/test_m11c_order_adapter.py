"""M11C: production adapter contract, local mutation refusal and network spy."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.execution.gates import REAL_EXECUTION_AVAILABLE, broker_cancel_all_enabled, order_mutation_enabled  # noqa: E402
from src.execution.m9.disabled_zerodha_adapter import DisabledExecutionError, classify_kite_error  # noqa: E402
from src.execution.m9.network_boundary import MutationNetworkSpy  # noqa: E402
from src.execution.m11.adapter import ProductionZerodhaOrderAdapter  # noqa: E402
from src.execution.oms.service import ExecutionDisabledError, OrderManagementSystem  # noqa: E402
from src.execution.oms.store import OmsStore  # noqa: E402
from src.compliance.rate_control import CentralOrderRateController  # noqa: E402
from tests.test_m4_2_oms import RecordingAdmission  # noqa: E402
from pathlib import Path  # noqa: E402
import tempfile  # noqa: E402

T0 = datetime(2026, 12, 26, 6, 30, tzinfo=timezone.utc)


def _payload():
    return SimpleNamespace(
        tag="QXABCDEF1234567890"[:20],
        exchange="NFO",
        tradingsymbol="NIFTY26JAN24000CE",
        transaction_type="BUY",
        quantity=75,
        order_type="LIMIT",
        product="NRML",
        validity="DAY",
        price=Decimal("100"),
        trigger_price=None,
        market_protection=None,
    )


class DummyReadClient:
    def orders(self):
        return [{"order_id": "1", "status": "OPEN"}]

    def fetch_trades(self):
        return [{"trade_id": "T1"}]

    def positions(self):
        return {"net": []}

    def margins(self):
        return {"equity": {"available": {"live_balance": 0}}}

    def order_history(self, order_id: str):
        return [{"order_id": order_id, "status": "OPEN"}]

    def order_trades(self, order_id: str):
        return []


class RecordingTransport:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def request(self, method: str, url: str, **kwargs):
        self.calls.append((method, url, kwargs))
        raise AssertionError("mutation_transport_must_not_be_called")


class ProductionAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.spy = MutationNetworkSpy()
        self.transport = RecordingTransport()
        self.adapter = ProductionZerodhaOrderAdapter(
            self.spy,
            read_client=DummyReadClient(),
            transport=self.transport,
        )

    def test_documented_contract_uses_official_routes(self) -> None:
        contract = self.adapter.documented_contract()
        self.assertEqual(contract["place"], "POST /orders/{variety}")
        self.assertEqual(contract["modify"], "PUT /orders/{variety}/{order_id}")
        self.assertEqual(contract["cancel"], "DELETE /orders/{variety}/{order_id}")
        self.assertEqual(contract["orders"], "GET /orders")
        self.assertEqual(contract["trades"], "GET /trades")
        self.assertEqual(contract["positions"], "GET /portfolio/positions")
        self.assertEqual(contract["margins"], "GET /user/margins")
        self.assertFalse(contract["mutation_transport_enabled"])
        self.assertTrue(contract["reads_separated_from_mutations"])

    def test_mutations_are_refused_locally_and_spy_sees_zero_outbound(self) -> None:
        with self.assertRaises(DisabledExecutionError):
            self.adapter.submit(_payload())
        with self.assertRaises(DisabledExecutionError):
            self.adapter.request_modification("OID1", quantity=75)
        with self.assertRaises(DisabledExecutionError):
            self.adapter.request_cancellation("OID1")
        with self.assertRaises(DisabledExecutionError):
            self.adapter.cancel_all()
        self.spy.assert_no_mutation_transmitted()
        self.assertEqual(self.spy.mutation_request_count, 0)
        self.assertEqual(self.transport.calls, [])
        self.assertGreaterEqual(len(self.spy.blocked_local), 4)

    def test_reads_use_injected_client_without_mutation(self) -> None:
        self.assertEqual(self.adapter.fetch_orders()[0]["status"], "OPEN")
        self.assertEqual(self.adapter.fetch_trades()[0]["trade_id"], "T1")
        self.assertIn("net", self.adapter.fetch_positions())
        self.assertIn("equity", self.adapter.fetch_margins())
        self.spy.assert_no_mutation_transmitted()
        self.assertEqual(self.transport.calls, [])

    def test_error_mapping_covers_session_rate_limit_and_timeout(self) -> None:
        self.assertEqual(self.adapter.map_error("TokenException: session expired"), "SESSION_EXPIRED")
        self.assertEqual(self.adapter.map_error("HTTP 429 too many requests"), "RATE_LIMITED")
        self.assertEqual(self.adapter.map_error("Read timeout"), "TIMEOUT")
        self.assertEqual(classify_kite_error("network connection lost"), "TRANSPORT")

    def test_oms_refuses_production_adapter_while_mutation_disabled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = OmsStore(Path(tmp) / "oms.sqlite")
            with self.assertRaises(ExecutionDisabledError):
                OrderManagementSystem(
                    store=store,
                    broker=self.adapter,  # type: ignore[arg-type]
                    admission=RecordingAdmission(),
                    rate_controller=CentralOrderRateController(),
                )

    def test_safety_switches(self) -> None:
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)
        self.assertIs(broker_cancel_all_enabled(), False)
        self.assertFalse(self.adapter.mutation_transport_enabled())
