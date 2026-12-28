"""M10B recovery and incident procedures.

Each procedure specifies detection, containment, safe state, evidence,
recovery, verification and owner-authorization requirements.
"""

from __future__ import annotations

from typing import Any

PROCEDURES: tuple[dict[str, Any], ...] = (
    {
        "id": "expired_broker_session",
        "detection": "account freshness STALE or session status EXPIRED_OR_MISSING",
        "immediate_containment": "block new admission; keep execution disabled",
        "safe_operating_state": "READ_ONLY_UNAVAILABLE; no mutation",
        "evidence_collection": "masked account observation and session status without tokens",
        "recovery_steps": "operator completes documented Kite 2FA login",
        "verification": "read-only account snapshot returns CONNECTED/FRESH",
        "owner_authorization_required": True,
    },
    {
        "id": "network_loss",
        "detection": "collector/engine health disconnect or quote age breach",
        "immediate_containment": "fail closed on stale quotes; do not retry mutation",
        "safe_operating_state": "execution disabled; observational state STALE",
        "evidence_collection": "health, feed and collector status timestamps",
        "recovery_steps": "restore network; wait for fresh collector evidence",
        "verification": "quote and underlying ages within approved limits",
        "owner_authorization_required": False,
    },
    {
        "id": "collector_failure",
        "detection": "collector process down or evidence age exceeded",
        "immediate_containment": "market data NOT_READY; no new entries",
        "safe_operating_state": "engine observational only",
        "evidence_collection": "supervisor and collector PIDs/status logs",
        "recovery_steps": "supervisor recovery only if already authorized; do not edit collector closure",
        "verification": "collector running and bars advancing in session",
        "owner_authorization_required": True,
    },
    {
        "id": "engine_crash",
        "detection": "/api/health unreachable or PID change unexpected",
        "immediate_containment": "UI shows ENG disconnected; execution remains disabled",
        "safe_operating_state": "no order path",
        "evidence_collection": "process list and endpoint file",
        "recovery_steps": "authorized engine restart using documented command",
        "verification": "health OK, account FRESH, execution switches false",
        "owner_authorization_required": True,
    },
    {
        "id": "ui_crash",
        "detection": "desktop window missing",
        "immediate_containment": "engine continues independently; no UI order path exists",
        "safe_operating_state": "engine IDLE or observational",
        "evidence_collection": "pythonw process identities",
        "recovery_steps": "authorized UI relaunch after engine health warm-up",
        "verification": "ENG CONNECTED and REAL EXEC DISABLED visible",
        "owner_authorization_required": True,
    },
    {
        "id": "database_outage",
        "detection": "database unavailable in monitoring",
        "immediate_containment": "fail closed for any path requiring durable audit",
        "safe_operating_state": "no new execution admission",
        "evidence_collection": "health database_state without DSN exposure",
        "recovery_steps": "restore database availability; no unapproved migration",
        "verification": "DB AVAILABLE and audit writable",
        "owner_authorization_required": True,
    },
    {
        "id": "unknown_order_outcome",
        "detection": "OMS UNCERTAIN / M9 UNKNOWN after timeout",
        "immediate_containment": "do not resubmit; block new entries",
        "safe_operating_state": "RECONCILIATION_REQUIRED",
        "evidence_collection": "OMS events, simulated or later authorized broker order/trade reads",
        "recovery_steps": "reconcile from broker evidence only",
        "verification": "order leaves UNKNOWN only with evidence",
        "owner_authorization_required": False,
    },
    {
        "id": "duplicate_order_suspicion",
        "detection": "duplicate client_order_id or duplicate broker order",
        "immediate_containment": "OMS returns DUPLICATE; no second submit",
        "safe_operating_state": "single working order identity",
        "evidence_collection": "client id, broker tag, event chain",
        "recovery_steps": "reconcile identities; never invent a replacement order",
        "verification": "one broker order per client id",
        "owner_authorization_required": False,
    },
    {
        "id": "partial_fill_discrepancy",
        "detection": "fill quantity or position mismatch",
        "immediate_containment": "record DISCREPANCY; do not overwrite",
        "safe_operating_state": "reconciliation blocked",
        "evidence_collection": "fill ids, remaining quantity, positions",
        "recovery_steps": "re-read trades and positions; apply only de-duplicated fills",
        "verification": "quantity conservation holds",
        "owner_authorization_required": False,
    },
    {
        "id": "broker_rejection",
        "detection": "OMS REJECTED with broker reason",
        "immediate_containment": "do not retry automatically",
        "safe_operating_state": "order terminal REJECTED",
        "evidence_collection": "rejection reason and audit event",
        "recovery_steps": "operator reviews; new intent required for any later attempt",
        "verification": "no working order remains for that client id",
        "owner_authorization_required": False,
    },
    {
        "id": "emergency_stop_activation",
        "detection": "local emergency-stop flag active",
        "immediate_containment": "block admission and mutation",
        "safe_operating_state": "local stop active; live cancel-all still disabled",
        "evidence_collection": "estop audit and outstanding order list",
        "recovery_steps": "human recovery with recorded approval; broker cancel only if later authorized",
        "verification": "local flag is not treated as broker-cancel proof",
        "owner_authorization_required": True,
    },
    {
        "id": "unexpected_egress_ip_change",
        "detection": "observed public egress differs from the last recorded or configured address",
        "immediate_containment": "fail closed on static-IP readiness; keep order APIs disabled",
        "safe_operating_state": "execution disabled; static IP NOT_READY",
        "evidence_collection": "masked previous and current egress, DHCP state, whitelist status",
        "recovery_steps": "owner investigates ISP allocation; whitelist change only with later authorization",
        "verification": "static allocation evidence and broker whitelist match are both present",
        "owner_authorization_required": True,
    },
    {
        "id": "account_position_discrepancy",
        "detection": "account reconciliation DISCREPANCY",
        "immediate_containment": "block new entries",
        "safe_operating_state": "RECONCILIATION_REQUIRED",
        "evidence_collection": "internal vs broker positions and orders",
        "recovery_steps": "investigate; never silently overwrite",
        "verification": "CLEAN only when records match",
        "owner_authorization_required": False,
    },
)


def recovery_procedures() -> tuple[dict[str, Any], ...]:
    return PROCEDURES


def procedure_ids() -> tuple[str, ...]:
    return tuple(item["id"] for item in PROCEDURES)
