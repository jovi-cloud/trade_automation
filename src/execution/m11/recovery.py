"""M11H recovery after interruption.

Execution workflows never resume without validated state and reconciliation.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping

from src.execution.m9.contracts import require_aware
from src.execution.m10.recovery import recovery_procedures

SCENARIOS = (
    "internet_disconnection",
    "broker_api_outage",
    "session_expiry",
    "engine_crash",
    "ui_crash",
    "database_outage",
    "unknown_order_outcome",
    "duplicate_events",
    "partial_fill_discrepancy",
    "position_mismatch",
    "emergency_stop_activation",
)


def evaluate_recovery(
    *,
    now: datetime,
    scenario: str,
    reconciliation_outcome: str,
    emergency_stop_active: bool,
    state_validated: bool,
    owner_authorized_reset: bool = False,
) -> dict[str, Any]:
    require_aware(now, "now")
    if scenario not in SCENARIOS:
        return {
            "scenario": scenario,
            "resume_allowed": False,
            "reason": "unknown_recovery_scenario",
            "reconciliation_required": True,
        }
    recon_clean = str(reconciliation_outcome or "").upper() == "CLEAN"
    resume = bool(state_validated and recon_clean and not emergency_stop_active)
    if emergency_stop_active and not owner_authorized_reset:
        resume = False
    if not recon_clean:
        resume = False
    return {
        "as_of": now.isoformat(),
        "scenario": scenario,
        "state_validated": bool(state_validated),
        "reconciliation_outcome": reconciliation_outcome,
        "reconciliation_required": not recon_clean,
        "emergency_stop_active": bool(emergency_stop_active),
        "owner_authorized_reset": bool(owner_authorized_reset),
        "resume_allowed": resume,
        "execution_enabled_by_recovery": False,
        "procedures": [item["id"] for item in recovery_procedures()],
        "detail": "resume blocked until state and reconciliation are validated" if not resume else "state_validated",
    }


def recovery_register() -> tuple[dict[str, Any], ...]:
    rows = []
    for name in SCENARIOS:
        rows.append(
            {
                "id": name,
                "resume_requires_reconciliation": True,
                "resume_requires_validated_state": True,
                "live_mutation_during_recovery": False,
            }
        )
    return tuple(rows)
