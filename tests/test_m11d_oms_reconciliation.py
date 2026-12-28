"""M11D/M11E: OMS lifecycle, unknown outcomes, idempotency and reconciliation."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.compliance.rate_control import CentralOrderRateController  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled  # noqa: E402
from src.execution.m11.lifecycle import M11OrderLifecycle  # noqa: E402
from src.execution.m11.reconciliation import reconcile_m11  # noqa: E402
from src.execution.oms.fault_injectable import (  # noqa: E402
    SCENARIO_COMPLETE_FILL,
    SCENARIO_IMMEDIATE_REJECTION,
    SCENARIO_PARTIAL_FILL,
    SCENARIO_SUBMISSION_TIMEOUT,
    SCENARIO_UNKNOWN_OUTCOME,
    FaultInjectableSimulatedBroker,
)
from src.execution.oms.service import OUTCOME_ACCEPTED, OUTCOME_DUPLICATE, OUTCOME_REJECTED, OUTCOME_UNCERTAIN, OrderManagementSystem  # noqa: E402
from src.execution.oms.store import OmsStore  # noqa: E402
from src.execution.oms import states as oms_states  # noqa: E402
from tests.test_m4_2_oms import FakeClock, RecordingAdmission, req  # noqa: E402

T0 = datetime(2026, 12, 26, 6, 30, tzinfo=timezone.utc)


class M11LifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.clock = FakeClock()
        self.broker = FaultInjectableSimulatedBroker(clock=self.clock)
        self.store = OmsStore(Path(self._tmp.name) / "oms.sqlite")
        self.oms = OrderManagementSystem(
            store=self.store,
            broker=self.broker,
            admission=RecordingAdmission(),
            rate_controller=CentralOrderRateController(),
            clock=self.clock,
            broker_call_timeout_seconds=2.0,
        )
        self.life = M11OrderLifecycle(self.oms)

    def tearDown(self) -> None:
        self.broker.release.set()
        self._tmp.cleanup()

    def test_risk_rejection_does_not_submit(self) -> None:
        result = self.life.submit_intent(req("rsk"), now=self.clock(), risk_approved=False)
        self.assertEqual(result["outcome"], "RISK_REJECTED")
        self.assertEqual(self.broker.calls, [])

    def test_ack_partial_and_complete_fill(self) -> None:
        self.broker.prepare(SCENARIO_PARTIAL_FILL)
        submitted = self.life.submit_intent(req("p1", quantity=150), now=self.clock(), risk_approved=True)
        self.assertEqual(submitted["outcome"], OUTCOME_ACCEPTED)
        self.assertTrue(submitted["acknowledgement_is_not_a_fill"])
        self.assertEqual(submitted["filled_qty"], 0)
        boid = submitted["broker_order_id"]
        self.broker.apply_partial_fill(boid, 75, Decimal("101.5"))
        partial = self.life.sync("p1", now=self.clock())
        self.assertEqual(partial["filled_qty"], 75)
        self.assertEqual(partial["state"], oms_states.PARTIAL)
        self.broker.prepare(SCENARIO_COMPLETE_FILL)
        self.broker.apply_complete_fill(boid, Decimal("101.5"))
        done = self.life.sync("p1", now=self.clock())
        self.assertEqual(done["filled_qty"], 150)
        self.assertEqual(done["state"], oms_states.FILLED)

    def test_rejection_timeout_duplicate_and_unknown_outcome(self) -> None:
        self.broker.prepare(SCENARIO_IMMEDIATE_REJECTION)
        rejected = self.life.submit_intent(req("rej"), now=self.clock(), risk_approved=True)
        self.assertEqual(rejected["outcome"], OUTCOME_REJECTED)

        self.broker.prepare(SCENARIO_SUBMISSION_TIMEOUT)
        timed = self.life.submit_intent(req("to1"), now=self.clock(), risk_approved=True)
        self.assertEqual(timed["outcome"], OUTCOME_UNCERTAIN)
        self.assertTrue(timed["unknown_outcome"])
        self.assertFalse(timed["blind_retry"])
        blocked = self.life.submit_intent(req("to2"), now=self.clock(), risk_approved=True)
        self.assertEqual(blocked["outcome"], "RECONCILIATION_REQUIRED")
        replay = self.oms.submit(req("to1"))
        self.assertEqual(replay.outcome, OUTCOME_DUPLICATE)
        submits = [c for c in self.broker.calls if c[0] == "submit"]
        self.assertEqual(len([c for c in submits if c]), 2)

    def test_cancel_preparation_is_not_broker_proof(self) -> None:
        self.broker.prepare(SCENARIO_PARTIAL_FILL)
        self.life.submit_intent(req("c1"), now=self.clock(), risk_approved=True)
        prepared = self.life.prepare_cancel("c1", now=self.clock())
        self.assertTrue(prepared["prepared"])
        self.assertFalse(prepared["transmitted"])
        self.assertTrue(prepared["local_preparation_is_not_broker_cancel"])
        cancelled = self.life.cancel_simulated("c1", now=self.clock())
        self.assertFalse(cancelled["live_cancel_transmitted"])

    def test_unknown_after_accept_stays_unresolved_until_reconciliation(self) -> None:
        self.broker.prepare(SCENARIO_UNKNOWN_OUTCOME)
        result = self.life.submit_intent(req("u1"), now=self.clock(), risk_approved=True)
        self.assertEqual(result["outcome"], OUTCOME_UNCERTAIN)
        recon = reconcile_m11(
            now=T0,
            provenance="SYNTHETIC",
            oms_orders=[{"client_order_id": "u1", "state": "UNKNOWN", "quantity": 150, "filled_quantity": 0, "unresolved": True}],
            broker_orders=[],
            broker_trades=[],
            oms_positions=[],
            broker_positions=[],
            account_fresh=True,
            account_available=True,
            margins={"available": True},
        )
        self.assertIn(recon["outcome"], {"RECONCILIATION_REQUIRED", "DISCREPANCY", "UNKNOWN"})
        self.assertTrue(recon["further_execution_blocked"])
        self.assertFalse(recon["broker_state_mutated"])
        self.life.mark_reconciled(clean=False)
        blocked = self.life.submit_intent(req("u2"), now=self.clock(), risk_approved=True)
        self.assertEqual(blocked["outcome"], "RECONCILIATION_REQUIRED")


class M11ReconciliationTests(unittest.TestCase):
    def test_clean_synthetic_reconciliation(self) -> None:
        report = reconcile_m11(
            now=T0,
            provenance="SYNTHETIC",
            oms_orders=[{"client_order_id": "a1", "broker_order_id": "B1", "state": "ACKED", "quantity": 75, "filled_quantity": 0}],
            broker_orders=[{"client_order_id": "a1", "broker_order_id": "B1", "state": "OPEN", "quantity": 75, "filled_quantity": 0}],
            broker_trades=[],
            oms_positions=[{"key": "NIFTY", "quantity": 0}],
            broker_positions=[{"key": "NIFTY", "quantity": 0}],
            account_fresh=True,
            account_available=True,
            margins={"available": True},
        )
        self.assertEqual(report["outcome"], "CLEAN")
        self.assertTrue(report["synthetic"])
        self.assertFalse(report["genuine_broker_data"])

    def test_missing_unexpected_duplicate_partial_and_position_mismatch(self) -> None:
        missing = reconcile_m11(
            now=T0,
            provenance="SYNTHETIC",
            oms_orders=[{"client_order_id": "m1", "broker_order_id": "B1", "state": "ACKED", "quantity": 75, "filled_quantity": 0}],
            broker_orders=[],
            broker_trades=[],
            oms_positions=[],
            broker_positions=[],
            account_fresh=True,
            account_available=True,
            margins={"available": True},
        )
        self.assertNotEqual(missing["outcome"], "CLEAN")
        unexpected = reconcile_m11(
            now=T0,
            provenance="SYNTHETIC",
            oms_orders=[],
            broker_orders=[{"client_order_id": "x1", "broker_order_id": "BX", "state": "OPEN", "quantity": 75, "filled_quantity": 0}],
            broker_trades=[],
            oms_positions=[],
            broker_positions=[],
            account_fresh=True,
            account_available=True,
            margins={"available": True},
        )
        self.assertTrue(any("unknown_broker_order" in item for item in unexpected["discrepancies"]))
        duplicate = reconcile_m11(
            now=T0,
            provenance="SYNTHETIC",
            oms_orders=[{"client_order_id": "d1", "broker_order_id": "B1", "state": "ACKED", "quantity": 75, "filled_quantity": 0}],
            broker_orders=[
                {"client_order_id": "d1", "broker_order_id": "B1", "state": "OPEN", "quantity": 75, "filled_quantity": 0},
                {"client_order_id": "d1", "broker_order_id": "B1", "state": "OPEN", "quantity": 75, "filled_quantity": 0},
            ],
            broker_trades=[],
            oms_positions=[],
            broker_positions=[],
            account_fresh=True,
            account_available=True,
            margins={"available": True},
        )
        self.assertTrue(any("duplicate" in item for item in duplicate["discrepancies"]))
        mismatch = reconcile_m11(
            now=T0,
            provenance="SYNTHETIC",
            oms_orders=[],
            broker_orders=[],
            broker_trades=[],
            oms_positions=[{"key": "NIFTY", "quantity": 75}],
            broker_positions=[{"key": "NIFTY", "quantity": 0}],
            account_fresh=True,
            account_available=True,
            margins={"available": True},
        )
        self.assertTrue(any("position_discrepancy" in item for item in mismatch["discrepancies"]))
        stale = reconcile_m11(
            now=T0,
            provenance="SYNTHETIC",
            oms_orders=[],
            broker_orders=[],
            broker_trades=[],
            oms_positions=[],
            broker_positions=[],
            account_fresh=True,
            account_available=True,
            observation_stale=True,
            margins={"available": True},
        )
        self.assertEqual(stale["outcome"], "STALE")
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)
