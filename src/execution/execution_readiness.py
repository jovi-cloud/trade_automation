"""Deterministic broker and execution readiness (M6).

Separates market-data, account-data, risk-profile, broker authentication, order-execution,
emergency-stop, and compliance readiness. Overall READY is refused while any critical
prerequisite is missing. Observational market analysis remains available when execution
readiness is false. A passing assessment never enables order mutation.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED
from src.execution.broker_account import SOURCE_KITE_READ_ONLY, BrokerAccountSnapshot
from src.execution.execution_safety import DEFAULT_MARGIN_MAX_AGE_SECONDS
from src.execution.gates import (
    REAL_EXECUTION_AVAILABLE,
    broker_cancel_all_enabled,
    order_mutation_enabled,
)

READY = "READY"
NOT_READY = "NOT_READY"
BLOCKED = "BLOCKED"
UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True)
class ReadinessPillar:
    name: str
    status: str
    reason: str
    critical: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "status": self.status, "reason": self.reason, "critical": self.critical}


@dataclass(frozen=True)
class ExecutionReadinessReport:
    as_of: datetime
    overall: str
    execution_ready: bool
    observational_analysis_available: bool
    pillars: tuple[ReadinessPillar, ...]
    ui_status: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.astimezone(timezone.utc).isoformat(),
            "overall": self.overall,
            "execution_ready": False,
            "observational_analysis_available": True,
            "pillars": [p.to_dict() for p in self.pillars],
            "ui_status": dict(self.ui_status),
            "real_execution_available": bool(REAL_EXECUTION_AVAILABLE),
            "order_mutation_enabled": bool(order_mutation_enabled()),
            "live_broker_auth_enabled": bool(LIVE_BROKER_AUTH_ENABLED),
            "broker_cancel_all_enabled": bool(broker_cancel_all_enabled()),
        }


def _pillar(name: str, ok: bool, reason: str, *, critical: bool = True, blocked: bool = False) -> ReadinessPillar:
    if ok:
        return ReadinessPillar(name, READY, "ok", critical)
    return ReadinessPillar(name, BLOCKED if blocked else NOT_READY, reason, critical)


def assess_execution_readiness(
    *,
    now: datetime,
    market_data_ok: bool = False,
    market_data_reason: str = "market_data_unverified",
    account: BrokerAccountSnapshot | None = None,
    account_reason: str = "broker_account_unavailable",
    risk_profile_ok: bool = False,
    risk_profile_reason: str = "risk_profile_unverified",
    broker_authenticated: bool = False,
    broker_auth_reason: str = "broker_authentication_unverified",
    emergency_stop_clear: bool = False,
    emergency_stop_reason: str = "emergency_stop_unverified",
    compliance_ok: bool = False,
    compliance_reason: str = "compliance_unverified",
    quote_fresh: bool = False,
    stop_fresh: bool = False,
    funds_available: bool = False,
    positions_reconciled: bool = False,
) -> ExecutionReadinessReport:
    if now.tzinfo is None:
        raise ValueError("naive_timestamp")

    account_ok = (
        account is not None
        and account.source == SOURCE_KITE_READ_ONLY
        and bool(account.account_id)
        and account.connection_status == "CONNECTED"
        and account.available_funds is not None
        and account.available_margin is not None
        and account.positions_verified
        and account.orders_reconciled
        and account.observed_at.tzinfo is not None
    )
    if account is not None and account.source != SOURCE_KITE_READ_ONLY:
        account_reason = "broker_account_not_genuine"
    elif account is None:
        account_reason = account_reason or "broker_account_unavailable"
    elif account.observed_at.tzinfo is None:
        account_ok = False
        account_reason = "broker_account_timestamp_naive"
    else:
        age = (now - account.observed_at.astimezone(now.tzinfo)).total_seconds()
        if age > DEFAULT_MARGIN_MAX_AGE_SECONDS:
            account_ok = False
            account_reason = "broker_account_stale"
        elif not account.positions_verified or not account.orders_reconciled:
            account_ok = False
            account_reason = "broker_account_unreconciled"

    execution_gates_open = bool(REAL_EXECUTION_AVAILABLE) and bool(order_mutation_enabled())
    order_reason = "order_execution_disabled" if not execution_gates_open else "ok"

    pillars = (
        _pillar("market_data", market_data_ok, market_data_reason),
        _pillar("account_data", account_ok, account_reason),
        _pillar("risk_profile", risk_profile_ok, risk_profile_reason),
        _pillar(
            "broker_authentication",
            bool(LIVE_BROKER_AUTH_ENABLED) and broker_authenticated,
            "live_broker_auth_disabled" if not LIVE_BROKER_AUTH_ENABLED else broker_auth_reason,
        ),
        _pillar("order_execution", execution_gates_open, order_reason, blocked=True),
        _pillar("emergency_stop", emergency_stop_clear, emergency_stop_reason),
        _pillar("compliance", compliance_ok, compliance_reason),
    )
    critical_missing = [p for p in pillars if p.critical and p.status != READY]
    overall = READY if not critical_missing else NOT_READY
    execution_ready = overall == READY and execution_gates_open
    ui = {
        "broker_connection": (
            account.connection_status if account is not None else UNAVAILABLE
        ),
        "account_data_freshness": READY if account_ok else (account_reason if account is None else "STALE_OR_UNVERIFIED"),
        "funds_and_margin": READY if funds_available and account_ok else "UNAVAILABLE",
        "position_reconciliation": READY if positions_reconciled and account_ok else "UNVERIFIED",
        "quote_freshness": READY if quote_fresh else NOT_READY,
        "stop_freshness": READY if stop_fresh else NOT_READY,
        "risk_profile_validity": READY if risk_profile_ok else NOT_READY,
        "execution_readiness": READY if execution_ready else NOT_READY,
        "emergency_stop": "CLEAR" if emergency_stop_clear else "ACTIVE_OR_UNVERIFIED",
        "observational_analysis": "AVAILABLE",
    }
    return ExecutionReadinessReport(
        as_of=now,
        overall=overall,
        execution_ready=execution_ready,
        observational_analysis_available=True,
        pillars=pillars,
        ui_status=ui,
    )


def default_offline_readiness(now: datetime | None = None) -> ExecutionReadinessReport:
    """Fail-closed production snapshot: live account and execution remain unverified/disabled."""
    stamp = now or datetime.now(timezone.utc)
    return assess_execution_readiness(now=stamp)
