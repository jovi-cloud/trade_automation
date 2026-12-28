"""Zerodha static-IP whitelist preparation.

This module prepares a checklist only. It never submits an IP, never changes
network configuration and never records an unmasked address in public payloads.
"""

from __future__ import annotations

from typing import Any

from src.execution.m10.egress_monitor import inspect_static_ip_infrastructure


def prepare_whitelist_package(
    *,
    assessment: dict[str, Any] | None = None,
    proposed_primary_masked: str | None = None,
    proposed_secondary_masked: str | None = None,
) -> dict[str, Any]:
    report = assessment or inspect_static_ip_infrastructure()
    primary = proposed_primary_masked or report.get("observed_masked")
    ready_to_submit = False
    blockers = [
        "static_ip_not_verified",
        "isp_static_allocation_unconfirmed",
        "owner_purchase_authorization_absent",
        "owner_whitelist_submission_authorization_absent",
        "family_use_declaration_not_made",
    ]
    if report.get("verified"):
        blockers = [item for item in blockers if item != "static_ip_not_verified"]
    return {
        "submitted": False,
        "ready_to_submit": ready_to_submit,
        "proposed_primary_ip_masked": primary if report.get("configured") else None,
        "proposed_secondary_ip_masked": proposed_secondary_masked,
        "current_observed_masked": report.get("observed_masked"),
        "static_allocation_evidence": bool(report.get("isp_static_allocation_evidence")),
        "broker_requirements": {
            "static_ip_required_for_order_apis": True,
            "applies_to": ["place", "modify", "cancel"],
            "market_data_and_account_reads_unrestricted_by_ip": True,
            "primary_required": True,
            "secondary_optional": True,
            "max_whitelist_entries": 2,
            "ipv4_or_ipv6": True,
            "change_limit": "once_per_calendar_week",
            "family_sharing_requires_owner_declaration": True,
            "source": "https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/static-ip",
        },
        "change_control": [
            "Obtain dedicated static public IP from ISP or later owner-approved source",
            "Record masked address, allocation evidence and effective date",
            "Owner authorizes developer-console whitelist update",
            "Submit primary and optional secondary IP",
            "Wait for broker confirmation",
            "Re-observe egress and confirm whitelist match",
            "Any later address change requires a new owner-authorized update within the weekly limit",
        ],
        "post_submission_validation": [
            "Confirm developer-console whitelist shows the intended masked primary IP",
            "Confirm observed egress matches the registered primary or secondary slot",
            "Confirm order APIs remain disabled in QORVEX until a later execution authorization",
            "Record unexpected IP change as a containment event",
        ],
        "blockers": blockers,
        "owner_declaration_required": True,
        "detail": "Whitelist information is prepared only. Nothing was submitted to Zerodha.",
    }
