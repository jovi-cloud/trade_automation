"""QORVEX P6: Operational Readiness & Broker Approval Preparation tests."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from src.compliance import (
    ALGO_MODE_GENERIC,
    MODE_FUTURE_LIVE_READINESS,
    AuditTrailStore,
    CentralOrderRateController,
    EmergencyStopController,
    EmergencyStopError,
    LiveReadinessConfig,
    LiveReadinessError,
    OrderIdentification,
    RateLimitConfig,
    StaticIpConfig,
    StaticIpVerificationService,
    StrategyGovernanceRegistry,
    assert_live_readiness,
    evaluate_live_readiness,
)
from src.execution import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.authorisation import (
    INTENT_ENTRY,
    SIDE_BUY,
    OrderAuthorisation,
    build_order_authorisation,
)
from src.execution.broker_models import (
    BROKER_ORDER_OPEN,
    BrokerOrderView,
    BrokerReadSnapshot,
)
from src.execution.gateway import ExecutionGateway, ExecutionGatewayError
from src.execution.ledger import BrokerOrderLedger, STATE_ACKED, STATE_UNCERTAIN
from src.execution.mock_kite import MockBrokerEvent, MockKiteAdapter
from src.execution.reconciliation import OrderReconciliationEngine
from src.operational_risk import option_sizing as sz


def _make_auth(
    trace_id: str,
    *,
    ident: OrderIdentification | None = None,
    now: datetime | None = None,
) -> OrderAuthorisation:
    sizing = sz.SizingDecision(
        approved=True,
        reason_code="OK",
        reason_detail="OK",
        candidate_id="cand-p6",
        symbol="NIFTY26DEC25800CE",
        lots=1,
        quantity=75,
        per_lot_worst_loss=Decimal("750"),
        worst_case_total_loss=Decimal("750"),
        exposure=Decimal("7500"),
    )
    risk_snapshot = {
        "risk_settings": {
            "per_trade_risk": "100",
            "daily_loss_ceiling": "400",
            "max_trades_per_day": 3,
            "max_open_positions": 1,
            "max_exposure": "10000",
            "max_spread_pct": "2",
            "min_volume": 100,
            "max_quote_age_seconds": 10,
            "max_metadata_age_days": 7,
        },
        "risk_bounds": {
            "per_trade_risk": ["100", "5000"],
            "daily_loss_ceiling": ["100", "10000"],
            "max_trades_per_day": [1, 10],
            "max_open_positions": [1, 3],
            "max_exposure": ["10000", "500000"],
            "max_spread_pct": ["0.5", "5"],
            "min_volume": [1, 1000],
            "max_quote_age_seconds": [1, 30],
            "max_metadata_age_days": [1, 30],
        },
        "cost_per_lot": {"transaction_costs": "10", "slippage": "5"},
        "lots": 1,
        "quantity": 75,
    }
    return build_order_authorisation(
        decision=sizing,
        risk_snapshot=risk_snapshot,
        contract_id="NFO:NIFTY26DEC25800CE",
        intent_type=INTENT_ENTRY,
        side=SIDE_BUY,
        trace_id=trace_id,
        created_at=now or datetime.now(timezone.utc),
        order_identification=ident,
    )


class _TimeoutAdapter:
    name = "TimeoutMockAdapter"

    def submit(self, auth: OrderAuthorisation):
        raise TimeoutError("simulated_broker_network_timeout")


class P6EmergencyStopRaceTests(unittest.TestCase):
    def test_01_stop_before_admission_and_after_rate_admission(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            audit = AuditTrailStore(tmp_dir / "audit.sqlite")
            estop = EmergencyStopController(tmp_dir / "estop.sqlite", audit_store=audit)
            rc = CentralOrderRateController(
                config=RateLimitConfig(exchange_limits_ops={"NFO": 10}, broker_limit_ops=5),
                db_path=tmp_dir / "rc.sqlite",
                audit_store=audit,
            )
            adapter = MockKiteAdapter()
            gw = ExecutionGateway(
                BrokerOrderLedger(tmp_dir / "ledger.sqlite"),
                adapter,
                audit_store=audit,
                rate_controller=rc,
                emergency_stop=estop,
            )

            # A. Stop activated before admission
            estop.activate_stop(actor="OPERATOR", reason="pre_halt", correlation_id="e1")
            with self.assertRaises(ExecutionGatewayError) as ctx1:
                gw.submit(_make_auth("tr-pre"))
            self.assertIn("emergency_stop_refused", str(ctx1.exception))
            self.assertEqual(len(adapter.submit_calls), 0)

            # B. Stop activated AFTER rate admission, before adapter submission
            estop.authorize_recovery(
                actor="OWNER",
                actor_type="HUMAN_OWNER",
                reason="clear",
                correlation_id="e2",
            )

            orig_check = rc.check_and_consume

            def _check_and_trip_stop(**kwargs):
                dec = orig_check(**kwargs)
                estop.activate_stop(actor="OPERATOR", reason="mid_race_halt", correlation_id="e3")
                return dec

            rc.check_and_consume = _check_and_trip_stop  # type: ignore[method-assign]
            with self.assertRaises(ExecutionGatewayError) as ctx2:
                gw.submit(_make_auth("tr-mid"))
            self.assertIn("emergency_stop_refused", str(ctx2.exception))
            # Adapter was NEVER called!
            self.assertEqual(len(adapter.submit_calls), 0)

    def test_02_stop_during_inflight_submission_restart_and_unauthorised_recovery(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            audit = AuditTrailStore(tmp_dir / "audit.sqlite")
            estop = EmergencyStopController(tmp_dir / "estop.sqlite", audit_store=audit)

            def _on_submit(_auth: OrderAuthorisation) -> None:
                # Simulate operator hitting emergency stop while network submit is in flight
                estop.activate_stop(actor="OPERATOR", reason="inflight_halt", correlation_id="e-inf")

            adapter = MockKiteAdapter(on_submit=_on_submit)
            ledger_path = tmp_dir / "ledger.sqlite"
            gw = ExecutionGateway(
                BrokerOrderLedger(ledger_path),
                adapter,
                audit_store=audit,
                emergency_stop=estop,
            )

            # In-flight submission completes and is faithfully recorded
            out = gw.submit(_make_auth("tr-inflight"))
            self.assertEqual(out.record.state, STATE_ACKED)

            # Subsequent admission is blocked
            with self.assertRaises(ExecutionGatewayError) as ctx1:
                gw.submit(_make_auth("tr-after-inf"))
            self.assertIn("emergency_stop_refused", str(ctx1.exception))

            # Restart simulation: new EmergencyStopController + new ExecutionGateway remain blocked
            estop_restarted = EmergencyStopController(tmp_dir / "estop.sqlite", audit_store=audit)
            gw_restarted = ExecutionGateway(
                BrokerOrderLedger(ledger_path),
                MockKiteAdapter(),
                audit_store=audit,
                emergency_stop=estop_restarted,
            )
            with self.assertRaises(ExecutionGatewayError) as ctx2:
                gw_restarted.submit(_make_auth("tr-restart"))
            self.assertIn("emergency_stop_refused", str(ctx2.exception))

            # Unauthorised actor recovery is refused
            with self.assertRaises(EmergencyStopError):
                estop_restarted.authorize_recovery(
                    actor="AI_AGENT",
                    actor_type="SYSTEM",
                    reason="auto_resume",
                    correlation_id="e-unauth",
                )
            self.assertTrue(estop_restarted.read_state().stopped)

    def test_03_network_timeout_marks_uncertain_and_reconciles(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            ledger = BrokerOrderLedger(tmp_dir / "ledger.sqlite")
            gw = ExecutionGateway(ledger, _TimeoutAdapter())
            auth = _make_auth("tr-net-timeout")
            out = gw.submit(auth)
            self.assertEqual(out.record.state, STATE_UNCERTAIN)

            # Conflicting submission blocked while UNCERTAIN exists
            with self.assertRaises(ExecutionGatewayError):
                gw.submit(_make_auth("tr-net-conflict"))

            # Reconciliation resolves UNCERTAIN against broker read snapshot
            snap = BrokerReadSnapshot(
                complete=True,
                orders=(
                    BrokerOrderView(
                        broker_order_id="BRK-P6-1",
                        client_order_id=auth.client_order_id,
                        tradingsymbol="NIFTY26DEC25800CE",
                        exchange="NFO",
                        transaction_type="BUY",
                        quantity=75,
                        filled_quantity=0,
                        pending_quantity=75,
                        status=BROKER_ORDER_OPEN,
                        average_price=None,
                    ),
                ),
                trades=(),
                positions=(),
                detail="ok",
            )
            report = OrderReconciliationEngine(ledger).reconcile_snapshot(snap)
            self.assertTrue(report.matched)
            self.assertEqual(len(report.recoveries), 1)


class P6FutureLiveReadinessPolicyTests(unittest.TestCase):
    def test_04_readiness_policy_fails_closed_and_never_grants_live_permission(self) -> None:
        # Unconfigured fails closed with all 14 missing controls
        r_empty = evaluate_live_readiness(LiveReadinessConfig())
        self.assertFalse(r_empty.readiness_passed)
        self.assertFalse(r_empty.live_execution_authorised)
        self.assertEqual(len(r_empty.missing_or_failed), 14)

        with self.assertRaises(LiveReadinessError):
            assert_live_readiness(None)

        # All 14 readiness flags True -> readiness passes, but live_execution_authorised is STILL False
        full_cfg = LiveReadinessConfig(
            broker_exchange_approval_verified=True,
            broker_account_and_segments_verified=True,
            static_ip_whitelisted_with_broker=True,
            static_ip_verifier_ready=True,
            kite_session_valid=True,
            algo_id_mode_confirmed_with_broker=True,
            strategy_version_approved=True,
            persistent_audit_trail_ready=True,
            backup_and_recovery_policy_ready=True,
            rate_limits_configured=True,
            emergency_stop_ready=True,
            deterministic_risk_controls_ready=True,
            broker_rms_and_order_validation_verified=True,
            reconciliation_ready=True,
        )
        r_full = assert_live_readiness(full_cfg)
        self.assertTrue(r_full.readiness_passed)
        self.assertEqual(r_full.mode, MODE_FUTURE_LIVE_READINESS)
        self.assertFalse(r_full.live_execution_authorised)
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())

    def test_05_for_future_live_gateway_enforces_all_controls(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            tmp_dir = Path(tmp)
            audit = AuditTrailStore(tmp_dir / "audit.sqlite")
            gov = StrategyGovernanceRegistry(tmp_dir / "gov.sqlite", audit_store=audit)
            v = gov.register_version(
                strategy_id="nifty_index_decision_v1",
                strategy_version="3.0.0",
                strategy_config={"mode": "live_candidate"},
                code_release_id="17e3802",
                actor="DEV_1",
            )
            gov.start_validation(v.version_id, actor="SYSTEM")
            gov.record_validation_result(
                v.version_id, passed=True, evidence_refs=["ok.json"], actor="SYSTEM"
            )
            gov.approve_version(v.version_id, actor="OWNER", actor_type="HUMAN_OWNER")
            gov.deploy_version(v.version_id, actor="OWNER")
            rc = CentralOrderRateController(db_path=tmp_dir / "rc.sqlite", audit_store=audit)
            estop = EmergencyStopController(tmp_dir / "estop.sqlite", audit_store=audit)
            ip_ok = StaticIpVerificationService(
                StaticIpConfig(primary_ip="203.0.113.10"),
                ip_lookup_fn=lambda: "203.0.113.10",
                audit_store=audit,
            )
            full_cfg = LiveReadinessConfig(
                broker_exchange_approval_verified=True,
                broker_account_and_segments_verified=True,
                static_ip_whitelisted_with_broker=True,
                static_ip_verifier_ready=True,
                kite_session_valid=True,
                algo_id_mode_confirmed_with_broker=True,
                strategy_version_approved=True,
                persistent_audit_trail_ready=True,
                backup_and_recovery_policy_ready=True,
                rate_limits_configured=True,
                emergency_stop_ready=True,
                deterministic_risk_controls_ready=True,
                broker_rms_and_order_validation_verified=True,
                reconciliation_ready=True,
            )

            # Missing verifier fails closed
            with self.assertRaises(ExecutionGatewayError):
                ExecutionGateway.for_future_live(
                    BrokerOrderLedger(tmp_dir / "l1.sqlite"),
                    MockKiteAdapter(),
                    live_readiness=full_cfg,
                    audit_store=audit,
                    governance_registry=gov,
                    strategy_version_id=v.version_id,
                    rate_controller=rc,
                    emergency_stop=estop,
                    static_ip_verifier=None,
                )

            gw = ExecutionGateway.for_future_live(
                BrokerOrderLedger(tmp_dir / "l2.sqlite"),
                MockKiteAdapter(),
                live_readiness=full_cfg,
                audit_store=audit,
                governance_registry=gov,
                strategy_version_id=v.version_id,
                rate_controller=rc,
                emergency_stop=estop,
                static_ip_verifier=ip_ok,
            )
            # Without algo identification, submit MUST fail closed
            with self.assertRaises(ExecutionGatewayError) as ctx:
                gw.submit(_make_auth("tr-no-algo"))
            self.assertIn("algo_identification_required", str(ctx.exception))

            # With valid algo identification, all controls pass in mock/offline mode
            ident = OrderIdentification(
                registration_mode=ALGO_MODE_GENERIC,
                generic_algo_id="GENERIC_RETAIL_01",
                broker_order_tag="qrxp6",
                strategy_version_id=v.version_id,
                decision_id="dec-p6",
                correlation_id="corr-p6",
                identifier_source="TEST_VERIFIED",
            )
            out = gw.submit(_make_auth("tr-with-algo", ident=ident))
            self.assertEqual(out.record.state, STATE_ACKED)


if __name__ == "__main__":
    unittest.main()
