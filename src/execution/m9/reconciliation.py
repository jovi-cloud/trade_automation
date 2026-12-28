"""M9 reconciliation outcomes over OMS, fills, positions and account evidence.

Discrepancies are never silently overwritten. Unknown timeouts remain unresolved
until broker evidence is obtained.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable, Mapping

from src.execution.m9.contracts import ReconciliationResult, require_aware

CLEAN = "CLEAN"
DISCREPANCY = "DISCREPANCY"
UNKNOWN = "UNKNOWN"
STALE = "STALE"
RECONCILIATION_REQUIRED = "RECONCILIATION_REQUIRED"


@dataclass(frozen=True)
class OrderView:
    client_order_id: str
    broker_order_id: str | None
    state: str
    quantity: int
    filled_quantity: int
    unresolved: bool = False


@dataclass(frozen=True)
class FillView:
    fill_id: str
    client_order_id: str
    quantity: int


@dataclass(frozen=True)
class PositionView:
    key: str
    quantity: int


def reconcile_execution(
    *,
    now: datetime,
    provenance: str,
    internal_orders: Iterable[OrderView],
    broker_orders: Iterable[OrderView] | None,
    fills: Iterable[FillView],
    internal_positions: Iterable[PositionView],
    broker_positions: Iterable[PositionView] | None,
    account_fresh: bool,
    account_available: bool,
) -> ReconciliationResult:
    require_aware(now, "now")
    discrepancies: list[str] = []

    if not account_available:
        return ReconciliationResult(
            outcome=UNKNOWN,
            observed_at=now,
            provenance=provenance,
            discrepancies=("account_snapshot_unavailable",),
            detail="account evidence missing",
        ).validate()
    if not account_fresh:
        return ReconciliationResult(
            outcome=STALE,
            observed_at=now,
            provenance=provenance,
            discrepancies=("stale_account_evidence",),
            detail="stale account evidence",
        ).validate()
    if broker_orders is None or broker_positions is None:
        return ReconciliationResult(
            outcome=UNKNOWN,
            observed_at=now,
            provenance=provenance,
            discrepancies=("broker_snapshot_unavailable",),
            detail="broker evidence missing",
        ).validate()

    internal = {o.client_order_id: o for o in internal_orders}
    broker_by_client = {o.client_order_id: o for o in broker_orders}
    broker_ids = [o.broker_order_id for o in broker_orders if o.broker_order_id]
    if len(broker_ids) != len(set(broker_ids)):
        discrepancies.append("duplicate_broker_orders")

    fill_ids = [f.fill_id for f in fills]
    if len(fill_ids) != len(set(fill_ids)):
        discrepancies.append("duplicate_fills")

    filled_by_order: dict[str, int] = {}
    for fill in fills:
        filled_by_order[fill.client_order_id] = filled_by_order.get(fill.client_order_id, 0) + int(fill.quantity)

    unresolved = False
    for cid, order in internal.items():
        if order.unresolved or order.state in {"UNKNOWN", "RECONCILIATION_REQUIRED", "SUBMISSION_PENDING"}:
            unresolved = True
            discrepancies.append(f"unresolved_timeout:{cid}")
        if cid not in broker_by_client and order.state not in {"REJECTED", "FAILED", "CREATED", "VALIDATING", "READY"}:
            discrepancies.append(f"missing_broker_order:{cid}")
        fill_qty = filled_by_order.get(cid, 0)
        if fill_qty != order.filled_quantity:
            discrepancies.append(f"quantity_mismatch:{cid}")
        if order.filled_quantity > order.quantity:
            discrepancies.append(f"quantity_conservation_violated:{cid}")
        broker_order = broker_by_client.get(cid)
        if broker_order is not None and broker_order.filled_quantity != order.filled_quantity:
            discrepancies.append(f"broker_fill_mismatch:{cid}")

    for cid in broker_by_client:
        if cid not in internal:
            discrepancies.append(f"unknown_broker_order:{cid}")

    internal_pos = {p.key: p.quantity for p in internal_positions}
    broker_pos = {p.key: p.quantity for p in broker_positions}
    for key in set(internal_pos) | set(broker_pos):
        if internal_pos.get(key, 0) != broker_pos.get(key, 0):
            discrepancies.append(f"position_discrepancy:{key}")

    if unresolved:
        outcome = RECONCILIATION_REQUIRED
    elif discrepancies:
        outcome = DISCREPANCY
    else:
        outcome = CLEAN
    return ReconciliationResult(
        outcome=outcome,
        observed_at=now,
        provenance=provenance,
        discrepancies=tuple(discrepancies),
        detail="ok" if outcome == CLEAN else "discrepancies_recorded_not_overwritten",
    ).validate()


def map_oms_recon_outcome(oms_outcome: str | None, *, unresolved: bool = False, stale: bool = False) -> str:
    if stale:
        return STALE
    if unresolved:
        return RECONCILIATION_REQUIRED
    text = str(oms_outcome or "").upper()
    if text == "CLEAN":
        return CLEAN
    if text in {"BLOCKED", "FAILED", "DISCREPANCY"}:
        return DISCREPANCY
    if not text:
        return UNKNOWN
    return UNKNOWN
