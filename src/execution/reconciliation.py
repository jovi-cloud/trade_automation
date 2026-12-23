"""Broker order reconciliation (R1.3).

Compares BrokerOrderLedger to a BrokerReadSnapshot. Never infers fills from ACK.
Never silently overwrites local records on mismatch. Incomplete snapshots fail closed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Iterable, Sequence

from src.execution.broker_models import (
    BROKER_ORDER_CANCELLED,
    BROKER_ORDER_COMPLETE,
    BROKER_ORDER_OPEN,
    BROKER_ORDER_REJECTED,
    BROKER_ORDER_TRIGGER_PENDING,
    BrokerOrderView,
    BrokerPositionView,
    BrokerReadSnapshot,
    BrokerTradeView,
)
from src.execution.broker_read import BrokerReadError, BrokerReadPort
from src.execution.ledger import (
    STATE_ACKED,
    STATE_AUTHORISED,
    STATE_CANCELLED,
    STATE_FILLED,
    STATE_PARTIAL,
    STATE_REJECTED,
    STATE_SUBMITTED,
    STATE_UNCERTAIN,
    BrokerOrderLedger,
    BrokerOrderRecord,
)

# Discrepancy codes
DISC_INCOMPLETE_SNAPSHOT = "INCOMPLETE_BROKER_SNAPSHOT"
DISC_BROKER_READ_ERROR = "BROKER_READ_ERROR"
DISC_LOCAL_MISSING_FROM_BROKER = "LOCAL_ORDER_MISSING_FROM_BROKER"
DISC_UNKNOWN_BROKER_ORDER = "UNKNOWN_BROKER_ORDER"
DISC_QTY_MISMATCH = "FILLED_QTY_MISMATCH"
DISC_AVG_PRICE_MISMATCH = "AVERAGE_PRICE_MISMATCH"
DISC_POSITION_MISMATCH = "POSITION_MISMATCH"
DISC_DUPLICATE_BROKER_ORDER = "DUPLICATE_BROKER_ORDER_ID"
DISC_DUPLICATE_BROKER_TRADE = "DUPLICATE_BROKER_TRADE_ID"
DISC_ACK_IMPLIES_FILL = "ACK_MUST_NOT_IMPLY_FILL"
DISC_STATE_MISMATCH = "ORDER_STATE_MISMATCH"
DISC_TRADE_QTY_MISMATCH = "TRADE_FILL_QTY_MISMATCH"


@dataclass(frozen=True)
class Discrepancy:
    code: str
    detail: str
    client_order_id: str | None = None
    broker_order_id: str | None = None


@dataclass(frozen=True)
class VerifiedRecovery:
    """Unambiguous recovery for UNCERTAIN/SUBMITTED local rows only."""

    client_order_id: str
    new_state: str
    broker_order_id: str | None
    filled_qty: int
    average_fill_price: str | None
    detail: str


@dataclass(frozen=True)
class ReconciliationReport:
    complete: bool
    matched: bool
    blocked: bool
    discrepancies: tuple[Discrepancy, ...]
    recoveries: tuple[VerifiedRecovery, ...] = ()
    snapshot_detail: str = ""

    @property
    def ok(self) -> bool:
        return self.complete and self.matched and not self.blocked


def _avg_str(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _price_equal(a: str | None, b: Decimal | None) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    try:
        return Decimal(a) == b
    except Exception:  # noqa: BLE001
        return False


def _broker_status_to_local(status: str, filled: int, authorised: int) -> str | None:
    if status == BROKER_ORDER_REJECTED:
        return STATE_REJECTED
    if status == BROKER_ORDER_CANCELLED:
        return STATE_CANCELLED
    if status in {BROKER_ORDER_OPEN, BROKER_ORDER_TRIGGER_PENDING}:
        if filled > 0:
            return STATE_PARTIAL if filled < authorised else STATE_FILLED
        return STATE_ACKED
    if status == BROKER_ORDER_COMPLETE:
        if filled <= 0:
            return None  # complete with zero fill is inconsistent
        if filled < authorised:
            return STATE_PARTIAL
        return STATE_FILLED
    return None


def _index_orders(
    orders: Sequence[BrokerOrderView],
) -> tuple[dict[str, BrokerOrderView], dict[str, BrokerOrderView], list[Discrepancy]]:
    by_broker: dict[str, BrokerOrderView] = {}
    by_client: dict[str, BrokerOrderView] = {}
    discs: list[Discrepancy] = []
    seen_broker: set[str] = set()
    for order in orders:
        if order.broker_order_id in seen_broker:
            discs.append(
                Discrepancy(
                    DISC_DUPLICATE_BROKER_ORDER,
                    f"duplicate broker_order_id={order.broker_order_id}",
                    client_order_id=order.client_order_id,
                    broker_order_id=order.broker_order_id,
                )
            )
            continue
        seen_broker.add(order.broker_order_id)
        by_broker[order.broker_order_id] = order
        if order.client_order_id:
            by_client[order.client_order_id] = order
    return by_broker, by_client, discs


def _trade_fills_by_order(trades: Sequence[BrokerTradeView]) -> tuple[dict[str, int], list[Discrepancy]]:
    qty: dict[str, int] = {}
    seen_trades: set[str] = set()
    discs: list[Discrepancy] = []
    for trade in trades:
        if trade.trade_id in seen_trades:
            discs.append(
                Discrepancy(
                    DISC_DUPLICATE_BROKER_TRADE,
                    f"duplicate trade_id={trade.trade_id}",
                    broker_order_id=trade.broker_order_id,
                )
            )
            continue
        seen_trades.add(trade.trade_id)
        qty[trade.broker_order_id] = qty.get(trade.broker_order_id, 0) + trade.quantity
    return qty, discs


def _position_map(positions: Sequence[BrokerPositionView]) -> dict[str, int]:
    out: dict[str, int] = {}
    for pos in positions:
        out[pos.contract_id] = out.get(pos.contract_id, 0) + pos.quantity
    return out


def _expected_open_from_local(records: Iterable[BrokerOrderRecord]) -> dict[str, int]:
    """Net open qty implied by local FILLED/PARTIAL long entries (ENTRY buys)."""
    out: dict[str, int] = {}
    for rec in records:
        if rec.state not in {STATE_FILLED, STATE_PARTIAL}:
            continue
        if rec.filled_qty <= 0:
            continue
        payload = rec.authorisation_payload or {}
        contract = payload.get("contract_id")
        side = payload.get("side")
        intent = rec.intent_type
        if not contract:
            continue
        qty = rec.filled_qty
        if intent == "EXIT" or side == "SELL":
            out[str(contract)] = out.get(str(contract), 0) - qty
        else:
            out[str(contract)] = out.get(str(contract), 0) + qty
    return {k: v for k, v in out.items() if v != 0}


class OrderReconciliationEngine:
    """Compare local ledger to broker read snapshot; fail closed on inconsistency."""

    def __init__(self, ledger: BrokerOrderLedger, *, audit_store: object | None = None) -> None:
        self._ledger = ledger
        if audit_store is not None:
            self._audit = audit_store
        elif getattr(ledger, "path", None) is not None:
            from src.compliance.audit_trail import AuditTrailStore, default_audit_db_path

            self._audit = AuditTrailStore(default_audit_db_path(ledger.path))
        else:
            self._audit = None

    def reconcile_snapshot(self, snapshot: BrokerReadSnapshot) -> ReconciliationReport:
        discs: list[Discrepancy] = []
        recoveries: list[VerifiedRecovery] = []

        if not snapshot.complete:
            detail = snapshot.detail or "broker_snapshot_incomplete"
            discs.append(Discrepancy(DISC_INCOMPLETE_SNAPSHOT, detail))
            self._ledger.set_reconciliation_mismatch(True, detail)
            return ReconciliationReport(
                complete=False,
                matched=False,
                blocked=True,
                discrepancies=tuple(discs),
                snapshot_detail=detail,
            )

        by_broker, by_client, dup_discs = _index_orders(snapshot.orders)
        discs.extend(dup_discs)
        trade_qty, trade_discs = _trade_fills_by_order(snapshot.trades)
        discs.extend(trade_discs)

        # ACK with fill is illegal evidence.
        for order in snapshot.orders:
            if (
                order.status in {BROKER_ORDER_OPEN, BROKER_ORDER_TRIGGER_PENDING}
                and order.filled_quantity > 0
                and order.average_price is not None
                and order.status == BROKER_ORDER_OPEN
            ):
                # Open+filled is PARTIAL — allowed. Only reject if filled claimed with
                # status that means ACK-only; OPEN with fill is partial working order.
                pass
            if order.filled_quantity == 0 and order.average_price is not None:
                # Parser should strip this; if present, treat as data-quality issue.
                discs.append(
                    Discrepancy(
                        DISC_ACK_IMPLIES_FILL,
                        "average_price present with zero filled_quantity",
                        client_order_id=order.client_order_id,
                        broker_order_id=order.broker_order_id,
                    )
                )

        local_records = self._ledger.list_orders()
        matched_broker_ids: set[str] = set()

        for rec in local_records:
            if rec.state == STATE_AUTHORISED:
                # Never submitted — need not appear at the broker.
                continue

            broker = None
            if rec.broker_order_id and rec.broker_order_id in by_broker:
                broker = by_broker[rec.broker_order_id]
            elif rec.client_order_id in by_client:
                broker = by_client[rec.client_order_id]

            if broker is None:
                discs.append(
                    Discrepancy(
                        DISC_LOCAL_MISSING_FROM_BROKER,
                        f"local state={rec.state} not found at broker",
                        client_order_id=rec.client_order_id,
                        broker_order_id=rec.broker_order_id,
                    )
                )
                continue

            matched_broker_ids.add(broker.broker_order_id)

            fill_evidence = broker.filled_quantity
            if broker.broker_order_id in trade_qty:
                fill_evidence = trade_qty[broker.broker_order_id]
                if fill_evidence != broker.filled_quantity:
                    discs.append(
                        Discrepancy(
                            DISC_TRADE_QTY_MISMATCH,
                            f"order.filled={broker.filled_quantity} trades_sum={fill_evidence}",
                            client_order_id=rec.client_order_id,
                            broker_order_id=broker.broker_order_id,
                        )
                    )

            mapped = _broker_status_to_local(
                broker.status, fill_evidence, rec.authorised_qty
            )
            if mapped is None and broker.status == BROKER_ORDER_COMPLETE and fill_evidence <= 0:
                discs.append(
                    Discrepancy(
                        DISC_STATE_MISMATCH,
                        "COMPLETE with zero fill is inconsistent",
                        client_order_id=rec.client_order_id,
                        broker_order_id=broker.broker_order_id,
                    )
                )

            pending_recovery = rec.state in {STATE_UNCERTAIN, STATE_SUBMITTED}

            # Never treat ACK as fill: broker open/ack with zero fill vs local fill.
            if broker.filled_quantity == 0 and rec.filled_qty > 0 and not pending_recovery:
                discs.append(
                    Discrepancy(
                        DISC_QTY_MISMATCH,
                        f"local filled={rec.filled_qty} broker filled=0",
                        client_order_id=rec.client_order_id,
                        broker_order_id=broker.broker_order_id,
                    )
                )

            if (
                not pending_recovery
                and rec.filled_qty != fill_evidence
                and rec.state in {STATE_PARTIAL, STATE_FILLED, STATE_ACKED}
                and not (rec.state == STATE_ACKED and fill_evidence == 0)
            ):
                discs.append(
                    Discrepancy(
                        DISC_QTY_MISMATCH,
                        f"local filled={rec.filled_qty} broker/trades filled={fill_evidence}",
                        client_order_id=rec.client_order_id,
                        broker_order_id=broker.broker_order_id,
                    )
                )

            if (
                not pending_recovery
                and rec.state in {STATE_PARTIAL, STATE_FILLED}
                and fill_evidence > 0
                and not _price_equal(rec.average_fill_price, broker.average_price)
            ):
                discs.append(
                    Discrepancy(
                        DISC_AVG_PRICE_MISMATCH,
                        f"local avg={rec.average_fill_price} broker avg={broker.average_price}",
                        client_order_id=rec.client_order_id,
                        broker_order_id=broker.broker_order_id,
                    )
                )

            # Verified recovery for uncertain/submitted when broker status maps cleanly.
            if pending_recovery and mapped is not None:
                avg = _avg_str(broker.average_price) if fill_evidence > 0 else None
                recoveries.append(
                    VerifiedRecovery(
                        client_order_id=rec.client_order_id,
                        new_state=mapped,
                        broker_order_id=broker.broker_order_id,
                        filled_qty=fill_evidence if mapped != STATE_ACKED else 0,
                        average_fill_price=avg if mapped != STATE_ACKED else None,
                        detail=f"verified_from_broker_status={broker.status}",
                    )
                )

        for order in snapshot.orders:
            if order.broker_order_id in matched_broker_ids:
                continue
            # Unknown broker order (no local client/broker id match).
            local_hit = self._ledger.get(order.client_order_id) if order.client_order_id else None
            if local_hit is None:
                discs.append(
                    Discrepancy(
                        DISC_UNKNOWN_BROKER_ORDER,
                        f"broker order not in local ledger symbol={order.tradingsymbol}",
                        client_order_id=order.client_order_id,
                        broker_order_id=order.broker_order_id,
                    )
                )

        # Position check vs local filled net, overlaying verified recovery fills
        # so UNCERTAIN/SUBMITTED rows can recover without a false position mismatch.
        expected = _expected_open_from_local(local_records)
        local_by_id = {r.client_order_id: r for r in local_records}
        for recovery in recoveries:
            if recovery.new_state not in {STATE_FILLED, STATE_PARTIAL}:
                continue
            if recovery.filled_qty <= 0:
                continue
            rec = local_by_id.get(recovery.client_order_id)
            if rec is None:
                continue
            payload = rec.authorisation_payload or {}
            contract = payload.get("contract_id")
            if not contract:
                continue
            side = payload.get("side")
            intent = rec.intent_type
            qty = recovery.filled_qty
            if intent == "EXIT" or side == "SELL":
                expected[str(contract)] = expected.get(str(contract), 0) - qty
            else:
                expected[str(contract)] = expected.get(str(contract), 0) + qty
        expected = {k: v for k, v in expected.items() if v != 0}

        actual = _position_map(snapshot.positions)
        for key in sorted(set(expected) | set(actual)):
            if expected.get(key, 0) != actual.get(key, 0):
                discs.append(
                    Discrepancy(
                        DISC_POSITION_MISMATCH,
                        f"{key}: local_implied={expected.get(key, 0)} broker={actual.get(key, 0)}",
                    )
                )

        # Recoveries are not discrepancies; strip recovery-related qty mismatches for uncertain rows
        # that we can uniquely recover — already gated above.

        # Pending recoveries are not mismatches by themselves; other discrepancies block.
        matched = len(discs) == 0
        if matched:
            self._ledger.clear_reconciliation_mismatch()
        else:
            detail = ";".join(f"{d.code}:{d.detail}" for d in discs[:8])
            self._ledger.set_reconciliation_mismatch(True, detail)

        report = ReconciliationReport(
            complete=True,
            matched=matched,
            blocked=not matched,
            discrepancies=tuple(discs),
            recoveries=tuple(recoveries),
            snapshot_detail=snapshot.detail,
        )
        if self._audit is not None:
            ident_meta = [
                {
                    "client_order_id": r.client_order_id,
                    "order_identification": r.authorisation_payload.get("order_identification"),
                }
                for r in local_records
                if r.authorisation_payload.get("order_identification") is not None
            ]
            self._audit.append_event(
                event_type="RECONCILIATION_RESULT",
                source="reconciliation_engine",
                actor="SYSTEM",
                correlation_id=f"recon-{len(discs)}",
                payload={
                    "complete": report.complete,
                    "matched": report.matched,
                    "blocked": report.blocked,
                    "discrepancy_count": len(discs),
                    "order_identifications": ident_meta,
                },
            )
        return report

    def reconcile(self, broker: BrokerReadPort) -> ReconciliationReport:
        try:
            snapshot = broker.fetch_snapshot()
        except BrokerReadError as error:
            detail = str(error)
            self._ledger.set_reconciliation_mismatch(True, detail)
            return ReconciliationReport(
                complete=False,
                matched=False,
                blocked=True,
                discrepancies=(Discrepancy(DISC_BROKER_READ_ERROR, detail),),
                snapshot_detail=detail,
            )
        return self.reconcile_snapshot(snapshot)

    def apply_verified_recoveries(
        self, report: ReconciliationReport
    ) -> list[BrokerOrderRecord]:
        """Apply recoveries only when the snapshot is complete and matched.

        If any discrepancy remains, refuse to mutate local rows (fail closed).
        """
        if not report.complete or report.discrepancies or not report.matched:
            return []
        updated: list[BrokerOrderRecord] = []
        for recovery in report.recoveries:
            rec = self._ledger.get(recovery.client_order_id)
            if rec is None or rec.state not in {STATE_UNCERTAIN, STATE_SUBMITTED}:
                continue
            updated.append(
                self._ledger.apply_broker_update(
                    recovery.client_order_id,
                    new_state=recovery.new_state,
                    broker_order_id=recovery.broker_order_id,
                    filled_qty=recovery.filled_qty,
                    average_fill_price=recovery.average_fill_price,
                    broker_payload={"reconciliation": recovery.detail},
                )
            )
        if updated and not self._ledger.list_blocking():
            self._ledger.clear_reconciliation_mismatch()
        return updated
