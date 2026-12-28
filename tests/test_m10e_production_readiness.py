"""M10E: production readiness, synthetic simulation, emergency stop and recovery."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.execution.gates import REAL_EXECUTION_AVAILABLE, broker_cancel_all_enabled, order_mutation_enabled  # noqa: E402
from src.execution.m9.contracts import (  # noqa: E402
    ClientOrderIdentity,
    ExecutionIntent,
    InstrumentIdentity,
    RiskDecision,
    StrategySignal,
    TradeCandidate,
)
from src.execution.m9.lifecycle import ExecutionLifecycle  # noqa: E402
from src.execution.m9.states import READY, REJECTED  # noqa: E402
from src.execution.m10.emergency import evaluate_m10_emergency_stop  # noqa: E402
from src.execution.m10.pilot import build_live_pilot_package  # noqa: E402
from src.execution.m10.production_readiness import PILLARS, build_production_readiness  # noqa: E402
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
from src.compliance.rate_control import CentralOrderRateController  # noqa: E402
from tests.test_m4_2_oms import FakeClock, RecordingAdmission, req  # noqa: E402

T0 = datetime(2026, 12, 26, 6, 30, tzinfo=timezone.utc)


class ProductionReadinessTests(unittest.TestCase):
    def test_twelve_pillars_fail_closed(self) -> None:
        report = build_production_readiness(
            now=T0,
            account={"genuine": True, "freshness": "FRESH", "source": "KITE_READ_ONLY", "reconciliation": {"status": "CLEAN"}},
            market={"status": "STALE", "freshness_5m": "STALE", "session_state": "WEEKEND", "provenance": "TRANSIENT_KITE_MEMORY"},
            risk={"owner_approved": True, "risk_profile_id": "risk-048a296946848830", "confirmation": {"confirmed": False}},
            static_ip={"classification": "NOT_CONFIGURED", "verified": False, "missing_evidence": ["static_ip_configuration"]},
        )
        names = [item["name"] for item in report["pillars"]]
        self.assertEqual(tuple(names), PILLARS)
        self.assertEqual(report["overall"], "NOT_READY")
        self.assertFalse(report["execution_ready"])
        self.assertFalse(report["recommend_live_activation"])
        self.assertTrue(report["assessment_does_not_authorize_execution"])
        for item in report["pillars"]:
            for key in (
                "status",
                "evidence",
                "timestamp",
                "provenance",
                "missing_requirements",
                "required_action",
                "owner_or_external_dependency",
            ):
                self.assertIn(key, item)
        self.assertIn("static_ip", report["critical_unready"])
        self.assertIn("order_execution", report["critical_unready"])
        self.assertIn("broker_rms", report["critical_unready"])

    def test_recovery_includes_unexpected_egress_change(self) -> None:
        ids = set(procedure_ids())
        required = {
            "expired_broker_session",
            "network_loss",
            "unexpected_egress_ip_change",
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

    def test_emergency_stop_prepares_without_transmitting(self) -> None:
        report = evaluate_m10_emergency_stop(
            now=T0,
            local_stop_active=True,
            admission_refused=True,
            outstanding_orders=[{"client_order_id": "c1", "broker_order_id": "B1"}],
        )
        self.assertTrue(report.admission_blocked)
        self.assertTrue(report.mutation_blocked)
        self.assertEqual(report.outstanding_orders, ["c1"])
        self.assertTrue(report.prepared_cancellations[0].prepared)
        self.assertFalse(report.prepared_cancellations[0].transmitted)
        self.assertFalse(report.broker_cancellation_verified)
        self.assertTrue(report.local_flag_is_not_broker_proof)
        self.assertEqual(report.live_cancel_all, "DISABLED")
        self.assertIs(broker_cancel_all_enabled(), False)

    def test_ui_and_pilot_keep_execution_unavailable(self) -> None:
        view = build_m10_readiness_view(
            now=T0,
            readiness={"overall": "NOT_READY", "ui_status": {"quote_freshness": "NOT_READY"}},
            account={"genuine": True, "connection_state": "CONNECTED", "freshness": "FRESH"},
        )
        self.assertTrue(view["execution_disabled"])
        self.assertFalse(view["execution_ready"])
        self.assertFalse(view["live_pilot"]["recommend_live_activation"])
        self.assertTrue(view["assessment_does_not_authorize_execution"])
        rows = dict((label, text) for label, text, _k in _m10_readiness_rows(type("S", (), {"m10_readiness": view})()))
        self.assertIn("not verified", rows["M10 Static IP"])
        self.assertEqual(rows["M10 Broker RMS"], "UNVERIFIED")
        self.assertEqual(rows["M10 Live Execution"], "UNAVAILABLE")
        self.assertEqual(rows["M10 Execution"], "DISABLED")
        self.assertIn("NOT AUTHORIZED", rows["M10 Live Pilot"])
        package = build_live_pilot_package()
        self.assertFalse(package["recommend_live_activation"])
        self.assertEqual(package["production_readiness_scorecard"]["overall"], "NOT_READY")
        for key in (
            "authentication_evidence",
            "ops_evidence",
            "order_tagging_evidence",
            "broker_rms_evidence",
            "owner_decisions",
            "external_approvals_required",
            "emergency_stop_evidence",
        ):
            self.assertIn(key, package)
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)

    def test_simulated_cancel_and_unknown_cancel_remain_distinct(self) -> None:
        completed = evaluate_m10_emergency_stop(
            now=T0,
            local_stop_active=True,
            admission_refused=True,
            outstanding_orders=[{"client_order_id": "c1", "broker_order_id": "B1"}],
            simulated_cancel_report={"status": "COMPLETED"},
            broker_open_orders_after=[],
            remaining_positions={},
            reconciliation_status="CLEAN",
        )
        self.assertTrue(completed.broker_cancellation_verified)
        self.assertFalse(any(item.transmitted for item in completed.prepared_cancellations))
        unknown = evaluate_m10_emergency_stop(
            now=T0,
            local_stop_active=True,
            admission_refused=True,
            outstanding_orders=[{"client_order_id": "c1", "broker_order_id": "B1"}],
            simulated_cancel_report={"status": "UNKNOWN"},
            broker_open_orders_after=["B1"],
            remaining_positions={"NFO:X": 75},
            reconciliation_status="RECONCILIATION_REQUIRED",
        )
        self.assertFalse(unknown.broker_cancellation_verified)
        self.assertTrue(unknown.local_flag_is_not_broker_proof)
        self.assertEqual(unknown.live_cancel_all, "DISABLED")


class SyntheticLifecycleTests(unittest.TestCase):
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

    def test_candidate_risk_intent_and_partial_full_fill(self) -> None:
        instrument = InstrumentIdentity(exchange="NFO", tradingsymbol="NIFTY26JAN24000CE", lot_size=75).validate()
        life = ExecutionLifecycle()
        signal = StrategySignal(
            signal_id="sig-m10e",
            instrument=instrument,
            side="BUY",
            created_at=T0,
            provenance="SYNTHETIC",
        ).validate()
        life.create_from_signal(signal, now=T0)
        candidate = TradeCandidate(
            candidate_id="cand-m10e",
            signal_id="sig-m10e",
            instrument=instrument,
            side="BUY",
            quantity=150,
            created_at=T0,
            provenance="SYNTHETIC",
        ).validate()
        life.attach_candidate("sig-m10e", candidate, now=T0)
        rejected = RiskDecision(
            decision_id="dec-reject",
            candidate_id="cand-m10e",
            approved=False,
            reason="synthetic_risk_reject",
            decided_at=T0,
            limits_source="approved_risk_profile",
        ).validate()
        # A separate lifecycle proves risk rejection without submitting.
        reject_life = ExecutionLifecycle()
        reject_life.create_from_signal(signal, now=T0)
        reject_life.attach_candidate("sig-m10e", candidate, now=T0)
        rejected_order = reject_life.apply_risk("sig-m10e", rejected, now=T0)
        self.assertEqual(rejected_order.state, REJECTED)
        approved = RiskDecision(
            decision_id="dec-m10e",
            candidate_id="cand-m10e",
            approved=True,
            reason="within_limits",
            decided_at=T0,
            limits_source="approved_risk_profile",
        ).validate()
        ready = life.apply_risk("sig-m10e", approved, now=T0)
        self.assertEqual(ready.state, READY)
        intent = ExecutionIntent(
            intent_id="int-m10e",
            candidate_id="cand-m10e",
            decision_id="dec-m10e",
            identity=ClientOrderIdentity("m10e-p", "idem-m10e-p", "corr-m10e-p").validate(),
            instrument=instrument,
            side="BUY",
            quantity=150,
            order_type="LIMIT",
            product="NRML",
            created_at=T0,
            provenance="SYNTHETIC",
            price=Decimal("101.5"),
        ).validate()
        life.attach_intent("sig-m10e", intent, now=T0)
        self.assertEqual(intent.provenance, "SYNTHETIC")
        self.broker.prepare(SCENARIO_PARTIAL_FILL)
        submitted = self.oms.submit(req("m10e-p", quantity=150))
        self.assertEqual(submitted.outcome, OUTCOME_ACCEPTED)
        boid = submitted.order.broker_order_id
        self.broker.apply_partial_fill(boid, 75, Decimal("101.5"))
        partial = self.oms.sync_order("m10e-p")
        self.assertEqual(partial.order.filled_qty, 75)
        self.broker.prepare(SCENARIO_COMPLETE_FILL)
        self.broker.apply_complete_fill(boid, Decimal("101.5"))
        done = self.oms.sync_order("m10e-p")
        self.assertEqual(done.order.state, oms_states.FILLED)

    def test_rejection_timeout_unknown_and_duplicate(self) -> None:
        self.broker.prepare(SCENARIO_IMMEDIATE_REJECTION)
        rejected = self.oms.submit(req("m10e-r"))
        self.assertEqual(rejected.outcome, OUTCOME_REJECTED)
        self.broker.prepare(SCENARIO_SUBMISSION_TIMEOUT)
        timed = self.oms.submit(req("m10e-t"))
        self.assertEqual(timed.outcome, OUTCOME_UNCERTAIN)
        duplicate = self.oms.submit(req("m10e-t"))
        self.assertEqual(duplicate.outcome, OUTCOME_DUPLICATE)

    def test_unknown_after_accept_stays_unresolved(self) -> None:
        self.broker.prepare(SCENARIO_UNKNOWN_OUTCOME)
        unknown = self.oms.submit(req("m10e-u"))
        self.assertEqual(unknown.outcome, OUTCOME_UNCERTAIN)
