"""M9B: deterministic OMS, simulated broker faults, fills and reconciliation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.compliance.rate_control import CentralOrderRateController  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled  # noqa: E402
from src.execution.m9.reconciliation import (  # noqa: E402
    CLEAN,
    DISCREPANCY,
    RECONCILIATION_REQUIRED,
    STALE,
    FillView,
    OrderView,
    PositionView,
    reconcile_execution,
)
from src.execution.oms.fault_injectable import (  # noqa: E402
    ALL_SCENARIOS,
    SCENARIO_COMPLETE_FILL,
    SCENARIO_CONNECTION_INTERRUPTION,
    SCENARIO_DELAYED_ACK,
    SCENARIO_DUPLICATE_ACK,
    SCENARIO_DUPLICATE_FILL,
    SCENARIO_IMMEDIATE_REJECTION,
    SCENARIO_MULTIPLE_PARTIAL_FILLS,
    SCENARIO_OUT_OF_ORDER_STATUS,
    SCENARIO_PARTIAL_FILL,
    SCENARIO_POSITION_DISCREPANCY,
    SCENARIO_SUBMISSION_TIMEOUT,
    SCENARIO_UNKNOWN_OUTCOME,
    FaultInjectableSimulatedBroker,
    assert_synthetic,
)
from src.execution.m9.states import OPEN, PARTIALLY_FILLED, UNKNOWN, map_oms_state  # noqa: E402
from src.execution.oms.service import (  # noqa: E402
    OUTCOME_ACCEPTED,
    OUTCOME_DUPLICATE,
    OUTCOME_REJECTED,
    OUTCOME_UNCERTAIN,
    OrderManagementSystem,
)
from src.execution.oms.store import OmsStore  # noqa: E402
from src.execution.oms import states as oms_states  # noqa: E402
from tests.test_m4_2_oms import FakeClock, RecordingAdmission, req  # noqa: E402

T0 = datetime(2026, 1, 5, 4, 0, tzinfo=timezone.utc)


class SimulatedBrokerScenarioTests(unittest.TestCase):
    def test_all_required_scenarios_are_declared(self) -> None:
        self.assertEqual(len(ALL_SCENARIOS), 15)

    def test_simulated_evidence_is_labelled_synthetic(self) -> None:
        broker = FaultInjectableSimulatedBroker()
        broker.prepare(SCENARIO_PARTIAL_FILL)
        evidence = broker.evidence[0]
        assert_synthetic(evidence)
        self.assertFalse(evidence.to_dict()["genuine"])
        self.assertEqual(broker.labelled_positions()["provenance"], "SYNTHETIC")


class M9OmsLifecycleTests(unittest.TestCase):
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

    def tearDown(self) -> None:
        self.broker.release.set()
        self._tmp.cleanup()

    def test_normal_ack_partial_and_complete_fill_conserve_quantity(self) -> None:
        self.broker.prepare(SCENARIO_PARTIAL_FILL)
        result = self.oms.submit(req("p1", quantity=150))
        self.assertEqual(result.outcome, OUTCOME_ACCEPTED)
        self.assertEqual(map_oms_state(result.order.state), OPEN)
        boid = result.order.broker_order_id
        self.broker.apply_partial_fill(boid, 75, Decimal("101.5"))
        synced = self.oms.sync_order("p1")
        self.assertEqual(synced.order.filled_qty, 75)
        self.assertEqual(synced.order.remaining_qty, 75)
        self.assertEqual(map_oms_state(synced.order.state), PARTIALLY_FILLED)
        self.broker.prepare(SCENARIO_COMPLETE_FILL)
        self.broker.apply_complete_fill(boid, Decimal("101.5"))
        done = self.oms.sync_order("p1")
        self.assertEqual(done.order.filled_qty, 150)
        self.assertEqual(done.order.state, oms_states.FILLED)
        positions = [p for p in self.store.positions() if p.net_qty]
        self.assertEqual(positions[0].net_qty, 150)

    def test_multiple_partial_fills_and_duplicate_fill_are_safe(self) -> None:
        self.broker.prepare(SCENARIO_MULTIPLE_PARTIAL_FILLS)
        result = self.oms.submit(req("p2", quantity=150))
        boid = result.order.broker_order_id
        first = self.broker.fill(boid, 50, Decimal("100"), trade_id="T-DUP")
        self.oms.sync_order("p2")
        self.broker.inject_duplicate_fill(boid, first.trade_id, 50, Decimal("100"))
        synced = self.oms.sync_order("p2")
        # Duplicate trade ids must not invent extra filled quantity.
        self.assertEqual(synced.order.filled_qty, 50)
        self.broker.fill(boid, 100, Decimal("100"))
        again = self.oms.sync_order("p2")
        self.assertEqual(again.order.filled_qty, 150)

    def test_immediate_rejection(self) -> None:
        self.broker.prepare(SCENARIO_IMMEDIATE_REJECTION)
        result = self.oms.submit(req("r1"))
        self.assertEqual(result.outcome, OUTCOME_REJECTED)
        self.assertEqual(result.order.state, oms_states.REJECTED)

    def test_timeout_is_unknown_and_is_not_resubmitted(self) -> None:
        self.broker.prepare(SCENARIO_SUBMISSION_TIMEOUT)
        result = self.oms.submit(req("t1"))
        self.assertEqual(result.outcome, OUTCOME_UNCERTAIN)
        self.assertEqual(result.order.state, oms_states.UNCERTAIN)
        self.assertEqual(map_oms_state(result.order.state), UNKNOWN)
        replay = self.oms.submit(req("t1"))
        self.assertEqual(replay.outcome, OUTCOME_DUPLICATE)
        submits = [c for c in self.broker.calls if c[0] == "submit"]
        self.assertEqual(len(submits), 1)

    def test_unknown_after_accept_requires_reconciliation(self) -> None:
        self.broker.prepare(SCENARIO_UNKNOWN_OUTCOME)
        result = self.oms.submit(req("u1"))
        self.assertEqual(result.outcome, OUTCOME_UNCERTAIN)
        recon = reconcile_execution(
            now=T0,
            provenance="SYNTHETIC",
            internal_orders=[
                OrderView("u1", result.order.broker_order_id, "UNKNOWN", 150, 0, unresolved=True)
            ],
            broker_orders=[],
            fills=[],
            internal_positions=[],
            broker_positions=[],
            account_fresh=True,
            account_available=True,
        )
        self.assertEqual(recon.outcome, RECONCILIATION_REQUIRED)

    def test_duplicate_client_order_id_does_not_resubmit(self) -> None:
        first = self.oms.submit(req("d1"))
        second = self.oms.submit(req("d1"))
        self.assertEqual(first.outcome, OUTCOME_ACCEPTED)
        self.assertEqual(second.outcome, OUTCOME_DUPLICATE)
        self.assertEqual(sum(1 for c in self.broker.calls if c[0] == "submit"), 1)

    def test_recovery_after_rebuild_does_not_resubmit(self) -> None:
        self.oms.submit(req("rec1"))
        rebuilt = OrderManagementSystem(
            store=OmsStore(Path(self._tmp.name) / "oms.sqlite"),
            broker=self.broker,
            admission=RecordingAdmission(),
            rate_controller=CentralOrderRateController(),
            clock=self.clock,
        )
        recovered = rebuilt.recover_stranded()
        self.assertTrue(recovered)
        self.assertEqual(sum(1 for c in self.broker.calls if c[0] == "submit"), 1)

    def test_cancel_and_cancel_rejection_scenarios(self) -> None:
        accepted = self.oms.submit(req("c1"))
        cancelled = self.oms.cancel("c1")
        self.assertEqual(cancelled.order.state, oms_states.CANCELLED)
        self.broker.prepare("cancellation_rejection")
        opened = self.oms.submit(req("c2"))
        refused = self.oms.cancel("c2")
        self.assertNotEqual(refused.order.state, oms_states.FILLED)
        self.assertIn(opened.order.state, {oms_states.ACKED, oms_states.PARTIAL})

    def test_delayed_ack_duplicate_ack_and_connection_interruption(self) -> None:
        self.broker.prepare(SCENARIO_DELAYED_ACK)
        delayed = self.oms.submit(req("dack"))
        self.assertEqual(delayed.outcome, OUTCOME_ACCEPTED)
        self.broker.open_pending(delayed.order.broker_order_id)
        opened = self.oms.sync_order("dack")
        self.assertEqual(opened.order.state, oms_states.ACKED)
        self.oms.cancel("dack")

        self.broker.prepare(SCENARIO_DUPLICATE_ACK)
        acked = self.oms.submit(req("dupack"))
        dup = self.broker.duplicate_acknowledgement(acked.order.broker_tag)
        self.assertEqual(dup.broker_order_id, acked.order.broker_order_id)
        replay = self.oms.submit(req("dupack"))
        self.assertEqual(replay.outcome, OUTCOME_DUPLICATE)
        self.oms.cancel("dupack")

        self.broker.prepare(SCENARIO_CONNECTION_INTERRUPTION)
        interrupted = self.oms.submit(req("conn1"))
        self.assertEqual(interrupted.outcome, OUTCOME_UNCERTAIN)

        evidence = self.broker.inject_out_of_order_status(acked.order.broker_order_id)
        assert_synthetic(evidence)
        self.broker.prepare(SCENARIO_POSITION_DISCREPANCY)
        self.assertEqual(self.broker.labelled_positions()["genuine"], False)

    def test_simulated_path_cannot_activate_real_execution(self) -> None:
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)


class ReconciliationOutcomeTests(unittest.TestCase):
    def test_clean_discrepancy_stale_and_unknown(self) -> None:
        clean = reconcile_execution(
            now=T0,
            provenance="SYNTHETIC",
            internal_orders=[OrderView("a", "B1", "OPEN", 75, 75)],
            broker_orders=[OrderView("a", "B1", "OPEN", 75, 75)],
            fills=[FillView("f1", "a", 75)],
            internal_positions=[PositionView("NFO:X", 75)],
            broker_positions=[PositionView("NFO:X", 75)],
            account_fresh=True,
            account_available=True,
        )
        self.assertEqual(clean.outcome, CLEAN)
        mismatch = reconcile_execution(
            now=T0,
            provenance="SYNTHETIC",
            internal_orders=[OrderView("a", "B1", "OPEN", 75, 75)],
            broker_orders=[OrderView("a", "B1", "OPEN", 75, 75)],
            fills=[FillView("f1", "a", 75)],
            internal_positions=[PositionView("NFO:X", 75)],
            broker_positions=[PositionView("NFO:X", 0)],
            account_fresh=True,
            account_available=True,
        )
        self.assertEqual(mismatch.outcome, DISCREPANCY)
        stale = reconcile_execution(
            now=T0,
            provenance="SYNTHETIC",
            internal_orders=[],
            broker_orders=[],
            fills=[],
            internal_positions=[],
            broker_positions=[],
            account_fresh=False,
            account_available=True,
        )
        self.assertEqual(stale.outcome, STALE)

    def test_duplicate_fills_are_discrepancies(self) -> None:
        result = reconcile_execution(
            now=T0 + timedelta(seconds=1),
            provenance="SYNTHETIC",
            internal_orders=[OrderView("a", "B1", "FILLED", 75, 75)],
            broker_orders=[OrderView("a", "B1", "FILLED", 75, 75)],
            fills=[FillView("f1", "a", 75), FillView("f1", "a", 75)],
            internal_positions=[PositionView("NFO:X", 75)],
            broker_positions=[PositionView("NFO:X", 75)],
            account_fresh=True,
            account_available=True,
        )
        self.assertEqual(result.outcome, DISCREPANCY)
        self.assertIn("duplicate_fills", result.discrepancies)
