"""Engine-owned M9 execution readiness view for health and desktop display.

This view never enables execution. Missing evidence fails closed.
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
from src.execution.m9.compliance import matrix_payload
from src.execution.m9.disabled_zerodha_adapter import (
    KITE_CANCEL_ORDER,
    KITE_MODIFY_ORDER,
    KITE_PLACE_ORDER,
)
from src.execution.m9.pretrade_gate import REQUIRED_EVIDENCE


def build_m9_execution_view(
    *,
    now: datetime | None = None,
    readiness: dict[str, Any] | None = None,
    account: dict[str, Any] | None = None,
) -> dict[str, Any]:
    stamp = now or datetime.now(timezone.utc)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    readiness = readiness if isinstance(readiness, dict) else {}
    account = account if isinstance(account, dict) else {}
    blockers: list[str] = [
        "REAL_EXECUTION_AVAILABLE=False",
        "order_mutation_enabled=False",
        "LIVE_BROKER_AUTH_ENABLED=False",
        "broker_cancel_all_enabled=False",
        "disabled_zerodha_adapter",
        "static_ip_not_configured",
        "runtime_risk_unconfirmed",
        "compliance_not_ready",
    ]
    ui = readiness.get("ui_status") if isinstance(readiness.get("ui_status"), dict) else {}
    if str(ui.get("quote_freshness") or "") != "READY":
        blockers.append("quote_freshness_not_ready")
    if account.get("genuine") is not True:
        blockers.append("genuine_account_unverified")
    elif str(account.get("freshness") or "") != "FRESH":
        blockers.append("account_stale_or_unavailable")

    return {
        "as_of": stamp.astimezone(timezone.utc).isoformat(),
        "execution_disabled": True,
        "execution_ready": False,
        "real_execution_available": bool(REAL_EXECUTION_AVAILABLE),
        "order_mutation_enabled": bool(order_mutation_enabled()),
        "live_broker_auth_enabled": bool(LIVE_BROKER_AUTH_ENABLED),
        "broker_cancel_all_enabled": bool(broker_cancel_all_enabled()),
        "read_only_account_access_enabled": bool(READ_ONLY_ACCOUNT_ACCESS_ENABLED),
        "adapter": "DISABLED_ZERODHA",
        "adapter_mutation_routes": [KITE_PLACE_ORDER, KITE_MODIFY_ORDER, KITE_CANCEL_ORDER],
        "network_mutation_transmitted": False,
        "lifecycle_separation": {
            "strategy_signal": "NON_EXECUTABLE",
            "trade_candidate": "EVALUATION_ONLY",
            "risk_approval": "REQUIRED_NOT_SUFFICIENT",
            "execution_intent": "NOT_AN_ORDER",
            "broker_order": "DISABLED",
            "acknowledgement_is_not_fill": True,
        },
        "pretrade_required_evidence": list(REQUIRED_EVIDENCE),
        "blockers": blockers,
        "emergency_stop": {
            "local_flag_is_not_broker_cancel_proof": True,
            "live_cancel_all": "DISABLED",
            "status": str(ui.get("emergency_stop") or "ACTIVE_OR_UNVERIFIED"),
        },
        "compliance": matrix_payload(),
        "simulated_evidence_policy": "SYNTHETIC_ONLY",
        "overall_readiness": str(readiness.get("overall") or "NOT_READY"),
        "observational_analysis_available": True,
    }
