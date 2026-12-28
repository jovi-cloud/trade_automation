"""Read-only broker vs internal account reconciliation (M7).

Compares genuine or labelled account snapshots with QORVEX internal records.
Never places, modifies, or cancels orders. Discrepancies are explained; they
are never repaired through broker mutation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

RECON_CLEAN = "CLEAN"
RECON_DISCREPANCY = "DISCREPANCY"
RECON_INCOMPLETE = "INCOMPLETE"
RECON_UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True)
class AccountDiscrepancy:
    code: str
    explanation: str
    instrument: str = ""
    broker_value: str = ""
    internal_value: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "code": self.code,
            "explanation": self.explanation,
            "instrument": self.instrument,
            "broker_value": self.broker_value,
            "internal_value": self.internal_value,
        }


@dataclass(frozen=True)
class AccountReconciliationReport:
    status: str
    positions_verified: bool
    orders_reconciled: bool
    discrepancies: tuple[AccountDiscrepancy, ...]
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "positions_verified": self.positions_verified,
            "orders_reconciled": self.orders_reconciled,
            "discrepancies": [item.to_dict() for item in self.discrepancies],
            "detail": self.detail,
        }


def _qty(row: Mapping[str, Any]) -> int:
    try:
        return int(row.get("quantity") or 0)
    except (TypeError, ValueError):
        return 0


def _symbol(row: Mapping[str, Any]) -> str:
    exchange = str(row.get("exchange") or "").strip().upper()
    symbol = str(row.get("tradingsymbol") or row.get("symbol") or "").strip().upper()
    if exchange and symbol:
        return f"{exchange}:{symbol}"
    return symbol or "UNKNOWN"


def _order_id(row: Mapping[str, Any]) -> str:
    return str(row.get("order_id") or row.get("broker_order_id") or row.get("client_order_id") or "").strip()


def reconcile_account_records(
    *,
    broker_positions: Iterable[Mapping[str, Any]] | None,
    broker_orders: Iterable[Mapping[str, Any]] | None,
    internal_positions: Iterable[Mapping[str, Any]] | None = None,
    internal_orders: Iterable[Mapping[str, Any]] | None = None,
    snapshot_complete: bool = True,
) -> AccountReconciliationReport:
    """Compare broker evidence with internal records. Empty internal books are valid."""
    if not snapshot_complete or broker_positions is None or broker_orders is None:
        issue = AccountDiscrepancy(
            code="INCOMPLETE_SNAPSHOT",
            explanation="Broker positions or open orders were missing, so reconciliation cannot confirm a match.",
        )
        return AccountReconciliationReport(
            status=RECON_INCOMPLETE,
            positions_verified=False,
            orders_reconciled=False,
            discrepancies=(issue,),
            detail="incomplete_snapshot",
        )

    discrepancies: list[AccountDiscrepancy] = []
    broker_pos = {_symbol(row): _qty(row) for row in broker_positions if _qty(row) != 0}
    internal_pos = {_symbol(row): _qty(row) for row in (internal_positions or ()) if _qty(row) != 0}

    for key, qty in sorted(broker_pos.items()):
        if key not in internal_pos:
            discrepancies.append(
                AccountDiscrepancy(
                    code="EXTERNAL_POSITION",
                    explanation=f"Broker holds {key} quantity {qty} with no matching QORVEX internal record.",
                    instrument=key,
                    broker_value=str(qty),
                    internal_value="MISSING",
                )
            )
        elif internal_pos[key] != qty:
            discrepancies.append(
                AccountDiscrepancy(
                    code="QUANTITY_MISMATCH",
                    explanation=f"{key} quantity differs between broker ({qty}) and internal ({internal_pos[key]}).",
                    instrument=key,
                    broker_value=str(qty),
                    internal_value=str(internal_pos[key]),
                )
            )
    for key, qty in sorted(internal_pos.items()):
        if key not in broker_pos:
            discrepancies.append(
                AccountDiscrepancy(
                    code="MISSING_BROKER_POSITION",
                    explanation=f"QORVEX internal record {key} quantity {qty} is absent from the broker snapshot.",
                    instrument=key,
                    broker_value="MISSING",
                    internal_value=str(qty),
                )
            )

    broker_ord = {_order_id(row): row for row in broker_orders if _order_id(row)}
    internal_ord = {_order_id(row): row for row in (internal_orders or ()) if _order_id(row)}
    unnamed_broker = [row for row in broker_orders if not _order_id(row)]
    if unnamed_broker:
        discrepancies.append(
            AccountDiscrepancy(
                code="INCOMPLETE_SNAPSHOT",
                explanation="One or more broker open orders lacked an order identity.",
            )
        )
    for oid, row in sorted(broker_ord.items()):
        if oid not in internal_ord:
            discrepancies.append(
                AccountDiscrepancy(
                    code="UNMATCHED_BROKER_ORDER",
                    explanation=f"Broker open order {oid} ({_symbol(row)}) has no matching QORVEX internal order.",
                    instrument=_symbol(row),
                    broker_value=str(row.get("status") or "OPEN"),
                    internal_value="MISSING",
                )
            )
    for oid, row in sorted(internal_ord.items()):
        if oid not in broker_ord:
            discrepancies.append(
                AccountDiscrepancy(
                    code="UNMATCHED_INTERNAL_ORDER",
                    explanation=f"QORVEX internal order {oid} ({_symbol(row)}) is absent from broker open orders.",
                    instrument=_symbol(row),
                    broker_value="MISSING",
                    internal_value=str(row.get("status") or "OPEN"),
                )
            )

    if discrepancies:
        status = RECON_INCOMPLETE if any(d.code == "INCOMPLETE_SNAPSHOT" for d in discrepancies) else RECON_DISCREPANCY
        return AccountReconciliationReport(
            status=status,
            positions_verified=False,
            orders_reconciled=False,
            discrepancies=tuple(discrepancies),
            detail=discrepancies[0].code.lower(),
        )
    return AccountReconciliationReport(
        status=RECON_CLEAN,
        positions_verified=True,
        orders_reconciled=True,
        discrepancies=(),
        detail="broker_and_internal_records_match",
    )
