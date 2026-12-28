"""QORVEX M4.2 OMS tests: deterministic mock broker only; no SDK, no network, no real orders."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import re
import tempfile
import threading
import time
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.compliance.rate_control import CentralOrderRateController, RateLimitConfig  # noqa: E402
from src.execution.oms import states as S  # noqa: E402
from src.execution.oms import mock_broker as mb  # noqa: E402
from src.execution.oms.broker import BrokerTrade  # noqa: E402
from src.execution.oms.mock_broker import Behaviour, DeterministicMockBroker  # noqa: E402
from src.execution.oms.model import (  # noqa: E402
    OrderRequest,
    OrderValidationError,
    broker_tag_for,
    validate_broker_tag,
    validate_order_request,
)
from src.execution.oms.service import (  # noqa: E402
    ACTION_CANCEL,
    ACTION_MODIFY,
    ACTION_SUBMIT,
    OUTCOME_ACCEPTED,
    OUTCOME_DUPLICATE,
    OUTCOME_REFUSED,
    OUTCOME_REJECTED,
    OUTCOME_UNCERTAIN,
    AdmissionRefused,
    ExecutionDisabledError,
    IdempotencyConflictError,
    OrderManagementSystem,
)
from src.execution.oms.store import OmsStore, OmsStoreError  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
SYMBOL = "NIFTY26JAN24000CE"


class FakeClock:
    def __init__(self) -> None:
        self.t = datetime(2026, 1, 5, 4, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += timedelta(seconds=seconds)


class RecordingAdmission:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.refuse: set[str] = set()

    def admit(self, action, request, order, *, now):
        self.calls.append((action, request.client_order_id))
        if action in self.refuse:
            raise AdmissionRefused(f"test_refuses_{action.lower()}")


def req(cid: str = "ord-1", **kw) -> OrderRequest:
    base = dict(
        client_order_id=cid,
        intent="ENTRY",
        exchange="NFO",
        tradingsymbol=SYMBOL,
        side="BUY",
        quantity=150,
        order_type="LIMIT",
        price=Decimal("101.5"),
        lot_size=75,
    )
    base.update(kw)
    return OrderRequest(**base)


class OmsTestBase(unittest.TestCase):
    timeout = 2.0
    rate_config: RateLimitConfig | None = None

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.clock = FakeClock()
        self.broker = DeterministicMockBroker(clock=self.clock)
        self.admission = RecordingAdmission()
        self.store = OmsStore(Path(self._tmp.name) / "oms.sqlite")
        self.rate = CentralOrderRateController(self.rate_config)
        self.oms = OrderManagementSystem(
            store=self.store,
            broker=self.broker,
            admission=self.admission,
            rate_controller=self.rate,
            clock=self.clock,
            broker_call_timeout_seconds=self.timeout,
        )

    def tearDown(self) -> None:
        self.broker.release.set()
        self._tmp.cleanup()

    def submit(self, r: OrderRequest):
        self.clock.advance(1.0)
        return self.oms.submit(r)

    def submits(self) -> int:
        return sum(1 for c in self.broker.calls if c[0] == "submit")

    def boid(self, cid: str) -> str:
        return self.store.get(cid).broker_order_id


class TestTransitionTable(unittest.TestCase):
    def test_every_state_has_an_entry_and_terminals_are_closed(self):
        self.assertEqual(set(S.TRANSITIONS), set(S.ALL_STATES))
        for t in S.TERMINAL_STATES:
            self.assertEqual(S.TRANSITIONS[t], frozenset())
            for target in S.ALL_STATES:
                with self.assertRaises(S.InvalidTransitionError):
                    S.assert_transition(t, target)

    def test_illegal_transitions_raise(self):
        for a, b in [(S.AUTHORISED, S.ACKED), (S.PARTIAL, S.ACKED), (S.UNCERTAIN, S.PENDING_MODIFY), (S.ACKED, S.SUBMITTED)]:
            with self.assertRaises(S.InvalidTransitionError):
                S.assert_transition(a, b)
        S.assert_transition(S.UNCERTAIN, S.FILLED)
        S.assert_transition(S.PENDING_CANCEL, S.FILLED)

    def test_fill_progress_is_monotonic_and_bounded(self):
        with self.assertRaises(S.InvalidTransitionError):
            S.assert_fill_progress(old_filled=75, new_filled=0, quantity=150)
        with self.assertRaises(S.InvalidTransitionError):
            S.assert_fill_progress(old_filled=0, new_filled=151, quantity=150)


class TestModel(unittest.TestCase):
    def test_broker_tag_is_20_char_alphanumeric_and_deterministic(self):
        for cid in ("ord-1", "ENTRY:trace-abc-123", "x" * 128):
            tag = broker_tag_for(cid)
            self.assertEqual(len(tag), 20)
            self.assertRegex(tag, r"^[A-Za-z0-9]{20}$")
            self.assertEqual(tag, broker_tag_for(cid))
        self.assertNotEqual(broker_tag_for("a"), broker_tag_for("b"))
        for bad in ("", "has-dash", "x" * 21, "sp ace"):
            with self.assertRaises(OrderValidationError):
                validate_broker_tag(bad)

    def test_market_protection_rules(self):
        with self.assertRaisesRegex(OrderValidationError, "market_protection_required"):
            validate_order_request(req(order_type="MARKET", price=None))
        with self.assertRaisesRegex(OrderValidationError, "out_of_range"):
            validate_order_request(req(order_type="MARKET", price=None, market_protection=Decimal("0")))
        with self.assertRaisesRegex(OrderValidationError, "out_of_range"):
            validate_order_request(req(order_type="MARKET", price=None, market_protection=Decimal("101")))
        validate_order_request(req(order_type="MARKET", price=None, market_protection=Decimal("-1")))
        validate_order_request(
            req(order_type="SL-M", tradingsymbol="NIFTY26JANFUT", price=None, trigger_price=Decimal("90"), market_protection=Decimal("5"))
        )
        with self.assertRaisesRegex(OrderValidationError, "sl_m_not_supported_for_options"):
            validate_order_request(req(order_type="SL-M", price=None, trigger_price=Decimal("90"), market_protection=Decimal("5")))
        with self.assertRaisesRegex(OrderValidationError, "not_applicable"):
            validate_order_request(req(market_protection=Decimal("5")))

    def test_structural_validation(self):
        cases = {
            "limit_price_required": dict(price=None),
            "quantity_not_lot_multiple": dict(quantity=100),
            "exchange_not_permitted": dict(exchange="NSE"),
            "trigger_price_required": dict(order_type="SL"),
            "invalid_quantity": dict(quantity=0),
            "invalid_client_order_id": dict(client_order_id="bad id!"),
        }
        for msg, kw in cases.items():
            with self.assertRaisesRegex(OrderValidationError, msg):
                validate_order_request(req(**kw))


class TestLifecycle(OmsTestBase):
    def test_ack_partial_complete_positions_from_fills_only(self):
        res = self.submit(req())
        self.assertEqual(res.outcome, OUTCOME_ACCEPTED)
        self.assertEqual(res.order.state, S.ACKED)
        boid = res.order.broker_order_id
        self.assertTrue(boid)
        self.assertEqual(self.store.position("NFO", SYMBOL).net_qty, 0, "ACK must not create a position")

        self.broker.fill(boid, 75, "101.0")
        r = self.oms.sync_order("ord-1")
        self.assertEqual(r.order.state, S.PARTIAL)
        self.assertEqual(r.order.filled_qty, 75)
        self.assertEqual(self.store.position("NFO", SYMBOL).net_qty, 75)

        self.oms.sync_order("ord-1")
        self.assertEqual(self.store.position("NFO", SYMBOL).net_qty, 75, "re-sync must not double count")

        self.broker.fill(boid, 75, "102.0")
        r = self.oms.sync_order("ord-1")
        self.assertEqual(r.order.state, S.FILLED)
        self.assertEqual(r.order.average_price, Decimal("101.5000"))
        pos = self.store.position("NFO", SYMBOL)
        self.assertEqual((pos.net_qty, pos.buy_qty), (150, 150))
        self.assertEqual(pos.buy_value, Decimal("15225.0"))
        self.assertEqual(len(self.store.trades("ord-1")), 2)
        kinds = [e.event_type for e in self.store.events("ord-1")]
        self.assertEqual(kinds[:3], ["AUTHORISED", "SUBMIT_SENT", "BROKER_ACK"])

    def test_broker_complete_without_trades_does_not_fill(self):
        res = self.submit(req())
        boid = res.order.broker_order_id
        self.broker.fill(boid, 150, "100")
        self.broker._orders[boid].trades.clear()  # broker reports COMPLETE, trades not yet visible
        r = self.oms.sync_order("ord-1")
        self.assertEqual(r.order.state, S.ACKED)
        self.assertEqual(self.store.position("NFO", SYMBOL).net_qty, 0)
        ev = self.store.events("ord-1")[-1]
        self.assertEqual(ev.payload.get("awaiting_trades"), 150)

    def test_definitive_rejections(self):
        self.broker.script_submit(Behaviour(mb.REJECT, "RMS:margin_insufficient"))
        r = self.submit(req("rej-1"))
        self.assertEqual((r.outcome, r.order.state), (OUTCOME_REJECTED, S.REJECTED))
        self.assertIn("margin", r.order.reason)
        self.broker.script_submit(mb.RATE_LIMIT)
        r = self.submit(req("rej-2"))
        self.assertEqual(r.order.state, S.REJECTED)
        self.assertFalse(self.oms.admissions_blocked())

    def test_exchange_rejection_after_ack(self):
        r = self.submit(req())
        self.broker.exchange_reject(r.order.broker_order_id, "Exchange:price_band")
        r = self.oms.sync_order("ord-1")
        self.assertEqual(r.order.state, S.REJECTED)
        self.assertEqual(r.order.reason, "Exchange:price_band")

    def test_market_order_reaches_broker_only_with_protection(self):
        r = self.submit(req("m1", order_type="MARKET", price=None))
        self.assertEqual(r.outcome, OUTCOME_REFUSED)
        self.assertEqual(self.submits(), 0)
        r = self.submit(req("m2", order_type="MARKET", price=None, market_protection=Decimal("-1")))
        self.assertEqual(r.order.state, S.ACKED)


class TestIdempotencyAndDuplicates(OmsTestBase):
    def test_replay_returns_existing_without_broker_call(self):
        first = self.submit(req())
        again = self.submit(req())
        self.assertEqual(again.outcome, OUTCOME_DUPLICATE)
        self.assertEqual(again.order.broker_order_id, first.order.broker_order_id)
        self.assertEqual(self.submits(), 1)

    def test_reused_id_with_different_payload_is_refused(self):
        self.submit(req())
        with self.assertRaises(IdempotencyConflictError):
            self.submit(req(price=Decimal("99")))
        self.assertEqual(self.submits(), 1)

    def test_second_open_entry_same_instrument_side_refused(self):
        self.submit(req("a"))
        r = self.submit(req("b"))
        self.assertEqual(r.outcome, OUTCOME_REFUSED)
        self.assertIn("duplicate_open_entry", r.reason)
        self.assertIsNone(self.store.get("b"))

    def test_concurrent_identical_submissions_reach_broker_once(self):
        results = []
        barrier = threading.Barrier(4)

        def go():
            barrier.wait()
            results.append(self.oms.submit(req()))

        threads = [threading.Thread(target=go) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        self.assertEqual(self.submits(), 1)
        self.assertEqual(sorted(r.outcome for r in results).count(OUTCOME_DUPLICATE), 3)


class TestUncertainty(OmsTestBase):
    timeout = 0.3

    def test_timeout_before_accept_blocks_entries_until_operator_resolution(self):
        self.broker.script_submit(mb.TIMEOUT_BEFORE_ACCEPT)
        r = self.submit(req())
        self.assertEqual((r.outcome, r.order.state), (OUTCOME_UNCERTAIN, S.UNCERTAIN))
        self.assertTrue(self.oms.admissions_blocked())
        blocked = self.submit(req("other", tradingsymbol="NIFTY26JAN24000PE"))
        self.assertEqual(blocked.reason, "unresolved_orders_block_entries")
        self.assertEqual(self.oms.sync_order("ord-1").reason, "not_found_at_broker")
        self.assertEqual(self.store.get("ord-1").state, S.UNCERTAIN)
        self.assertEqual(self.oms.resolve_not_at_broker("ord-1", operator="", reason="x").outcome, OUTCOME_REFUSED)
        res = self.oms.resolve_not_at_broker("ord-1", operator="owner", reason="broker has no record")
        self.assertEqual(res.order.state, S.REJECTED)
        self.assertFalse(self.oms.admissions_blocked())
        self.assertEqual(self.submits(), 1, "uncertain orders are never resubmitted")

    def test_timeout_after_accept_resolves_by_tag_without_resubmission(self):
        self.broker.script_submit(mb.TIMEOUT_AFTER_ACCEPT)
        r = self.submit(req())
        self.assertEqual(r.order.state, S.UNCERTAIN)
        self.assertIsNone(r.order.broker_order_id)
        res = self.oms.resolve_not_at_broker("ord-1", operator="owner", reason="x")
        self.assertEqual(res.reason, "order_exists_at_broker")
        synced = self.oms.sync_order("ord-1")
        self.assertEqual(synced.order.state, S.ACKED)
        self.assertEqual(synced.order.broker_order_id, self.broker.order_id_for_tag(r.order.broker_tag))
        self.assertEqual(self.submits(), 1)

    def test_transport_failure_after_accept_is_uncertain(self):
        self.broker.script_submit(mb.TRANSPORT_AFTER_ACCEPT)
        self.assertEqual(self.submit(req()).order.state, S.UNCERTAIN)

    def test_wall_clock_deadline_and_late_response_is_evidence_only(self):
        self.broker.script_submit(mb.HANG_THEN_ACCEPT)
        started = time.monotonic()
        r = self.submit(req())
        self.assertLess(time.monotonic() - started, 3.0)
        self.assertEqual((r.order.state, r.reason), (S.UNCERTAIN, "deadline_exceeded"))
        self.broker.release.set()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if any(e.event_type == "LATE_BROKER_RESPONSE" for e in self.store.events("ord-1")):
                break
            time.sleep(0.02)
        late = [e for e in self.store.events("ord-1") if e.event_type == "LATE_BROKER_RESPONSE"]
        self.assertEqual(len(late), 1)
        self.assertTrue(late[0].payload["broker_order_id"])
        self.assertEqual(self.store.get("ord-1").state, S.UNCERTAIN, "late response must not change state")
        self.assertEqual(self.oms.sync_order("ord-1").order.state, S.ACKED)


class TestModifyCancelExpiry(OmsTestBase):
    def test_modify_price_round_trip(self):
        self.submit(req())
        r = self.oms.modify("ord-1", price=Decimal("100.0"))
        self.assertEqual(r.outcome, OUTCOME_ACCEPTED)
        o = self.store.get("ord-1")
        self.assertEqual((o.state, o.price, o.modification_count), (S.ACKED, Decimal("100.0"), 1))
        self.assertIn((ACTION_MODIFY, "ord-1"), self.admission.calls)

    def test_modify_rejected_restores_working_state(self):
        self.submit(req())
        self.broker.script_modify(Behaviour(mb.REJECT, "RMS:price_band"))
        r = self.oms.modify("ord-1", price=Decimal("99"))
        self.assertEqual(r.outcome, OUTCOME_REJECTED)
        self.assertEqual(self.store.get("ord-1").state, S.ACKED)

    def test_modify_timeout_is_uncertain(self):
        self.submit(req())
        self.broker.script_modify(mb.TIMEOUT_BEFORE_ACCEPT)
        r = self.oms.modify("ord-1", price=Decimal("99"))
        self.assertEqual(r.order.state, S.UNCERTAIN)
        self.assertEqual(self.oms.sync_order("ord-1").order.state, S.ACKED)

    def test_modification_cap_and_guards(self):
        self.submit(req())
        for i in range(25):
            self.clock.advance(1)
            self.assertEqual(self.oms.modify("ord-1", price=Decimal("100") - i).outcome, OUTCOME_ACCEPTED)
        self.clock.advance(1)
        r = self.oms.modify("ord-1", price=Decimal("50"))
        self.assertEqual(r.reason, "modification_limit_reached")
        self.assertEqual(sum(1 for c in self.broker.calls if c[0] == "modify"), 25)

    def test_modify_quantity_guards(self):
        r = self.submit(req())
        self.broker.fill(r.order.broker_order_id, 75, "101")
        self.oms.sync_order("ord-1")
        self.assertEqual(self.oms.modify("ord-1", quantity=75).reason, "quantity_not_above_filled")
        self.assertEqual(self.oms.modify("ord-1", quantity=225).outcome, OUTCOME_ACCEPTED)
        self.assertEqual(self.store.get("ord-1").quantity, 225)
        self.assertEqual(self.oms.modify("ord-1", quantity=200).reason, "quantity_not_lot_multiple")

    def test_cancel_immediate_and_pending(self):
        self.submit(req("c1"))
        self.assertEqual(self.oms.cancel("c1").order.state, S.CANCELLED)
        self.broker.cancel_completes_immediately = False
        self.submit(req("c2", tradingsymbol="NIFTY26JAN24100CE"))
        self.assertEqual(self.oms.cancel("c2").order.state, S.PENDING_CANCEL)
        self.broker.confirm_pending_cancel(self.boid("c2"))
        self.assertEqual(self.oms.sync_order("c2").order.state, S.CANCELLED)
        self.assertIn((ACTION_CANCEL, "c1"), self.admission.calls)

    def test_cancel_racing_complete_fill_ends_filled(self):
        r = self.submit(req())
        self.broker.fill(r.order.broker_order_id, 150, "101")
        res = self.oms.cancel("ord-1")
        self.assertEqual(res.outcome, OUTCOME_REJECTED)
        self.assertEqual(self.store.get("ord-1").state, S.FILLED)
        self.assertEqual(self.store.position("NFO", SYMBOL).net_qty, 150)

    def test_partial_then_cancel_keeps_filled_quantity(self):
        r = self.submit(req())
        self.broker.fill(r.order.broker_order_id, 75, "101")
        self.oms.sync_order("ord-1")
        res = self.oms.cancel("ord-1")
        self.assertEqual((res.order.state, res.order.filled_qty), (S.CANCELLED, 75))
        self.assertEqual(self.store.position("NFO", SYMBOL).net_qty, 75)

    def test_expiry_including_partial(self):
        r = self.submit(req("e1"))
        self.broker.expire(r.order.broker_order_id)
        self.assertEqual(self.oms.sync_order("e1").order.state, S.EXPIRED)
        r = self.submit(req("e2", tradingsymbol="NIFTY26JAN24100CE"))
        self.broker.fill(r.order.broker_order_id, 75, "50")
        self.broker.expire(r.order.broker_order_id)
        o = self.oms.sync_order("e2").order
        self.assertEqual((o.state, o.filled_qty), (S.EXPIRED, 75))

    def test_unsubmitted_authorisation_expires(self):
        self.store.create_authorised(req("stale"), now=self.clock())
        self.clock.advance(200)
        expired = self.oms.expire_unsubmitted(older_than=timedelta(seconds=120))
        self.assertEqual([o.client_order_id for o in expired], ["stale"])
        self.assertEqual(self.store.get("stale").state, S.EXPIRED)

    def test_terminal_orders_refuse_further_actions(self):
        r = self.submit(req())
        self.broker.fill(r.order.broker_order_id, 150, "101")
        self.oms.sync_order("ord-1")
        self.assertEqual(self.oms.modify("ord-1", price=Decimal("1")).outcome, OUTCOME_REFUSED)
        self.assertEqual(self.oms.cancel("ord-1").outcome, OUTCOME_REFUSED)


class TestRecovery(OmsTestBase):
    def test_stranded_orders_resolved_from_broker_evidence_only(self):
        self.store.create_authorised(req("never-sent"), now=self.clock())
        # crash after write-ahead but the broker did receive it
        o, _ = self.store.create_authorised(req("sent", tradingsymbol="NIFTY26JAN24100CE"), now=self.clock())
        self.store.apply("sent", to_state=S.SUBMITTED, event_type="SUBMIT_SENT", now=self.clock())
        self.broker.submit(self._payload(req("sent", tradingsymbol="NIFTY26JAN24100CE")))
        # crash after write-ahead, broker never received it
        self.store.create_authorised(req("lost", tradingsymbol="NIFTY26JAN24200CE"), now=self.clock())
        self.store.apply("lost", to_state=S.SUBMITTED, event_type="SUBMIT_SENT", now=self.clock())
        calls_before = self.submits()

        report = {e.client_order_id: e for e in self.oms.recover_stranded()}
        self.assertEqual(report["never-sent"].state_after, S.EXPIRED)
        self.assertEqual(report["sent"].state_after, S.ACKED)
        self.assertEqual(report["lost"].state_after, S.UNCERTAIN)
        self.assertEqual(self.submits(), calls_before, "recovery must never resubmit")
        self.assertTrue(self.oms.admissions_blocked())

    def test_recovery_survives_process_restart(self):
        r = self.submit(req())
        self.broker.fill(r.order.broker_order_id, 75, "101")
        store2 = OmsStore(self.store.path)
        oms2 = OrderManagementSystem(
            store=store2, broker=self.broker, admission=self.admission, rate_controller=self.rate, clock=self.clock
        )
        oms2.recover_stranded()
        self.assertEqual(store2.get("ord-1").state, S.PARTIAL)
        self.assertEqual(store2.position("NFO", SYMBOL).net_qty, 75)

    @staticmethod
    def _payload(r: OrderRequest):
        from src.execution.oms.broker import BrokerOrderPayload

        return BrokerOrderPayload(
            tag=r.broker_tag, exchange=r.exchange, tradingsymbol=r.tradingsymbol, transaction_type=r.side,
            quantity=r.quantity, order_type=r.order_type, product=r.product, validity=r.validity, price=r.price,
        )


class TestExitsAdmissionAndRate(OmsTestBase):
    def _hold(self, qty: int = 150) -> None:
        r = self.submit(req("entry", quantity=qty))
        self.broker.fill(r.order.broker_order_id, qty, "100")
        self.oms.sync_order("entry")

    def test_exit_limited_to_confirmed_position(self):
        r = self.submit(req("x0", intent="EXIT", side="SELL"))
        self.assertIn("exit_exceeds_confirmed_position", r.reason)
        self._hold(150)
        self.assertIn("exit_exceeds_confirmed_position", self.submit(req("x1", intent="EXIT", side="SELL", quantity=225)).reason)
        self.assertEqual(self.submit(req("x2", intent="EXIT", side="SELL", quantity=75)).order.state, S.ACKED)
        self.assertEqual(self.submit(req("x3", intent="EXIT", side="SELL", quantity=75)).order.state, S.ACKED)
        self.assertIn("exit_exceeds_confirmed_position:0", self.submit(req("x4", intent="EXIT", side="SELL", quantity=75)).reason)

    def test_exit_permitted_while_entries_blocked(self):
        self._hold(150)
        self.broker.script_submit(mb.TIMEOUT_BEFORE_ACCEPT)
        self.submit(req("u1", tradingsymbol="NIFTY26JAN24300CE"))
        self.assertTrue(self.oms.admissions_blocked())
        self.assertEqual(self.submit(req("x", intent="EXIT", side="SELL", quantity=150)).order.state, S.ACKED)

    def test_admission_refusal_persists_nothing(self):
        self.admission.refuse.add(ACTION_SUBMIT)
        r = self.submit(req())
        self.assertEqual(r.outcome, OUTCOME_REFUSED)
        self.assertIn("admission_refused", r.reason)
        self.assertIsNone(self.store.get("ord-1"))
        self.assertEqual(self.submits(), 0)

    def test_admission_refusal_for_modify_and_cancel(self):
        self.submit(req())
        self.admission.refuse.update({ACTION_MODIFY, ACTION_CANCEL})
        self.assertIn("admission_refused", self.oms.modify("ord-1", price=Decimal("99")).reason)
        self.assertIn("admission_refused", self.oms.cancel("ord-1").reason)
        self.assertEqual(self.store.get("ord-1").state, S.ACKED)


class TestRateControl(OmsTestBase):
    rate_config = RateLimitConfig(broker_limit_ops=1)

    def test_rate_limit_refuses_before_broker(self):
        self.assertEqual(self.oms.submit(req("r1")).outcome, OUTCOME_ACCEPTED)
        r = self.oms.submit(req("r2", tradingsymbol="NIFTY26JAN24100CE"))
        self.assertEqual(r.outcome, OUTCOME_REFUSED)
        self.assertIn("rate_limited", r.reason)
        self.assertEqual(self.submits(), 1)
        self.assertIsNone(self.store.get("r2"))


class TestStoreAtomicity(OmsTestBase):
    def _trade(self, tid: str, qty: int, side: str = "BUY", boid: str = "B1") -> BrokerTrade:
        return BrokerTrade(tid, boid, SYMBOL, "NFO", side, qty, Decimal("100"), self.clock())

    def test_overfill_rolls_back_everything(self):
        self.store.create_authorised(req(), now=self.clock())
        self.store.apply("ord-1", to_state=S.SUBMITTED, event_type="x", now=self.clock())
        before_events = len(self.store.events("ord-1"))
        with self.assertRaises(OmsStoreError):
            self.store.apply(
                "ord-1", to_state=S.FILLED, event_type="x", now=self.clock(),
                updates={"broker_order_id": "B1", "filled_qty": 150},
                trades=[self._trade("t1", 150), self._trade("t2", 75)],
            )
        o = self.store.get("ord-1")
        self.assertEqual((o.state, o.filled_qty, o.broker_order_id), (S.SUBMITTED, 0, None))
        self.assertEqual(self.store.trades("ord-1"), [])
        self.assertEqual(self.store.position("NFO", SYMBOL).net_qty, 0)
        self.assertEqual(len(self.store.events("ord-1")), before_events)

    def test_side_mismatch_and_terminal_immutability(self):
        self.store.create_authorised(req(), now=self.clock())
        self.store.apply("ord-1", to_state=S.SUBMITTED, event_type="x", now=self.clock())
        with self.assertRaises(OmsStoreError):
            self.store.apply("ord-1", to_state=S.PARTIAL, event_type="x", now=self.clock(),
                             updates={"broker_order_id": "B1"}, trades=[self._trade("t1", 75, side="SELL")])
        self.store.apply("ord-1", to_state=S.REJECTED, event_type="x", now=self.clock())
        with self.assertRaises(S.InvalidTransitionError):
            self.store.apply("ord-1", to_state=S.ACKED, event_type="x", now=self.clock())
        with self.assertRaises(S.InvalidTransitionError):
            self.store.apply("ord-1", to_state=S.REJECTED, event_type="x", now=self.clock(), updates={"reason": "y"})


class TestSafetyBoundaries(unittest.TestCase):
    def test_non_mock_broker_refused_while_execution_disabled(self):
        class OtherBroker:
            pass

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ExecutionDisabledError):
                OrderManagementSystem(
                    store=OmsStore(Path(tmp) / "o.sqlite"),
                    broker=OtherBroker(),
                    admission=RecordingAdmission(),
                    rate_controller=CentralOrderRateController(),
                )

    def test_admission_and_rate_controller_are_mandatory(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = OmsStore(Path(tmp) / "o.sqlite")
            with self.assertRaises(ValueError):
                OrderManagementSystem(store=store, broker=DeterministicMockBroker(), admission=None,
                                      rate_controller=CentralOrderRateController())
            with self.assertRaises(ValueError):
                OrderManagementSystem(store=store, broker=DeterministicMockBroker(), admission=RecordingAdmission(),
                                      rate_controller=None)

    def test_oms_package_contains_no_vendor_order_calls(self):
        pkg = REPO / "src" / "execution" / "oms"
        pattern = re.compile(r"place_order|modify_order|cancel_order|exit_order|kiteconnect|KiteConnect")
        for path in pkg.glob("*.py"):
            self.assertIsNone(pattern.search(path.read_text(encoding="utf-8")), path.name)


class TestLegacyLedgerTransitions(unittest.TestCase):
    def setUp(self):
        from src.execution.ledger import BrokerOrderLedger
        from tests.test_r1_3_broker_read_and_reconciliation import _auth

        self._tmp = tempfile.TemporaryDirectory()
        self.ledger = BrokerOrderLedger(Path(self._tmp.name) / "l.sqlite")
        self.auth = _auth()
        self.ledger.record_authorised(self.auth)
        self.ledger.mark_submitted(self.auth.client_order_id)

    def tearDown(self):
        self.ledger.close()
        self._tmp.cleanup()

    def test_terminal_state_is_immutable(self):
        from src.execution.ledger import STATE_CANCELLED, STATE_FILLED, LedgerError

        q = self.auth.quantity
        self.ledger.apply_broker_update(self.auth.client_order_id, new_state=STATE_FILLED, broker_order_id="B",
                                        filled_qty=q, average_fill_price="1")
        with self.assertRaisesRegex(LedgerError, "invalid_transition"):
            self.ledger.apply_broker_update(self.auth.client_order_id, new_state=STATE_CANCELLED)

    def test_fills_cannot_regress(self):
        from src.execution.ledger import STATE_ACKED, STATE_PARTIAL, LedgerError

        q = self.auth.quantity
        if q < 2:
            self.skipTest("authorisation quantity too small for partial")
        self.ledger.apply_broker_update(self.auth.client_order_id, new_state=STATE_PARTIAL, broker_order_id="B",
                                        filled_qty=q - 1, average_fill_price="1")
        with self.assertRaises(LedgerError):
            self.ledger.apply_broker_update(self.auth.client_order_id, new_state=STATE_ACKED)
        with self.assertRaisesRegex(LedgerError, "must_not_decrease"):
            self.ledger.apply_broker_update(self.auth.client_order_id, new_state=STATE_PARTIAL, filled_qty=1)


if __name__ == "__main__":
    unittest.main()
