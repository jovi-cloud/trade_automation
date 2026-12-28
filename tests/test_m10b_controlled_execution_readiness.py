"""M10B: complete pre-trade gate, simulated OMS lifecycle, estop, recovery, UI."""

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
from src.desktop_app.models import DashboardSnapshot  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled  # noqa: E402
from src.execution.m9.reconciliation import CLEAN, OrderView, PositionView, FillView, reconcile_execution  # noqa: E402
from src.execution.m10.emergency import evaluate_m10_emergency_stop  # noqa: E402
from src.execution.m10.pilot import build_live_pilot_package  # noqa: E402
from src.execution.m10.pretrade import (  # noqa: E402
    M10PretradeEvidence,
    evaluate_m10_pretrade_gate,
    passing_synthetic_flags,
)
from src.execution.m10.readiness import build_m10_readiness_view  # noqa: E402
from src.execution.m10.recovery import procedure_ids, recovery_procedures  # noqa: E402
from src.execution.oms.fault_injectable import (  # noqa: E402
    SCENARIO_COMPLETE_FILL,
    SCENARIO_IMMEDIATE_REJECTION,
    SCENARIO_PARTIAL_FILL,
    SCENARIO_SUBMISSION_TIMEOUT,
    SCENARIO_UNKNOWN_OUTCOME,
    FaultInjectableSimulatedBroker,
)
from src.execution.oms.service import (  # noqa: E402
    OUTCOME_ACCEPTED,
    OUTCOME_DUPLICATE,
    OUTCOME_REJECTED,
    OUTCOME_UNCERTAIN,
    OrderManagementSystem,
)
from src.execution.oms.store import OmsStore  # noqa: E402
from src.execution.oms import states as oms_states  # noqa: E402
from src.qorvex_ui.screens import _m10_readiness_rows  # noqa: E402
from tests.test_m4_2_oms import FakeClock, RecordingAdmission, req  # noqa: E402

T0 = datetime(2026, 1, 5, 4, 0, tzinfo=timezone.utc)
LIMITS = {
    "per_trade_risk": "100",
    "daily_loss_ceiling": "400",
    "max_trades_per_day": 3,
    "max_open_positions": 1,
    "max_exposure": "10000",
    "max_spread_pct": "2",
    "min_volume": 100,
    "max_quote_age_seconds": 10,
}


class PretradeGateTests(unittest.TestCase):
    def test_missing_evidence_fails_closed(self) -> None:
        result = evaluate_m10_pretrade_gate(M10PretradeEvidence(), now=T0)
        self.assertFalse(result.allowed)
        self.assertTrue(any(r.startswith("missing_or_unverified:") for r in result.reasons))
        self.assertIn("missing_or_unverified:static_ip_readiness", result.reasons)
        self.assertIn("order_execution_disabled", result.reasons)

    def test_stale_or_malformed_evidence_fails_closed(self) -> None:
        flags = passing_synthetic_flags()
        flags["fresh_available_funds"] = "STALE"
        result = evaluate_m10_pretrade_gate(
            M10PretradeEvidence(flags=flags, risk_limits=LIMITS, risk_profile_id="risk-048a296946848830", provenance="SYNTHETIC"),
            now=T0,
        )
        self.assertFalse(result.allowed)
        self.assertIn("malformed_evidence:fresh_available_funds", result.reasons)

    def test_complete_evidence_still_cannot_enable_execution(self) -> None:
        result = evaluate_m10_pretrade_gate(
            M10PretradeEvidence(
                flags=passing_synthetic_flags(),
                risk_limits=LIMITS,
                risk_profile_id="risk-048a296946848830",
                provenance="SYNTHETIC",
            ),
            now=T0,
        )
        self.assertFalse(result.allowed)
        self.assertIn("order_execution_disabled", result.reasons)
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)


class SimulatedLifecycleTests(unittest.TestCase):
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

    def test_submission_ack_partial_complete_and_reconciliation(self) -> None:
        self.broker.prepare(SCENARIO_PARTIAL_FILL)
        submitted = self.oms.submit(req("m10p", quantity=150))
        self.assertEqual(submitted.outcome, OUTCOME_ACCEPTED)
        self.assertEqual(submitted.order.state, oms_states.ACKED)
        boid = submitted.order.broker_order_id
        self.broker.apply_partial_fill(boid, 75, Decimal("101.5"))
        partial = self.oms.sync_order("m10p")
        self.assertEqual(partial.order.filled_qty, 75)
        self.broker.prepare(SCENARIO_COMPLETE_FILL)
        self.broker.apply_complete_fill(boid, Decimal("101.5"))
        done = self.oms.sync_order("m10p")
        self.assertEqual(done.order.state, oms_states.FILLED)
        recon = reconcile_execution(
            now=T0,
            provenance="SYNTHETIC",
            internal_orders=[OrderView("m10p", boid, "FILLED", 150, 150)],
            broker_orders=[OrderView("m10p", boid, "FILLED", 150, 150)],
            fills=[FillView("f1", "m10p", 75), FillView("f2", "m10p", 75)],
            internal_positions=[PositionView("NFO:X", 150)],
            broker_positions=[PositionView("NFO:X", 150)],
            account_fresh=True,
            account_available=True,
        )
        self.assertEqual(recon.outcome, CLEAN)
        self.assertTrue(self.store.verify_event_chain() == [])

    def test_rejection_does_not_create_a_working_order(self) -> None:
        self.broker.prepare(SCENARIO_IMMEDIATE_REJECTION)
        rejected = self.oms.submit(req("m10r"))
        self.assertEqual(rejected.outcome, OUTCOME_REJECTED)

    def test_timeout_is_unknown_and_duplicate_does_not_resubmit(self) -> None:
        self.broker.prepare(SCENARIO_SUBMISSION_TIMEOUT)
        timed = self.oms.submit(req("m10t"))
        self.assertEqual(timed.outcome, OUTCOME_UNCERTAIN)
        replay = self.oms.submit(req("m10t"))
        self.assertEqual(replay.outcome, OUTCOME_DUPLICATE)
        self.assertEqual(sum(1 for c in self.broker.calls if c[0] == "submit"), 1)

    def test_unknown_after_accept_stays_unresolved(self) -> None:
        self.broker.prepare(SCENARIO_UNKNOWN_OUTCOME)
        unknown = self.oms.submit(req("m10u"))
        self.assertEqual(unknown.outcome, OUTCOME_UNCERTAIN)

    def test_cancellation_simulation(self) -> None:
        opened = self.oms.submit(req("m10c"))
        cancelled = self.oms.cancel("m10c")
        self.assertEqual(opened.outcome, OUTCOME_ACCEPTED)
        self.assertEqual(cancelled.order.state, oms_states.CANCELLED)


class EmergencyRecoveryUiTests(unittest.TestCase):
    def test_local_stop_prepares_but_does_not_transmit_cancellations(self) -> None:
        report = evaluate_m10_emergency_stop(
            now=T0,
            local_stop_active=True,
            admission_refused=True,
            outstanding_orders=[{"client_order_id": "c1", "broker_order_id": "B1"}],
            simulated_cancel_report=None,
            broker_open_orders_after=["B1"],
            remaining_positions={"NFO:X": 75},
            reconciliation_status="RECONCILIATION_REQUIRED",
        )
        self.assertTrue(report.admission_blocked)
        self.assertTrue(report.mutation_blocked)
        self.assertEqual(report.outstanding_orders, ["c1"])
        self.assertTrue(report.prepared_cancellations[0].prepared)
        self.assertFalse(report.prepared_cancellations[0].transmitted)
        self.assertFalse(report.broker_cancellation_verified)
        self.assertTrue(report.local_flag_is_not_broker_proof)
        self.assertEqual(report.live_cancel_all, "DISABLED")

    def test_simulated_cancel_evidence_can_verify_without_live_cancel(self) -> None:
        report = evaluate_m10_emergency_stop(
            now=T0,
            local_stop_active=True,
            admission_refused=True,
            outstanding_orders=[{"client_order_id": "c1", "broker_order_id": "B1"}],
            simulated_cancel_report={"status": "COMPLETED"},
            broker_open_orders_after=[],
            remaining_positions={},
            reconciliation_status="CLEAN",
        )
        self.assertTrue(report.broker_cancellation_verified)
        self.assertFalse(any(item.transmitted for item in report.prepared_cancellations))

    def test_recovery_procedures_cover_required_incidents(self) -> None:
        ids = set(procedure_ids())
        required = {
            "expired_broker_session",
            "network_loss",
            "collector_failure",
            "engine_crash",
            "ui_crash",
            "database_outage",
            "unknown_order_outcome",
            "duplicate_order_suspicion",
            "partial_fill_discrepancy",
            "broker_rejection",
            "emergency_stop_activation",
            "account_position_discrepancy",
        }
        self.assertTrue(required <= ids)
        for item in recovery_procedures():
            for key in (
                "detection",
                "immediate_containment",
                "safe_operating_state",
                "evidence_collection",
                "recovery_steps",
                "verification",
                "owner_authorization_required",
            ):
                self.assertIn(key, item)

    def test_ui_and_pilot_keep_execution_disabled(self) -> None:
        self.assertIn("m10_readiness", DashboardSnapshot.__dataclass_fields__)
        missing = _m10_readiness_rows(type("S", (), {"m10_readiness": None})())
        labels = dict((label, text) for label, text, _k in missing)
        self.assertEqual(labels["M10 Execution"], "DISABLED")
        view = build_m10_readiness_view(now=T0, readiness={"overall": "NOT_READY", "ui_status": {}}, account={})
        self.assertTrue(view["execution_disabled"])
        self.assertFalse(view["execution_ready"])
        self.assertTrue(view["execution_infrastructure_implemented"])
        self.assertTrue(view["execution_readiness_incomplete"])
        rows = dict((label, text) for label, text, _k in _m10_readiness_rows(type("S", (), {"m10_readiness": view})()))
        self.assertEqual(rows["M10 Execution"], "DISABLED")
        self.assertIn("NOT AUTHORIZED", rows["M10 Live Pilot"])
        package = build_live_pilot_package()
        self.assertFalse(package["recommend_live_activation"])
        self.assertTrue(package["live_execution_disabled"])
        self.assertTrue(package["separate_owner_authorization_required"])
