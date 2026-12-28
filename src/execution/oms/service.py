"""OMS service: the order lifecycle against a :class:`BrokerOrderPort`.

Invariants enforced here and in :mod:`src.execution.oms.store`:

* every state change follows :data:`src.execution.oms.states.TRANSITIONS`;
* a request is persisted as SUBMITTED *before* the broker is called (write-ahead);
* an ambiguous broker outcome (timeout, transport failure, deadline) becomes UNCERTAIN and is
  never retried automatically; UNCERTAIN/SUBMITTED orders block new entries;
* positions change only from broker trades, de-duplicated by ``trade_id``;
* a client order id is processed at most once (idempotent; payload conflicts are refused);
* every new order, modification and cancellation passes the admission policy and rate control.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Callable, Protocol, Sequence

from src.compliance.rate_control import (
    REQUEST_TYPE_CANCEL,
    REQUEST_TYPE_MODIFY,
    REQUEST_TYPE_PLACE,
    CentralOrderRateController,
)
from src.execution import gates
from src.execution.oms import states as S
from src.execution.oms.broker import (
    BROKER_CANCELLED,
    BROKER_COMPLETE,
    BROKER_REJECTED,
    BrokerError,
    BrokerOrderPayload,
    BrokerOrderPort,
    BrokerOrderStatus,
    BrokerRejectedError,
    BrokerTrade,
)
from src.execution.oms.mock_broker import DeterministicMockBroker
from src.execution.oms.model import (
    INTENT_ENTRY,
    INTENT_EXIT,
    SIDE_BUY,
    SIDE_SELL,
    OrderRequest,
    OrderValidationError,
    validate_order_request,
)
from src.execution.oms.store import OmsOrder, OmsStore

ACTION_SUBMIT = "SUBMIT"
ACTION_MODIFY = "MODIFY"
ACTION_CANCEL = "CANCEL"

OUTCOME_ACCEPTED = "ACCEPTED"
OUTCOME_REJECTED = "REJECTED"
OUTCOME_UNCERTAIN = "UNCERTAIN"
OUTCOME_REFUSED = "REFUSED"
OUTCOME_DUPLICATE = "DUPLICATE"
OUTCOME_PENDING = "PENDING"

MAX_MODIFICATIONS_PER_ORDER = 25


class AdmissionRefused(RuntimeError):
    """The admission policy refused the request."""


class IdempotencyConflictError(RuntimeError):
    """The client order id was already used for a different request."""


class ExecutionDisabledError(RuntimeError):
    """Order mutation against a non-mock broker while real execution is disabled."""


class OrderAdmission(Protocol):
    def admit(self, action: str, request: OrderRequest, order: OmsOrder | None, *, now: datetime) -> None:
        """Raise :class:`AdmissionRefused` to refuse."""


@dataclass(frozen=True)
class OmsResult:
    outcome: str
    order: OmsOrder | None
    reason: str = ""


@dataclass(frozen=True)
class RecoveryEntry:
    client_order_id: str
    state_before: str
    state_after: str
    detail: str


def _vwap(trades: Sequence[BrokerTrade]) -> Decimal | None:
    qty = sum(int(t.quantity) for t in trades)
    if qty <= 0:
        return None
    value = sum(Decimal(str(t.price)) * int(t.quantity) for t in trades)
    return (value / qty).quantize(Decimal("0.0001"))


class OrderManagementSystem:
    def __init__(
        self,
        *,
        store: OmsStore,
        broker: BrokerOrderPort,
        admission: OrderAdmission,
        rate_controller: CentralOrderRateController,
        clock: Callable[[], datetime] | None = None,
        broker_call_timeout_seconds: float = 10.0,
        max_modifications: int = MAX_MODIFICATIONS_PER_ORDER,
    ) -> None:
        if admission is None:
            raise ValueError("admission_policy_required")
        if rate_controller is None:
            raise ValueError("rate_controller_required")
        if not isinstance(broker, DeterministicMockBroker):
            if not gates.order_mutation_enabled():
                raise ExecutionDisabledError("real_broker_order_mutation_disabled")
            from src.execution.execution_safety import ExecutionSafetyGate

            if not isinstance(admission, ExecutionSafetyGate):
                raise ExecutionDisabledError("real_broker_requires_execution_safety_gate")
            if getattr(admission, "egress_verifier", None) is None:
                raise ExecutionDisabledError("real_broker_requires_static_ip_verification")
        if broker_call_timeout_seconds <= 0:
            raise ValueError("broker_call_timeout_must_be_positive")
        self._store = store
        self._broker = broker
        self._admission = admission
        self._rate = rate_controller
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._timeout = float(broker_call_timeout_seconds)
        self._max_mods = int(max_modifications)
        self._lock = threading.RLock()

    @property
    def store(self) -> OmsStore:
        return self._store

    def _now(self) -> datetime:
        return self._clock()

    # ------------------------------------------------------------ deadlines

    def _call(self, label: str, client_order_id: str, fn: Callable[[], Any]) -> tuple[str, Any]:
        """Run a broker call with a wall-clock deadline.

        Returns ("OK", value), ("ERROR", exc) or ("TIMEOUT", None). A response arriving after the
        deadline is recorded as evidence only; it never changes state.
        """
        box: dict[str, Any] = {}
        decide = threading.Lock()

        def run() -> None:
            try:
                kind, value = "OK", fn()
            except BaseException as exc:  # noqa: BLE001
                kind, value = "ERROR", exc
            with decide:
                late = box.get("abandoned", False)
                box["kind"], box["value"] = kind, value
            if late:
                payload: dict[str, Any] = {"call": label, "kind": kind}
                if kind == "OK" and hasattr(value, "broker_order_id"):
                    payload["broker_order_id"] = value.broker_order_id
                elif kind == "ERROR":
                    payload["error"] = type(value).__name__
                try:
                    self._store.append_event(client_order_id, "LATE_BROKER_RESPONSE", payload, now=self._now())
                except Exception:  # noqa: BLE001
                    pass

        worker = threading.Thread(target=run, name=f"oms-{label}", daemon=True)
        worker.start()
        worker.join(self._timeout)
        with decide:
            if "kind" not in box:
                box["abandoned"] = True
                return "TIMEOUT", None
        return box["kind"], box["value"]

    # -------------------------------------------------------------- queries

    def admissions_blocked(self) -> bool:
        return bool(self._store.list_orders(S.UNRESOLVED_STATES))

    def unresolved_orders(self) -> list[OmsOrder]:
        return self._store.list_orders(S.UNRESOLVED_STATES)

    def _exit_capacity(self, exchange: str, tradingsymbol: str, side: str) -> int:
        pos = self._store.position(exchange, tradingsymbol)
        if pos.net_qty > 0 and side == SIDE_SELL:
            held = pos.net_qty
        elif pos.net_qty < 0 and side == SIDE_BUY:
            held = -pos.net_qty
        else:
            return 0
        pending = sum(
            o.remaining_qty
            for o in self._store.list_orders(S.OPEN_STATES)
            if o.exchange == exchange and o.tradingsymbol == tradingsymbol and o.side == side and o.intent == INTENT_EXIT
        )
        return max(0, held - pending)

    # --------------------------------------------------------------- submit

    def submit(self, request: OrderRequest) -> OmsResult:
        with self._lock:
            try:
                validate_order_request(request)
            except OrderValidationError as exc:
                return OmsResult(OUTCOME_REFUSED, None, str(exc))

            existing = self._store.get(request.client_order_id)
            if existing is not None:
                if existing.fingerprint != request.fingerprint:
                    raise IdempotencyConflictError(f"client_order_id_reused:{request.client_order_id}")
                return OmsResult(OUTCOME_DUPLICATE, existing, "idempotent_replay")

            open_orders = self._store.list_orders(S.OPEN_STATES)
            if request.intent == INTENT_ENTRY:
                if any(o.state in S.UNRESOLVED_STATES for o in open_orders):
                    return OmsResult(OUTCOME_REFUSED, None, "unresolved_orders_block_entries")
                for o in open_orders:
                    if (
                        o.intent == INTENT_ENTRY
                        and o.exchange == request.exchange
                        and o.tradingsymbol == request.tradingsymbol
                        and o.side == request.side
                    ):
                        return OmsResult(OUTCOME_REFUSED, None, f"duplicate_open_entry:{o.client_order_id}")
            else:
                capacity = self._exit_capacity(request.exchange, request.tradingsymbol, request.side)
                if request.quantity > capacity:
                    return OmsResult(OUTCOME_REFUSED, None, f"exit_exceeds_confirmed_position:{capacity}")

            now = self._now()
            try:
                self._admission.admit(ACTION_SUBMIT, request, None, now=now)
            except AdmissionRefused as exc:
                return OmsResult(OUTCOME_REFUSED, None, f"admission_refused:{exc}")

            decision = self._rate.check_and_consume(
                exchange=request.exchange,
                correlation_id=request.client_order_id,
                now=now,
                request_type=REQUEST_TYPE_PLACE,
            )
            if not decision.allowed:
                return OmsResult(OUTCOME_REFUSED, None, f"rate_limited:{decision.reason}")

            order, _created = self._store.create_authorised(request, now=now)
            order, _ = self._store.apply(
                order.client_order_id,
                to_state=S.SUBMITTED,
                event_type="SUBMIT_SENT",
                now=now,
                payload={"broker_tag": order.broker_tag},
                expected_version=order.version,
            )
            payload = BrokerOrderPayload(
                tag=order.broker_tag,
                exchange=request.exchange,
                tradingsymbol=request.tradingsymbol,
                transaction_type=request.side,
                quantity=int(request.quantity),
                order_type=request.order_type,
                product=request.product,
                validity=request.validity,
                price=request.price,
                trigger_price=request.trigger_price,
                market_protection=request.market_protection,
            )
            kind, value = self._call("submit", order.client_order_id, lambda: self._broker.submit(payload))
            return self._settle_submit(order, kind, value)

    def _settle_submit(self, order: OmsOrder, kind: str, value: Any) -> OmsResult:
        now = self._now()
        if kind == "OK":
            order, _ = self._store.apply(
                order.client_order_id,
                to_state=S.ACKED,
                event_type="BROKER_ACK",
                now=now,
                updates={"broker_order_id": value.broker_order_id},
            )
            return OmsResult(OUTCOME_ACCEPTED, order)
        if kind == "ERROR" and isinstance(value, BrokerRejectedError):
            order, _ = self._store.apply(
                order.client_order_id,
                to_state=S.REJECTED,
                event_type="BROKER_REJECTED",
                now=now,
                updates={"reason": str(value)[:200]},
            )
            return OmsResult(OUTCOME_REJECTED, order, str(value))
        detail = "deadline_exceeded" if kind == "TIMEOUT" else type(value).__name__
        order, _ = self._store.apply(
            order.client_order_id,
            to_state=S.UNCERTAIN,
            event_type="SUBMIT_OUTCOME_UNKNOWN",
            now=now,
            updates={"reason": detail},
        )
        return OmsResult(OUTCOME_UNCERTAIN, order, detail)

    # ----------------------------------------------------------------- sync

    def _locate(self, order: OmsOrder) -> str | None:
        if order.broker_order_id:
            return order.broker_order_id
        for status in self._broker.fetch_orders():
            if status.tag == order.broker_tag:
                return status.broker_order_id
        return None

    def sync_order(self, client_order_id: str) -> OmsResult:
        """Pull broker status and trades for one order and apply them."""
        with self._lock:
            order = self._store.get(client_order_id)
            if order is None:
                return OmsResult(OUTCOME_REFUSED, None, "unknown_order")
            if order.is_terminal:
                return OmsResult(order.state, order, "terminal")
            if order.state == S.AUTHORISED:
                return OmsResult(order.state, order, "not_submitted")
            try:
                broker_id = self._locate(order)
                if broker_id is None:
                    return OmsResult(OUTCOME_PENDING, order, "not_found_at_broker")
                history = list(self._broker.fetch_order_history(broker_id))
                trades = list(self._broker.fetch_order_trades(broker_id))
            except BrokerError as exc:
                return OmsResult(OUTCOME_PENDING, order, f"broker_unavailable:{type(exc).__name__}")
            if not history:
                return OmsResult(OUTCOME_PENDING, order, "no_broker_history")
            return self._apply_status(order, broker_id, history[-1], trades)

    def _apply_status(
        self, order: OmsOrder, broker_id: str, status: BrokerOrderStatus, broker_trades: Sequence[BrokerTrade]
    ) -> OmsResult:
        now = self._now()
        known = {t.trade_id for t in self._store.trades(order.client_order_id)}
        new_trades = [t for t in broker_trades if t.trade_id not in known]
        all_trades = list(self._store.trades(order.client_order_id)) + new_trades
        traded = sum(int(t.quantity) for t in all_trades)
        quantity = int(status.quantity) if status.quantity else order.quantity
        awaiting_trades = int(status.filled_quantity) > traded

        broker_status = (status.status or "").upper()
        working = S.state_for_fill(filled=traded, quantity=quantity, working_state=S.ACKED)
        if broker_status == BROKER_COMPLETE:
            target = S.FILLED if traded >= quantity else working
        elif broker_status == BROKER_REJECTED:
            target = working if awaiting_trades else S.REJECTED
        elif broker_status == BROKER_CANCELLED:
            target = working if awaiting_trades else (S.EXPIRED if status.expired else S.CANCELLED)
        elif broker_status in ("MODIFY PENDING", "MODIFY VALIDATION PENDING") and order.state == S.PENDING_MODIFY:
            target = S.PENDING_MODIFY
        elif broker_status == "CANCEL PENDING" and order.state == S.PENDING_CANCEL:
            target = S.PENDING_CANCEL
        else:
            target = working

        updates: dict[str, Any] = {}
        if order.broker_order_id != broker_id:
            updates["broker_order_id"] = broker_id
        if traded != order.filled_qty:
            updates["filled_qty"] = traded
            updates["average_price"] = _vwap(all_trades)
        if quantity != order.quantity:
            updates["quantity"] = quantity
        if status.price is not None and status.price != order.price:
            updates["price"] = status.price
        if status.trigger_price is not None and status.trigger_price != order.trigger_price:
            updates["trigger_price"] = status.trigger_price
        if broker_status != (order.last_broker_status or ""):
            updates["last_broker_status"] = broker_status
        if target == S.REJECTED and status.status_message:
            updates["reason"] = status.status_message[:200]

        if target == order.state and not updates and not new_trades:
            return OmsResult(order.state, order, "unchanged")
        payload = {"broker_status": broker_status}
        if awaiting_trades:
            payload["awaiting_trades"] = int(status.filled_quantity) - traded
        order, _ = self._store.apply(
            order.client_order_id,
            to_state=target,
            event_type="BROKER_SYNC",
            now=now,
            updates=updates,
            trades=new_trades,
            payload=payload,
        )
        return OmsResult(order.state, order)

    # --------------------------------------------------------------- modify

    def modify(
        self,
        client_order_id: str,
        *,
        price: Decimal | None = None,
        trigger_price: Decimal | None = None,
        quantity: int | None = None,
    ) -> OmsResult:
        with self._lock:
            order = self._store.get(client_order_id)
            if order is None:
                return OmsResult(OUTCOME_REFUSED, None, "unknown_order")
            if order.state not in (S.ACKED, S.PARTIAL) or not order.broker_order_id:
                return OmsResult(OUTCOME_REFUSED, order, f"not_modifiable_in_state:{order.state}")
            if order.modification_count >= self._max_mods:
                return OmsResult(OUTCOME_REFUSED, order, "modification_limit_reached")
            if quantity is not None and quantity <= order.filled_qty:
                return OmsResult(OUTCOME_REFUSED, order, "quantity_not_above_filled")
            if price is None and trigger_price is None and quantity is None:
                return OmsResult(OUTCOME_REFUSED, order, "no_changes")

            original = self._request_for(order)
            try:
                modified = validate_order_request(
                    replace(
                        original,
                        price=price if price is not None else original.price,
                        trigger_price=trigger_price if trigger_price is not None else original.trigger_price,
                        quantity=quantity if quantity is not None else original.quantity,
                    )
                )
            except OrderValidationError as exc:
                return OmsResult(OUTCOME_REFUSED, order, str(exc))
            if order.intent == INTENT_EXIT and quantity is not None and quantity > order.quantity:
                extra = quantity - order.quantity
                if extra > self._exit_capacity(order.exchange, order.tradingsymbol, order.side):
                    return OmsResult(OUTCOME_REFUSED, order, "exit_exceeds_confirmed_position")

            now = self._now()
            try:
                self._admission.admit(ACTION_MODIFY, modified, order, now=now)
            except AdmissionRefused as exc:
                return OmsResult(OUTCOME_REFUSED, order, f"admission_refused:{exc}")
            decision = self._rate.check_and_consume(
                exchange=order.exchange, correlation_id=client_order_id, now=now, request_type=REQUEST_TYPE_MODIFY
            )
            if not decision.allowed:
                return OmsResult(OUTCOME_REFUSED, order, f"rate_limited:{decision.reason}")

            prior_state = order.state
            order, _ = self._store.apply(
                client_order_id,
                to_state=S.PENDING_MODIFY,
                event_type="MODIFY_SENT",
                now=now,
                updates={"modification_count": order.modification_count + 1},
                payload={
                    "price": None if price is None else str(price),
                    "trigger_price": None if trigger_price is None else str(trigger_price),
                    "quantity": quantity,
                },
                expected_version=order.version,
            )
            broker_id = order.broker_order_id
            kind, value = self._call(
                "modify",
                client_order_id,
                lambda: self._broker.request_modification(
                    broker_id, quantity=quantity, price=price, trigger_price=trigger_price
                ),
            )
            return self._settle_change(order, prior_state, kind, value, "MODIFY")

    def _settle_change(self, order: OmsOrder, prior_state: str, kind: str, value: Any, label: str) -> OmsResult:
        now = self._now()
        if kind == "OK":
            synced = self.sync_order(order.client_order_id)
            return OmsResult(OUTCOME_ACCEPTED, synced.order, synced.reason)
        if kind == "ERROR" and isinstance(value, BrokerRejectedError):
            synced = self.sync_order(order.client_order_id)
            current = synced.order or order
            if current.state in (S.PENDING_MODIFY, S.PENDING_CANCEL):
                restore = S.state_for_fill(filled=current.filled_qty, quantity=current.quantity)
                if restore == S.FILLED:
                    restore = prior_state
                current, _ = self._store.apply(
                    order.client_order_id,
                    to_state=restore,
                    event_type=f"{label}_REJECTED",
                    now=now,
                    updates={"reason": str(value)[:200]},
                )
            else:
                self._store.append_event(order.client_order_id, f"{label}_REJECTED", {"reason": str(value)[:200]}, now=now)
            return OmsResult(OUTCOME_REJECTED, current, str(value))
        detail = "deadline_exceeded" if kind == "TIMEOUT" else type(value).__name__
        current = self._store.get(order.client_order_id) or order
        if current.is_terminal:
            return OmsResult(current.state, current, detail)
        current, _ = self._store.apply(
            order.client_order_id,
            to_state=S.UNCERTAIN,
            event_type=f"{label}_OUTCOME_UNKNOWN",
            now=now,
            updates={"reason": f"{label.lower()}:{detail}"},
        )
        return OmsResult(OUTCOME_UNCERTAIN, current, detail)

    @staticmethod
    def _request_for(order: OmsOrder) -> OrderRequest:
        return OrderRequest(
            client_order_id=order.client_order_id,
            intent=order.intent,
            exchange=order.exchange,
            tradingsymbol=order.tradingsymbol,
            side=order.side,
            quantity=order.quantity,
            order_type=order.order_type,
            product=order.product,
            validity=order.validity,
            price=order.price,
            trigger_price=order.trigger_price,
            market_protection=order.market_protection,
            lot_size=order.lot_size,
            strategy_ref=order.strategy_ref,
        )

    # --------------------------------------------------------------- cancel

    def cancel(self, client_order_id: str) -> OmsResult:
        with self._lock:
            order = self._store.get(client_order_id)
            if order is None:
                return OmsResult(OUTCOME_REFUSED, None, "unknown_order")
            if order.is_terminal:
                return OmsResult(OUTCOME_REFUSED, order, f"terminal:{order.state}")
            now = self._now()
            if order.state == S.AUTHORISED:
                order, _ = self._store.apply(
                    client_order_id, to_state=S.CANCELLED, event_type="CANCELLED_BEFORE_SUBMISSION", now=now
                )
                return OmsResult(OUTCOME_ACCEPTED, order, "never_submitted")
            if order.state in (S.SUBMITTED, S.UNCERTAIN) and not order.broker_order_id:
                synced = self.sync_order(client_order_id)
                order = synced.order or order
                if order.is_terminal:
                    return OmsResult(order.state, order, "resolved_on_sync")
                if not order.broker_order_id:
                    return OmsResult(OUTCOME_REFUSED, order, "broker_order_not_located")
            if order.state == S.PENDING_CANCEL:
                return OmsResult(OUTCOME_PENDING, order, "cancel_already_pending")
            if order.state == S.SUBMITTED:
                return OmsResult(OUTCOME_REFUSED, order, "awaiting_submit_outcome")

            try:
                self._admission.admit(ACTION_CANCEL, self._request_for(order), order, now=now)
            except AdmissionRefused as exc:
                return OmsResult(OUTCOME_REFUSED, order, f"admission_refused:{exc}")
            decision = self._rate.check_and_consume(
                exchange=order.exchange, correlation_id=client_order_id, now=now, request_type=REQUEST_TYPE_CANCEL
            )
            if not decision.allowed:
                return OmsResult(OUTCOME_REFUSED, order, f"rate_limited:{decision.reason}")

            prior_state = order.state
            order, _ = self._store.apply(
                client_order_id,
                to_state=S.PENDING_CANCEL,
                event_type="CANCEL_SENT",
                now=now,
                expected_version=order.version,
            )
            broker_id = order.broker_order_id
            kind, value = self._call("cancel", client_order_id, lambda: self._broker.request_cancellation(broker_id))
            return self._settle_change(order, prior_state, kind, value, "CANCEL")

    # ------------------------------------------------------ expiry/recovery

    def expire_unsubmitted(self, *, older_than: timedelta) -> list[OmsOrder]:
        """AUTHORISED orders never handed to the broker expire after ``older_than``."""
        with self._lock:
            now = self._now()
            expired: list[OmsOrder] = []
            for o in self._store.list_orders([S.AUTHORISED]):
                if now - datetime.fromisoformat(o.created_at) >= older_than:
                    o2, _ = self._store.apply(o.client_order_id, to_state=S.EXPIRED, event_type="EXPIRED_UNSUBMITTED", now=now)
                    expired.append(o2)
            return expired

    def recover_stranded(self) -> list[RecoveryEntry]:
        """Startup recovery. Never resubmits; only resolves from broker evidence.

        * AUTHORISED: the broker was never called (write-ahead happens first) -> EXPIRED.
        * SUBMITTED: the process stopped mid-call -> UNCERTAIN, then broker sync.
        * Every other open order: broker sync.
        """
        report: list[RecoveryEntry] = []
        with self._lock:
            for o in self._store.list_orders(S.OPEN_STATES):
                before = o.state
                now = self._now()
                if o.state == S.AUTHORISED:
                    o2, _ = self._store.apply(
                        o.client_order_id, to_state=S.EXPIRED, event_type="RECOVERY_NEVER_SUBMITTED", now=now
                    )
                    report.append(RecoveryEntry(o.client_order_id, before, o2.state, "never_submitted"))
                    continue
                if o.state == S.SUBMITTED:
                    self._store.apply(
                        o.client_order_id,
                        to_state=S.UNCERTAIN,
                        event_type="RECOVERY_STRANDED_SUBMISSION",
                        now=now,
                        updates={"reason": "stranded_submission"},
                    )
                res = self.sync_order(o.client_order_id)
                after = res.order.state if res.order else before
                report.append(RecoveryEntry(o.client_order_id, before, after, res.reason or res.outcome))
        return report

    def resolve_not_at_broker(self, client_order_id: str, *, operator: str, reason: str) -> OmsResult:
        """Operator resolution of an UNCERTAIN order the broker has no record of."""
        with self._lock:
            if not operator or not operator.strip():
                return OmsResult(OUTCOME_REFUSED, None, "operator_required")
            order = self._store.get(client_order_id)
            if order is None or order.state != S.UNCERTAIN:
                return OmsResult(OUTCOME_REFUSED, order, "not_uncertain")
            try:
                located = self._locate(order)
            except BrokerError as exc:
                return OmsResult(OUTCOME_REFUSED, order, f"broker_unavailable:{type(exc).__name__}")
            if located is not None:
                return OmsResult(OUTCOME_REFUSED, order, "order_exists_at_broker")
            order, _ = self._store.apply(
                client_order_id,
                to_state=S.REJECTED,
                event_type="OPERATOR_RESOLVED_NOT_AT_BROKER",
                now=self._now(),
                updates={"reason": f"operator_resolved:{reason[:120]}"},
                payload={"operator": operator.strip()},
            )
            return OmsResult(OUTCOME_REJECTED, order, "operator_resolved")
