"""Daily authentication and session-policy readiness.

Read-only observation stays separate from execution authentication. This module
never reads tokens, never writes `.kite/`, and never enables live login.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED, READ_ONLY_ACCOUNT_ACCESS_ENABLED
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.m9.contracts import require_aware

IST = ZoneInfo("Asia/Kolkata")


def expected_session_expiry(created_at: datetime) -> datetime:
    """Kite sessions expire at 06:00 IST on the next calendar morning after creation."""
    local = created_at.astimezone(IST)
    expiry_day = local.date()
    candidate = datetime(expiry_day.year, expiry_day.month, expiry_day.day, 6, 0, tzinfo=IST)
    if local >= candidate:
        candidate = candidate + timedelta(days=1)
    return candidate


def assess_session_policy(
    *,
    now: datetime,
    account: dict[str, Any] | None = None,
    session_created_at: datetime | None = None,
    session_expires_at: datetime | None = None,
    authentication_provenance: str = "READ_ONLY_ACCOUNT_OBSERVATION",
) -> dict[str, Any]:
    require_aware(now, "now")
    account = account if isinstance(account, dict) else {}
    created = session_created_at
    expires = session_expires_at
    if created is not None:
        require_aware(created, "session_created_at")
        if expires is None:
            expires = expected_session_expiry(created)
    if expires is not None:
        require_aware(expires, "session_expires_at")

    age_seconds = None if created is None else max(0.0, (now - created).total_seconds())
    expired = False
    if expires is not None and now >= expires:
        expired = True
    freshness = str(account.get("freshness") or "")
    connection = str(account.get("connection_state") or "")
    if expired or freshness in {"STALE", "UNAVAILABLE"}:
        observation = "SESSION_EXPIRED_OR_UNAVAILABLE"
        valid = False
    elif connection == "CONNECTED" and freshness == "FRESH":
        observation = "READ_ONLY_SESSION_OBSERVED"
        valid = True
    else:
        observation = "SESSION_UNVERIFIED"
        valid = False

    created_day = None if created is None else created.astimezone(IST).date().isoformat()
    fresh_login_required = True
    if created is not None and created.astimezone(IST).date() == now.astimezone(IST).date() and valid:
        # A same-day read-only session may be observed; execution login remains unauthorized.
        fresh_login_required = True

    return {
        "as_of": now.isoformat(),
        "session_creation_date": created_day,
        "session_created_at": None if created is None else created.isoformat(),
        "session_expires_at": None if expires is None else expires.isoformat(),
        "session_age_seconds": age_seconds,
        "session_valid": valid and not expired,
        "session_expired": expired,
        "session_observation": observation,
        "fresh_login_required": fresh_login_required,
        "daily_logout_required": True,
        "authentication_provenance": authentication_provenance,
        "read_only_account_access_enabled": bool(READ_ONLY_ACCOUNT_ACCESS_ENABLED),
        "live_broker_auth_enabled": bool(LIVE_BROKER_AUTH_ENABLED),
        "execution_auth_enabled": bool(REAL_EXECUTION_AVAILABLE) and bool(order_mutation_enabled()),
        "read_only_state": observation,
        "execution_authentication_state": "DISABLED",
        "tokens_exposed": False,
        "session_manipulated": False,
        "detail": "read-only session observation is separate from execution authentication",
    }
