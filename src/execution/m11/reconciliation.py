"""M11E broker reconciliation.

Compares OMS records with order-book, trade-book, position and margin
observations. Genuine broker data is used only when a valid read-only snapshot
is supplied. Synthetic fixtures stay labelled. Discrepancies are never
silently overwritten. Broker state is never mutated.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable, Mapping

from src.execution.m9.contracts import ReconciliationResult, require_aware
from src.execution.m9.reconciliation import (
    CLEAN,
    DISCREPANCY,
    RECONCILIATION_REQUIRED,
    STALE,
    UNKNOWN,
    FillView,
    OrderView,
    PositionView,
    reconcile_execution,
)

PROVENANCE_GENUINE = "GENUINE"
PROVENANCE_SYNTHETIC = "SYNTHETIC"
PROVENANCE_UNAVAILABLE = "UNAVAILABLE"


def _as_order_views(rows: Iterable[Mapping[str, Any]] | None) -> list[OrderView] | None:
    if rows is None:
        return None
    views: list[OrderView] = []
    for row in rows:
        views.append(
            OrderView(
                client_order_id=str(row.get("client_order_id") or row.get("tag") or ""),
                broker_order_id=None if not row.get("broker_order_id") else str(row.get("broker_order_id")),
                state=str(row.get("state") or row.get("status") or "UNKNOWN"),
                quantity=int(row.get("quantity") or 0),
                filled_quantity=int(row.get("filled_quantity") or row.get("filled_qty") or 0),
                unresolved=bool(row.get("unresolved")),
            )
        )
    return views


def _as_fill_views(rows: Iterable[Mapping[str, Any]] | None) -> list[FillView]:
    views: list[FillView] = []
    for row in rows or ():
        views.append(
            FillView(
                fill_id=str(row.get("fill_id") or row.get("trade_id") or ""),
                client_order_id=str(row.get("client_order_id") or row.get("tag") or ""),
                quantity=int(row.get("quantity") or 0),
            )
        )
    return views


def _as_position_views(rows: Iterable[Mapping[str, Any]] | None) -> list[PositionView] | None:
    if rows is None:
        return None
    views: list[PositionView] = []
    for row in rows:
        key = str(row.get("key") or row.get("tradingsymbol") or "")
        views.append(PositionView(key=key, quantity=int(row.get("quantity") or row.get("net_qty") or 0)))
    return views


def reconcile_m11(
    *,
    now: datetime,
    provenance: str,
    oms_orders: Iterable[Mapping[str, Any]],
    broker_orders: Iterable[Mapping[str, Any]] | None,
    broker_trades: Iterable[Mapping[str, Any]] | None,
    oms_positions: Iterable[Mapping[str, Any]],
    broker_positions: Iterable[Mapping[str, Any]] | None,
    account_fresh: bool,
    account_available: bool,
    observation_stale: bool = False,
    margins: Mapping[str, Any] | None = None,
    genuine_broker_data: bool = False,
) -> dict[str, Any]:
    require_aware(now, "now")
    if genuine_broker_data and provenance != PROVENANCE_GENUINE:
        provenance = PROVENANCE_GENUINE
    if not genuine_broker_data and provenance == PROVENANCE_GENUINE:
        provenance = PROVENANCE_SYNTHETIC
    result: ReconciliationResult = reconcile_execution(
        now=now,
        provenance=provenance,
        internal_orders=_as_order_views(oms_orders) or [],
        broker_orders=_as_order_views(broker_orders),
        fills=_as_fill_views(broker_trades),
        internal_positions=_as_position_views(oms_positions) or [],
        broker_positions=_as_position_views(broker_positions),
        account_fresh=account_fresh and not observation_stale,
        account_available=account_available,
    )
    extra: list[str] = list(result.discrepancies)
    order_ids = [str(row.get("broker_order_id")) for row in (broker_orders or ()) if row.get("broker_order_id")]
    if len(order_ids) != len(set(order_ids)):
        extra.append("duplicate_broker_order_records")
    trade_ids = [str(row.get("trade_id") or row.get("fill_id")) for row in (broker_trades or ()) if row.get("trade_id") or row.get("fill_id")]
    if len(trade_ids) != len(set(trade_ids)):
        extra.append("duplicate_trade_records")
    for row in broker_orders or ():
        status = str(row.get("status") or row.get("state") or "")
        if status in {"UNKNOWN", ""}:
            extra.append(f"unknown_broker_state:{row.get('broker_order_id')}")
        filled = int(row.get("filled_quantity") or row.get("filled_qty") or 0)
        qty = int(row.get("quantity") or 0)
        if filled and filled < qty and status in {"COMPLETE", "FILLED"}:
            extra.append(f"partial_fill_discrepancy:{row.get('broker_order_id')}")
    if observation_stale and "stale_account_evidence" not in extra:
        extra.append("stale_observations")
    if margins is None:
        extra.append("margin_observation_unavailable")
    elif margins.get("available") is False:
        extra.append("margin_observation_unavailable")
    outcome = result.outcome
    if extra and outcome == CLEAN:
        outcome = DISCREPANCY
    if observation_stale:
        outcome = STALE
    if result.outcome == UNKNOWN:
        outcome = UNKNOWN
    if result.outcome == RECONCILIATION_REQUIRED:
        outcome = RECONCILIATION_REQUIRED
    unresolved = outcome in {DISCREPANCY, UNKNOWN, STALE, RECONCILIATION_REQUIRED}
    return {
        "outcome": outcome,
        "observed_at": now.isoformat(),
        "provenance": provenance,
        "genuine_broker_data": bool(genuine_broker_data),
        "synthetic": provenance == PROVENANCE_SYNTHETIC,
        "discrepancies": extra,
        "unresolved": unresolved,
        "further_execution_blocked": unresolved,
        "broker_state_mutated": False,
        "silently_overwritten": False,
        "detail": result.detail if outcome == result.outcome else "discrepancies_recorded_not_overwritten",
        "audit": {
            "oms_order_count": len(list(oms_orders)),
            "broker_order_count": None if broker_orders is None else len(list(broker_orders)),
            "trade_count": None if broker_trades is None else len(list(broker_trades)),
            "margins_present": margins is not None,
        },
    }
