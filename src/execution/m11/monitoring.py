"""M11F position, order and readiness monitoring.

Genuine broker figures are shown only when the observation is marked genuine.
Synthetic values stay labelled. Missing evidence remains UNAVAILABLE.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.m9.contracts import require_aware


_FIGURE_ALIASES = {
    "realized_pnl": ("realized_pnl", "realised_pnl"),
    "unrealized_pnl": ("unrealized_pnl", "unrealised_pnl"),
    "available_margin": ("available_margin", "available_margins"),
}


def _figure(account: Mapping[str, Any], key: str, *, genuine: bool) -> Any:
    if not genuine:
        return "UNAVAILABLE"
    figures = account.get("figures") if isinstance(account.get("figures"), dict) else {}
    for candidate in _FIGURE_ALIASES.get(key, (key,)):
        value = account.get(candidate)
        if value in (None, ""):
            value = figures.get(candidate)
        if value not in (None, ""):
            return value
    return "UNAVAILABLE"


def build_monitoring_snapshot(
    *,
    now: datetime,
    account: Mapping[str, Any] | None = None,
    orders: list[Mapping[str, Any]] | None = None,
    trades: list[Mapping[str, Any]] | None = None,
    positions: list[Mapping[str, Any]] | None = None,
    reconciliation: Mapping[str, Any] | None = None,
    static_ip: Mapping[str, Any] | None = None,
    auth: Mapping[str, Any] | None = None,
    emergency_stop_active: bool | None = None,
    synthetic: bool = False,
    order_book_scope: str = "FULL",
) -> dict[str, Any]:
    require_aware(now, "now")
    account = dict(account or {})
    genuine = account.get("genuine") is True and not synthetic
    provenance = "GENUINE" if genuine else ("SYNTHETIC" if synthetic else "UNAVAILABLE")
    orders_supplied = orders is not None
    trades_supplied = trades is not None
    positions_supplied = positions is not None
    order_rows = list(orders or [])
    trade_rows = list(trades or [])
    position_rows = list(positions or [])
    open_only = str(order_book_scope or "FULL").upper() == "OPEN_ONLY"

    def _count(status_set: set[str], *, requires_full_book: bool = False) -> int | str:
        if (not genuine and not synthetic) or (genuine and not orders_supplied and not synthetic):
            return "UNAVAILABLE"
        if genuine and open_only and requires_full_book and not synthetic:
            return "UNAVAILABLE"
        return sum(1 for row in order_rows if str(row.get("status") or row.get("state") or "").upper() in status_set)

    recon = dict(reconciliation or {})
    ip = dict(static_ip or {})
    auth_state = dict(auth or {})
    return {
        "as_of": now.isoformat(),
        "provenance": provenance,
        "genuine": genuine,
        "synthetic": bool(synthetic),
        "broker_connection": account.get("connection_state") or "UNAVAILABLE",
        "account_freshness": account.get("freshness") or "UNAVAILABLE",
        "available_funds": _figure(account, "available_funds", genuine=genuine or synthetic),
        "available_margins": _figure(account, "available_margin", genuine=genuine or synthetic),
        "open_orders": _count({"OPEN", "ACKED", "TRIGGER PENDING", "PARTIAL", "PARTIALLY_FILLED"}),
        "completed_orders": _count({"COMPLETE", "FILLED"}, requires_full_book=True),
        "rejected_orders": _count({"REJECTED"}, requires_full_book=True),
        "partial_fills": _count({"PARTIAL", "PARTIALLY_FILLED"}, requires_full_book=True),
        "positions": "UNAVAILABLE"
        if (not (genuine or synthetic)) or (genuine and not positions_supplied and not synthetic)
        else len(position_rows),
        "average_execution_price": "UNAVAILABLE"
        if (not (genuine or synthetic)) or (genuine and not trades_supplied and not synthetic)
        else (trade_rows[0].get("average_price") if trade_rows else "UNAVAILABLE"),
        "realized_pnl": _figure(account, "realized_pnl", genuine=genuine or synthetic),
        "unrealized_pnl": _figure(account, "unrealized_pnl", genuine=genuine or synthetic),
        "session_expiry": auth_state.get("execution_auth_state") or account.get("session_status") or "UNAVAILABLE",
        "reconciliation_status": recon.get("outcome") or "UNVERIFIED",
        "static_ip_readiness": ip.get("state") or ip.get("ui_state") or "NOT_CONFIGURED",
        "execution_readiness": "NOT_READY",
        "emergency_stop": "ACTIVE" if emergency_stop_active else ("CLEAR" if emergency_stop_active is False else "UNVERIFIED"),
        "execution_disabled": True,
        "real_execution_available": bool(REAL_EXECUTION_AVAILABLE),
        "order_mutation_enabled": bool(order_mutation_enabled()),
        "fabricated_live_values": False,
        "orders": order_rows if (genuine or synthetic) else [],
        "trades": trade_rows if (genuine or synthetic) else [],
        "position_rows": position_rows if (genuine or synthetic) else [],
    }
