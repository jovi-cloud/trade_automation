"""Future execution-authentication lifecycle, separate from read-only access.

Documented Kite login, daily logout and session validity remain operator
procedures. This module never enables live execution authentication and never
returns tokens or unmasked account identifiers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED, READ_ONLY_ACCOUNT_ACCESS_ENABLED
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.m9.contracts import require_aware


@dataclass(frozen=True)
class ExecutionAuthLifecycle:
    read_only_account_access_enabled: bool
    live_broker_auth_enabled: bool
    execution_auth_enabled: bool
    session_observation: str
    daily_logout_required: bool
    fresh_login_required: bool
    tokens_exposed: bool
    account_observation_separate_from_execution: bool
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "read_only_account_access_enabled": self.read_only_account_access_enabled,
            "live_broker_auth_enabled": self.live_broker_auth_enabled,
            "execution_auth_enabled": self.execution_auth_enabled,
            "session_observation": self.session_observation,
            "daily_logout_required": self.daily_logout_required,
            "fresh_login_required": self.fresh_login_required,
            "tokens_exposed": self.tokens_exposed,
            "account_observation_separate_from_execution": self.account_observation_separate_from_execution,
            "detail": self.detail,
            "documented_login_flow": "Kite Connect request-token exchange; operator 2FA",
            "execution_authorization_from_login": False,
        }


def assess_execution_auth_lifecycle(
    *,
    now: datetime,
    account_connection_state: str | None = None,
    account_freshness: str | None = None,
    session_valid: bool | None = None,
) -> ExecutionAuthLifecycle:
    require_aware(now, "now")
    if session_valid is True or (
        str(account_connection_state or "") == "CONNECTED" and str(account_freshness or "") == "FRESH"
    ):
        observation = "READ_ONLY_SESSION_OBSERVED"
        detail = "read-only account observation is available; execution authentication remains disabled"
    elif session_valid is False or str(account_freshness or "") in {"STALE", "UNAVAILABLE"}:
        observation = "SESSION_EXPIRED_OR_UNAVAILABLE"
        detail = "session validity is missing or stale; fail closed"
    else:
        observation = "SESSION_UNVERIFIED"
        detail = "session validity is unverified; fail closed"

    return ExecutionAuthLifecycle(
        read_only_account_access_enabled=bool(READ_ONLY_ACCOUNT_ACCESS_ENABLED),
        live_broker_auth_enabled=bool(LIVE_BROKER_AUTH_ENABLED),
        execution_auth_enabled=bool(REAL_EXECUTION_AVAILABLE) and bool(order_mutation_enabled()),
        session_observation=observation,
        daily_logout_required=True,
        fresh_login_required=True,
        tokens_exposed=False,
        account_observation_separate_from_execution=True,
        detail=detail,
    )
