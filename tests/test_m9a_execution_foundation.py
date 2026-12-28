"""M9A: typed execution contracts, lifecycle separation and safety boundaries."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.execution.gates import (  # noqa: E402
    REAL_EXECUTION_AVAILABLE,
    broker_cancel_all_enabled,
    order_mutation_enabled,
)
from src.execution.m9.contracts import (  # noqa: E402
    BrokerAcknowledgement,
    BrokerOrderIdentity,
    ClientOrderIdentity,
    ContractValidationError,
    ExecutionIntent,
    FillEvent,
    InstrumentIdentity,
    RiskDecision,
    StrategySignal,
    TradeCandidate,
)
from src.execution.m9.lifecycle import ExecutionLifecycle, SignalCannotBecomeOrderError  # noqa: E402
from src.execution.m9.states import (  # noqa: E402
    ACKNOWLEDGED,
    CREATED,
    FILLED,
    OPEN,
    READY,
    VALIDATING,
    InvalidM9TransitionError,
    assert_transition,
    map_oms_state,
)
from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED, READ_ONLY_ACCOUNT_ACCESS_ENABLED  # noqa: E402

T0 = datetime(2026, 1, 5, 4, 0, tzinfo=timezone.utc)
NAIVE = datetime(2026, 1, 5, 4, 0)


def _instrument() -> InstrumentIdentity:
    return InstrumentIdentity(exchange="NFO", tradingsymbol="NIFTY26JAN24000CE", lot_size=75).validate()


def _identity(cid: str = "m9-1") -> ClientOrderIdentity:
    return ClientOrderIdentity(client_order_id=cid, idempotency_key=f"idem-{cid}", correlation_id=f"corr-{cid}").validate()


class ContractValidationTests(unittest.TestCase):
    def test_naive_timestamps_are_rejected(self) -> None:
        signal = StrategySignal(
            signal_id="sig-1",
            instrument=_instrument(),
            side="BUY",
            created_at=NAIVE,
            provenance="SYNTHETIC",
        )
        with self.assertRaises(ContractValidationError):
            signal.validate()

    def test_market_and_ioc_are_not_permitted_on_m9_intent_path(self) -> None:
        intent = ExecutionIntent(
            intent_id="int-1",
            candidate_id="cand-1",
            decision_id="dec-1",
            identity=_identity(),
            instrument=_instrument(),
            side="BUY",
            quantity=75,
            order_type="MARKET",
            product="NRML",
            created_at=T0,
            provenance="SYNTHETIC",
        )
        with self.assertRaises(ContractValidationError):
            intent.validate()
        ioc = ExecutionIntent(
            intent_id="int-2",
            candidate_id="cand-1",
            decision_id="dec-1",
            identity=_identity("m9-2"),
            instrument=_instrument(),
            side="BUY",
            quantity=75,
            order_type="LIMIT",
            product="NRML",
            created_at=T0,
            provenance="SYNTHETIC",
            price=Decimal("100"),
            validity="IOC",
        )
        with self.assertRaises(ContractValidationError):
            ioc.validate()

    def test_limit_intent_converts_to_oms_request(self) -> None:
        intent = ExecutionIntent(
            intent_id="int-3",
            candidate_id="cand-1",
            decision_id="dec-1",
            identity=_identity("m9-3"),
            instrument=_instrument(),
            side="BUY",
            quantity=75,
            order_type="LIMIT",
            product="NRML",
            created_at=T0,
            provenance="SYNTHETIC",
            price=Decimal("101.5"),
        ).validate()
        req = intent.to_oms_request()
        self.assertEqual(req.client_order_id, "m9-3")
        self.assertEqual(req.quantity, 75)

    def test_acknowledgement_is_not_a_fill(self) -> None:
        ack = BrokerAcknowledgement(
            identity=_identity(),
            broker=BrokerOrderIdentity(broker_order_id="SIM1", broker_tag="QXABCDEF").validate(),
            received_at=T0,
            provenance="SYNTHETIC",
            status="FILLED",
        )
        with self.assertRaises(ContractValidationError):
            ack.validate()

    def test_fill_requires_positive_price_and_aware_timestamp(self) -> None:
        fill = FillEvent(
            fill_id="f1",
            client_order_id="m9-1",
            broker_order_id="SIM1",
            quantity=75,
            price=Decimal("0"),
            filled_at=T0,
            provenance="SYNTHETIC",
            remaining_quantity=0,
        )
        with self.assertRaises(ContractValidationError):
            fill.validate()


class LifecycleSeparationTests(unittest.TestCase):
    def test_strategy_signal_never_becomes_an_order(self) -> None:
        life = ExecutionLifecycle()
        signal = StrategySignal(
            signal_id="sig-2",
            instrument=_instrument(),
            side="BUY",
            created_at=T0,
            provenance="SYNTHETIC",
        ).validate()
        with self.assertRaises(SignalCannotBecomeOrderError):
            life.submit_signal_as_order(signal)

    def test_lifecycle_requires_candidate_and_risk_before_ready(self) -> None:
        life = ExecutionLifecycle()
        signal = StrategySignal(
            signal_id="sig-3",
            instrument=_instrument(),
            side="BUY",
            created_at=T0,
            provenance="SYNTHETIC",
        ).validate()
        order = life.create_from_signal(signal, now=T0)
        self.assertEqual(order.state, CREATED)
        candidate = TradeCandidate(
            candidate_id="cand-3",
            signal_id="sig-3",
            instrument=_instrument(),
            side="BUY",
            quantity=75,
            created_at=T0,
            provenance="SYNTHETIC",
        ).validate()
        order = life.attach_candidate("sig-3", candidate, now=T0)
        self.assertEqual(order.state, VALIDATING)
        decision = RiskDecision(
            decision_id="dec-3",
            candidate_id="cand-3",
            approved=True,
            reason="within_limits",
            decided_at=T0,
            limits_source="approved_risk_profile",
        ).validate()
        order = life.apply_risk("sig-3", decision, now=T0)
        self.assertEqual(order.state, READY)
        self.assertGreaterEqual(len(life.audit.for_order("sig-3")), 3)

    def test_invalid_transition_is_rejected(self) -> None:
        with self.assertRaises(InvalidM9TransitionError):
            assert_transition(CREATED, FILLED)

    def test_oms_acked_maps_to_open_and_ack_is_not_fill(self) -> None:
        self.assertEqual(map_oms_state("ACKED"), OPEN)
        self.assertEqual(map_oms_state("ACKED", acknowledged_pending_open=True), ACKNOWLEDGED)
        self.assertNotEqual(map_oms_state("ACKED"), FILLED)

    def test_audit_records_previous_and_new_state(self) -> None:
        life = ExecutionLifecycle()
        signal = StrategySignal(
            signal_id="sig-4",
            instrument=_instrument(),
            side="SELL",
            created_at=T0,
            provenance="SYNTHETIC",
        ).validate()
        life.create_from_signal(signal, now=T0)
        rec = life.audit.for_order("sig-4")[0]
        self.assertEqual(rec.new_state, CREATED)
        self.assertEqual(rec.correlation_id, "sig-4")
        self.assertIsNotNone(rec.timestamp.tzinfo)


class SafetyBoundaryTests(unittest.TestCase):
    def test_execution_switches_remain_disabled(self) -> None:
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)
        self.assertIs(broker_cancel_all_enabled(), False)
        self.assertIs(LIVE_BROKER_AUTH_ENABLED, False)
        self.assertIs(READ_ONLY_ACCOUNT_ACCESS_ENABLED, True)
