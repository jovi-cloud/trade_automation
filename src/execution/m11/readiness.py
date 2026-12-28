"""Engine-owned M11 execution-infrastructure view.

Never enables execution. Missing evidence fails closed. Authentication success
cannot flip mutation gates.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED, READ_ONLY_ACCOUNT_ACCESS_ENABLED
from src.execution.gates import (
    REAL_EXECUTION_AVAILABLE,
    broker_cancel_all_enabled,
    order_mutation_enabled,
)
from src.execution.m10.readiness import build_m10_readiness_view
from src.execution.m11.adapter import ProductionZerodhaOrderAdapter
from src.execution.m11.auth import assess_execution_authentication
from src.execution.m11.emergency import observe_existing_emergency_stop_active
from src.execution.m11.monitoring import build_monitoring_snapshot
from src.execution.m11.reconciliation import reconcile_m11
from src.execution.m11.recovery import recovery_register
from src.execution.m11.risk_gate import APPROVED_PROFILE_ID, M11_REQUIRED_EVIDENCE, evaluate_m11_risk_gate
from src.execution.m11.static_ip import assess_m11_static_ip
from src.execution.m9.network_boundary import MutationNetworkSpy


def _account_rows(account: dict[str, Any], key: str) -> list[dict[str, Any]] | None:
    value = account.get(key)
    if not isinstance(value, list):
        return None
    return [dict(row) for row in value if isinstance(row, dict)]


def _reconciliation_view(
    *,
    now: datetime,
    account: dict[str, Any],
    orders: list[dict[str, Any]] | None,
    positions: list[dict[str, Any]] | None,
    trades: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    genuine = account.get("genuine") is True
    account_recon = account.get("reconciliation") if isinstance(account.get("reconciliation"), dict) else None
    if not genuine:
        outcome = "UNVERIFIED"
        if account_recon and account_recon.get("status"):
            outcome = str(account_recon.get("status") or "UNVERIFIED")
            if outcome in {"CLEAN", "RECONCILED"}:
                outcome = "UNVERIFIED"
        return {
            "outcome": outcome if outcome else "UNVERIFIED",
            "genuine_broker_data": False,
            "unresolved": True,
            "further_execution_blocked": True,
            "provenance": "UNAVAILABLE",
        }
    if trades is None:
        return {
            "outcome": "UNVERIFIED",
            "genuine_broker_data": True,
            "unresolved": True,
            "further_execution_blocked": True,
            "provenance": "GENUINE",
            "discrepancies": ["trade_book_unavailable"],
            "audit": {
                "broker_order_count": None if orders is None else len(orders),
                "trade_count": None,
                "broker_position_count": None if positions is None else len(positions),
            },
        }
    stale = str(account.get("freshness") or "") != "FRESH"
    recon = reconcile_m11(
        now=now,
        provenance="GENUINE",
        oms_orders=[],
        broker_orders=orders,
        broker_trades=trades,
        oms_positions=[],
        broker_positions=positions,
        account_fresh=not stale,
        account_available=True,
        observation_stale=stale,
        margins={"available": account.get("available_margin") not in (None, "")},
        genuine_broker_data=True,
    )
    if account_recon and account_recon.get("status") and recon.get("outcome") == "CLEAN":
        status = str(account_recon.get("status"))
        if status not in {"CLEAN", "RECONCILED"}:
            recon["outcome"] = status
            recon["unresolved"] = True
            recon["further_execution_blocked"] = True
    return recon


def build_m11_execution_view(
    *,
    now: datetime | None = None,
    readiness: dict[str, Any] | None = None,
    account: dict[str, Any] | None = None,
    emergency_stop_active: bool | None = None,
) -> dict[str, Any]:
    stamp = now or datetime.now(timezone.utc)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    readiness = readiness if isinstance(readiness, dict) else {}
    account = account if isinstance(account, dict) else {}
    m10 = build_m10_readiness_view(now=stamp, readiness=readiness, account=account)
    auth = assess_execution_authentication(now=stamp, read_only_account=account)
    static_ip = assess_m11_static_ip(
        now=stamp,
        config_path=None,
        addressing="UNVERIFIED",
        dhcp_enabled=True,
    )
    spy = MutationNetworkSpy()
    adapter = ProductionZerodhaOrderAdapter(spy)
    full_orders = _account_rows(account, "orders")
    open_orders = _account_rows(account, "open_orders")
    orders = full_orders if full_orders is not None else open_orders
    order_book_scope = "FULL" if full_orders is not None else "OPEN_ONLY"
    positions = _account_rows(account, "positions")
    trades = _account_rows(account, "trades")
    recon = _reconciliation_view(
        now=stamp,
        account=account,
        orders=orders,
        positions=positions,
        trades=trades,
    )
    if emergency_stop_active is None:
        emergency_stop_active = observe_existing_emergency_stop_active()
    monitoring = build_monitoring_snapshot(
        now=stamp,
        account=account,
        orders=orders,
        trades=trades,
        positions=positions,
        reconciliation=recon,
        static_ip=static_ip,
        auth=auth,
        emergency_stop_active=emergency_stop_active,
        synthetic=False,
        order_book_scope=order_book_scope,
    )
    ui = readiness.get("ui_status") if isinstance(readiness.get("ui_status"), dict) else {}
    recon_outcome = str(recon.get("outcome") or "UNVERIFIED")
    risk_flags = {
        "risk_profile_confirmed": False,
        "account_fresh": account.get("genuine") is True and account.get("freshness") == "FRESH",
        "market_data_fresh": str(ui.get("quote_freshness") or "") == "FRESH",
        "static_ip_verified": static_ip.get("verified") is True,
        "execution_auth_valid": auth.get("execution_auth_valid") is True,
        "compliance_complete": False,
        "broker_rms_verified": False,
        "order_type_supported": False,
        "exposure_within_limits": False,
        "daily_loss_ceiling_clear": False,
        "trade_count_within_limit": False,
        "reconciliation_resolved": recon_outcome in {"CLEAN", "RECONCILED"},
        "emergency_stop_clear": emergency_stop_active is False,
        "account_source": "KITE_READ_ONLY" if account.get("genuine") is True else "UNAVAILABLE",
    }
    risk_gate = evaluate_m11_risk_gate(
        now=stamp,
        flags=risk_flags,
        risk_profile_id=APPROVED_PROFILE_ID,
        provenance="UNAVAILABLE",
    )
    blockers = list(m10.get("blockers") or [])
    for extra in (
        "execution_auth_not_valid",
        "static_ip_not_verified",
        "whitelist_not_confirmed",
        "runtime_risk_not_confirmed",
        "compliance_incomplete",
        "broker_rms_unverified",
        "live_execution_disabled",
        "owner_activation_not_authorized",
    ):
        if extra not in blockers:
            blockers.append(extra)
    for reason in risk_gate.reasons:
        token = str(reason)
        if token not in blockers:
            blockers.append(token)
    return {
        "as_of": stamp.astimezone(timezone.utc).isoformat(),
        "execution_disabled": True,
        "execution_ready": False,
        "execution_infrastructure_implemented": True,
        "authentication_enables_execution": False,
        "real_execution_available": bool(REAL_EXECUTION_AVAILABLE),
        "order_mutation_enabled": bool(order_mutation_enabled()),
        "live_broker_auth_enabled": bool(LIVE_BROKER_AUTH_ENABLED),
        "broker_cancel_all_enabled": bool(broker_cancel_all_enabled()),
        "read_only_account_access_enabled": bool(READ_ONLY_ACCOUNT_ACCESS_ENABLED),
        "adapter": adapter.adapter_name,
        "adapter_contract": adapter.documented_contract(),
        "mutation_network_transmitted": spy.mutation_request_count > 0,
        "auth": auth,
        "static_ip": static_ip,
        "monitoring": monitoring,
        "reconciliation": recon,
        "risk_gate": {
            "allowed": bool(risk_gate.allowed),
            "reasons": list(risk_gate.reasons),
            "assessed_at": risk_gate.assessed_at.isoformat(),
            "provenance": risk_gate.provenance,
            "evidence": dict(risk_gate.evidence),
        },
        "risk_required_evidence": list(M11_REQUIRED_EVIDENCE),
        "recovery": list(recovery_register()),
        "states": {
            "execution_auth": auth.get("execution_auth_state"),
            "static_ip": static_ip.get("state"),
            "whitelist": "WHITELIST_PENDING" if static_ip.get("whitelist_pending") else static_ip.get("state"),
            "adapter": "MUTATION_DISABLED",
            "emergency_stop": monitoring.get("emergency_stop"),
            "reconciliation": monitoring.get("reconciliation_status"),
            "execution_readiness": "NOT_READY",
            "risk_gate": "REJECTED" if not risk_gate.allowed else "UNVERIFIED",
        },
        "blockers": blockers,
        "m10_readiness": {
            "execution_disabled": m10.get("execution_disabled"),
            "execution_ready": m10.get("execution_ready"),
        },
        "options_boundary": {
            "options_contracts_exposed": False,
            "option_chains_exposed": False,
            "greeks_exposed": False,
            "iv_exposed": False,
            "pcr_exposed": False,
            "option_prices_exposed": False,
            "executable_options_signals": False,
        },
    }
