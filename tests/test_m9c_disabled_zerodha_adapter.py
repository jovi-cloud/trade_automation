"""M9C: disabled Zerodha adapter, mutation boundary, safety, estop, UI readiness."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED, READ_ONLY_ACCOUNT_ACCESS_ENABLED  # noqa: E402
from src.compliance.rate_control import CentralOrderRateController  # noqa: E402
from src.desktop_app.models import DashboardSnapshot  # noqa: E402
from src.execution.gates import (  # noqa: E402
    REAL_EXECUTION_AVAILABLE,
    broker_cancel_all_enabled,
    order_mutation_enabled,
)
from src.execution.m9.compliance import compliance_matrix, compliance_ready  # noqa: E402
from src.execution.m9.disabled_zerodha_adapter import (  # noqa: E402
    DisabledExecutionError,
    DisabledZerodhaExecutionAdapter,
    build_place_payload,
    classify_kite_error,
    parse_place_response,
)
from src.execution.m9.emergency import (  # noqa: E402
    evaluate_emergency_stop,
    local_stop_does_not_prove_broker_cancel,
    request_simulated_cancel_all,
)
from src.execution.m9.network_boundary import MutationNetworkSpy, is_mutation_request  # noqa: E402
from src.execution.m9.pretrade_gate import (  # noqa: E402
    PretradeEvidence,
    evaluate_pretrade_gate,
    passing_synthetic_flags,
)
from src.execution.m9.readiness import build_m9_execution_view  # noqa: E402
from src.execution.oms.mock_broker import DeterministicMockBroker  # noqa: E402
from src.execution.oms.service import ExecutionDisabledError, OrderManagementSystem  # noqa: E402
from src.execution.oms.store import OmsStore  # noqa: E402
from src.qorvex_ui.screens import _m9_execution_rows  # noqa: E402
from tests.test_m4_2_oms import FakeClock, RecordingAdmission  # noqa: E402

T0 = datetime(2026, 1, 5, 4, 0, tzinfo=timezone.utc)


def _payload():
    from types import SimpleNamespace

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


class DisabledAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.spy = MutationNetworkSpy()
        self.adapter = DisabledZerodhaExecutionAdapter(self.spy)

    def test_documented_payload_uses_only_known_fields(self) -> None:
        body = build_place_payload(_payload())
        self.assertEqual(body["variety"], "regular")
        self.assertEqual(body["tag"], _payload().tag)
        self.assertNotIn("algo_id", body)

    def test_parse_place_response_requires_order_id(self) -> None:
        ack = parse_place_response({"data": {"order_id": "240101000001"}}, received_at=T0)
        self.assertEqual(ack.broker_order_id, "240101000001")

    def test_mutations_are_refused_locally_with_zero_network_requests(self) -> None:
        with self.assertRaises(DisabledExecutionError):
            self.adapter.submit(_payload())
        with self.assertRaises(DisabledExecutionError):
            self.adapter.request_modification("OID1", price=Decimal("101"))
        with self.assertRaises(DisabledExecutionError):
            self.adapter.request_cancellation("OID1")
        with self.assertRaises(DisabledExecutionError):
            self.adapter.cancel_all()
        self.spy.assert_no_mutation_transmitted()
        self.assertEqual(self.spy.mutation_request_count, 0)
        self.assertGreaterEqual(len(self.spy.blocked_local), 4)

    def test_spy_detects_mutation_urls_if_they_were_ever_sent(self) -> None:
        self.assertTrue(is_mutation_request("POST", "https://api.kite.trade/orders/regular"))
        self.assertTrue(is_mutation_request("PUT", "https://api.kite.trade/orders/regular/1"))
        self.assertTrue(is_mutation_request("DELETE", "https://api.kite.trade/orders/regular/1"))
        self.assertFalse(is_mutation_request("GET", "https://api.kite.trade/orders"))
        with self.assertRaises(RuntimeError):
            self.spy.request("POST", "https://api.kite.trade/orders/regular")
        self.assertEqual(self.spy.mutation_request_count, 1)

    def test_oms_refuses_disabled_adapter_while_mutation_disabled(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        try:
            with self.assertRaises(ExecutionDisabledError):
                OrderManagementSystem(
                    store=OmsStore(Path(tmp.name) / "oms.sqlite"),
                    broker=self.adapter,
                    admission=RecordingAdmission(),
                    rate_controller=CentralOrderRateController(),
                    clock=FakeClock(),
                )
        finally:
            tmp.cleanup()

    def test_error_classification(self) -> None:
        self.assertEqual(classify_kite_error("TokenException: session expired"), "SESSION_EXPIRED")
        self.assertEqual(classify_kite_error("HTTP 429 Too many requests"), "RATE_LIMITED")
        self.assertEqual(classify_kite_error("timeout waiting for broker"), "TIMEOUT")


class PretradeAndEmergencyTests(unittest.TestCase):
    def test_missing_evidence_fails_closed(self) -> None:
        result = evaluate_pretrade_gate(PretradeEvidence(), now=T0)
        self.assertFalse(result.allowed)
        self.assertTrue(any(r.startswith("missing_or_unverified:") for r in result.reasons))
        self.assertIn("order_execution_disabled", result.reasons)

    def test_complete_evidence_still_cannot_enable_execution(self) -> None:
        evidence = PretradeEvidence(
            flags=passing_synthetic_flags(),
            risk_limits={
                "per_trade_risk": "100",
                "daily_loss_ceiling": "400",
                "max_trades_per_day": 3,
                "max_open_positions": 1,
                "max_exposure": "10000",
                "max_spread_pct": "2",
                "min_volume": 100,
                "max_quote_age_seconds": 10,
            },
            risk_profile_id="risk-048a296946848830",
            provenance="SYNTHETIC",
        )
        result = evaluate_pretrade_gate(evidence, now=T0)
        self.assertFalse(result.allowed)
        self.assertIn("order_execution_disabled", result.reasons)

    def test_local_estop_is_not_broker_cancel_proof(self) -> None:
        report = evaluate_emergency_stop(
            now=T0,
            local_stop_active=True,
            admission_refused=True,
            mutation_refused=True,
            simulated_cancel_report=None,
            broker_open_orders_after=["OID-OPEN"],
            reconciliation_status="RECONCILIATION_REQUIRED",
        )
        self.assertTrue(report.admission_blocked)
        self.assertTrue(report.mutation_blocked)
        self.assertFalse(report.broker_cancellation_verified)
        self.assertTrue(local_stop_does_not_prove_broker_cancel(report))

    def test_simulated_cancel_all_works_only_on_mock_broker(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        try:
            clock = FakeClock()
            broker = DeterministicMockBroker(clock=clock)
            oms = OrderManagementSystem(
                store=OmsStore(Path(tmp.name) / "oms.sqlite"),
                broker=broker,
                admission=RecordingAdmission(),
                rate_controller=CentralOrderRateController(),
                clock=clock,
            )
            from tests.test_m4_2_oms import req

            oms.submit(req("e1"))
            report = request_simulated_cancel_all(oms, operator="OPERATOR", reason="m9-test", now=clock())
            self.assertIn(report.status, {"COMPLETED", "INCOMPLETE"})
        finally:
            tmp.cleanup()


class ComplianceAndUiTests(unittest.TestCase):
    def test_compliance_matrix_does_not_claim_legal_compliance(self) -> None:
        self.assertFalse(compliance_ready())
        rows = compliance_matrix()
        self.assertGreaterEqual(len(rows), 13)
        classes = {r.classification for r in rows}
        self.assertTrue({"IMPLEMENTED", "NOT_CONFIGURED", "REQUIRES_OWNER_DECISION"} <= classes)

    def test_readiness_view_keeps_execution_disabled(self) -> None:
        view = build_m9_execution_view(now=T0, readiness={"overall": "NOT_READY", "ui_status": {}}, account={})
        self.assertTrue(view["execution_disabled"])
        self.assertFalse(view["execution_ready"])
        self.assertFalse(view["network_mutation_transmitted"])
        self.assertEqual(view["adapter"], "DISABLED_ZERODHA")

    def test_ui_rows_fail_closed_without_payload_and_show_disabled_with_payload(self) -> None:
        missing = DashboardSnapshot.__dataclass_fields__  # existence check only
        self.assertIn("m9_execution", missing)
        snap = _minimal_dashboard(None)
        rows = dict((label, text) for label, text, _k in _m9_execution_rows(snap))
        self.assertEqual(rows["M9 Execution"], "DISABLED")
        view = build_m9_execution_view(now=T0)
        snap2 = _minimal_dashboard(view)
        rows2 = dict((label, text) for label, text, _k in _m9_execution_rows(snap2))
        self.assertEqual(rows2["M9 Execution"], "DISABLED")
        self.assertEqual(rows2["M9 Network Mutation"], "NONE TRANSMITTED")
        self.assertIn("STRATEGY SIGNAL NEVER BECOMES AN ORDER", rows2["M9 Signal Path"])

    def test_safety_switches(self) -> None:
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)
        self.assertIs(LIVE_BROKER_AUTH_ENABLED, False)
        self.assertIs(broker_cancel_all_enabled(), False)
        self.assertIs(READ_ONLY_ACCOUNT_ACCESS_ENABLED, True)


def _minimal_dashboard(m9: dict | None) -> DashboardSnapshot:
    fields = DashboardSnapshot.__dataclass_fields__
    kwargs = {}
    for name, field in fields.items():
        if name == "m9_execution":
            kwargs[name] = m9
            continue
        if field.default is not field.default_factory and field.default is not None:
            kwargs[name] = field.default
            continue
        # Required fields without defaults: fill with inert placeholders by type-ish names.
        if name.endswith("_at") or name in {"refreshed_at"}:
            kwargs[name] = "UNAVAILABLE"
        elif name in {"accepted_ticks", "persisted_candles", "unpersisted_candles", "todays_trade_count", "recovery_attempt_count"}:
            kwargs[name] = 0
        elif name in {"persistence_enabled", "recovery_failed", "engine_lifecycle_independent", "real_execution_available", "order_mutation_enabled"}:
            kwargs[name] = False
        elif name in {"open_positions", "recent_events", "candle_warnings", "health_reasons"}:
            kwargs[name] = ()
        else:
            kwargs[name] = "UNAVAILABLE"
    return DashboardSnapshot(**kwargs)
