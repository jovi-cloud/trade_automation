"""Owner decision register for M10D.

No legal declaration or personal commitment is made on the owner's behalf.
"""

from __future__ import annotations

from typing import Any

DECISIONS: tuple[dict[str, Any], ...] = (
    {
        "id": "personal_account_only",
        "decision": "Confirm personal-account-only / immediate-family operation",
        "recommendation": "Owner records the declaration only after reviewing the broker whitelist text",
        "if_unresolved": "API order access remains unauthorized; QORVEX will not declare eligibility",
        "authorization_required": True,
    },
    {
        "id": "daily_logout_policy",
        "decision": "Accept daily logout and fresh login as the operating procedure",
        "recommendation": "Keep daily renewal as a manual operator procedure",
        "if_unresolved": "Session policy remains an open compliance item",
        "authorization_required": True,
    },
    {
        "id": "market_ioc_policy",
        "decision": "Confirm MARKET, SL-M and IOC remain prohibited for this desk",
        "recommendation": "Keep LIMIT and SL DAY only",
        "if_unresolved": "Unverified order types stay refused",
        "authorization_required": True,
    },
    {
        "id": "ops_operating_target",
        "decision": "Confirm the desk operating target remains at or below 5 client OPS and never above 10 without registration",
        "recommendation": "Keep the 5 OPS client limiter",
        "if_unresolved": "OPS policy remains conservative and unconfirmed by the owner",
        "authorization_required": True,
    },
    {
        "id": "future_ops_above_10",
        "decision": "Decide whether any future strategy may exceed 10 OPS",
        "recommendation": "Do not seek above-10 OPS unless a later registered-algo programme is approved",
        "if_unresolved": "Above-10 operation stays refused",
        "authorization_required": True,
    },
    {
        "id": "static_ip_purchase",
        "decision": "Authorize any static-IP purchase, ISP change or network reconfiguration",
        "recommendation": "Obtain a dedicated public static IP from the current Airtel connection or a later owner-approved source; do not treat the current DHCP address as static",
        "if_unresolved": "Kite order APIs remain unavailable from an unregistered/dynamic address",
        "authorization_required": True,
    },
    {
        "id": "whitelist_submission",
        "decision": "Authorize Zerodha IP whitelist submission and the required family-use confirmation",
        "recommendation": "Submit only after static allocation evidence exists",
        "if_unresolved": "No IP is sent to Zerodha",
        "authorization_required": True,
    },
    {
        "id": "broker_registration_and_undertakings",
        "decision": "Authorize any broker or exchange registration, undertaking or declaration",
        "recommendation": "Make no filing until static IP, tagging and RMS evidence are complete",
        "if_unresolved": "No registration or undertaking is submitted",
        "authorization_required": True,
    },
)


def owner_decision_register() -> dict[str, Any]:
    return {
        "declarations_made_for_owner": False,
        "open_decisions": [dict(item) for item in DECISIONS],
        "open_count": len(DECISIONS),
    }
