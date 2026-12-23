"""Explicit operator checklist for future LIVE read-only validation (R1.7).

This module documents what a LIVE_MARKET_DATA / LIVE_BROKER_READ session would
involve. It does not initiate connections, start collectors, or read tokens.
"""

from __future__ import annotations

from typing import Any

CHECKLIST_ID = "R1.7-LIVE-READ-ONLY-VALIDATION"
REQUIRES_EXPLICIT_APPROVAL = True


def live_validation_checklist() -> dict[str, Any]:
    """Structured checklist. Safe to print — contains no secrets."""
    return {
        "checklist_id": CHECKLIST_ID,
        "requires_explicit_approval": REQUIRES_EXPLICIT_APPROVAL,
        "automatic_connection": False,
        "order_mutation": False,
        "real_execution_available_must_remain": False,
        "connection_to_be_initiated": [
            {
                "name": "kite_rest_read_only",
                "purpose": "orders(), trades(), positions(), order_history() via KiteBrokerReadClient",
                "not_called": ["place_order", "modify_order", "cancel_order"],
            },
            {
                "name": "optional_options_websocket",
                "purpose": "Existing OptionsLiveFeed / ticker connect if feed freshness required",
                "deferred_connect": True,
                "note": "Only if allow_explicit_feed_connect=True after approval",
            },
            {
                "name": "collector_process",
                "purpose": "Independent nifty collector supervisor must already be running",
                "desk_host_must_not": ["start collector", "stop collector", "kill PID"],
            },
        ],
        "authentication_mechanism": {
            "reuse": "Existing LocalTokenStore + load_kite_config / AuthenticatedKiteClientProvider",
            "second_token_store": False,
            "token_file_contents": "must_not_be_printed_or_logged",
            "offline_precheck": "session file path existence only",
        },
        "data_retrieved": [
            "Normalised broker orders / trades / positions (read-only)",
            "Underlying completed-bar freshness (from approved feed source)",
            "Options assessment / quote freshness (from approved feed source)",
            "Collector JSONL status + supervisor lock liveness",
        ],
        "databases": {
            "postgresql": "no schema changes; no production writes from this validation",
            "sqlite_ledger": "local BrokerOrderLedger may be read/updated only for verified reconciliation recoveries",
            "session_evidence_jsonl": "local append-only evidence file under operator-chosen path",
        },
        "records_that_may_be_written": [
            "Local session evidence JSONL (non-secret)",
            "Local broker order ledger reconciliation recoveries (UNCERTAIN→verified only)",
            "No broker order placement records",
        ],
        "how_to_stop": [
            "Call RealReadOnlyDeskHost.stop() / harness.end()",
            "Optional stop-file for process hosts",
            "KeyboardInterrupt on supervised loops",
            "Do not signal or terminate the collector supervisor",
        ],
        "must_remain_hidden": [
            "access_token",
            "api_secret",
            "api_key values",
            "request_token",
            "passwords",
            "broker account identifiers beyond non-secret operational counts",
            ".env contents",
            "DSN strings",
        ],
        "approval_gate": {
            "required_flags": [
                "allow_live_validation=True on ReadOnlyValidationHarness",
                "allow_production_kite_read=True only when broker read is in scope",
                "allow_explicit_feed_connect=True only when WS connect is in scope",
            ],
            "data_source_labels": ["LIVE_MARKET_DATA", "LIVE_BROKER_READ"],
            "do_not_auto_start": True,
        },
        "exact_approval_needed_before_live": [
            "Owner approval to open a LIVE_BROKER_READ session using the existing stored Kite session",
            "Owner approval to observe LIVE_MARKET_DATA feeds (and optional deferred ticker connect)",
            "Confirmation that the collector supervisor is already running under its own lock",
            "Confirmation that session evidence path is local and non-secret",
            "Confirmation that REAL_EXECUTION_AVAILABLE remains False",
        ],
    }


def format_live_validation_checklist() -> str:
    """Human-readable checklist text for operators."""
    data = live_validation_checklist()
    lines = [
        f"Checklist: {data['checklist_id']}",
        f"Requires explicit approval: {data['requires_explicit_approval']}",
        f"Automatic connection: {data['automatic_connection']}",
        f"Order mutation: {data['order_mutation']}",
        "",
        "Connections that would be initiated (only after approval):",
    ]
    for item in data["connection_to_be_initiated"]:
        lines.append(f"  - {item['name']}: {item['purpose']}")
    lines.extend(
        [
            "",
            "Authentication: reuse existing LocalTokenStore (no second store).",
            "Never print or log token file contents.",
            "",
            "Databases:",
            f"  - PostgreSQL: {data['databases']['postgresql']}",
            f"  - SQLite ledger: {data['databases']['sqlite_ledger']}",
            f"  - Evidence: {data['databases']['session_evidence_jsonl']}",
            "",
            "Stop: host.stop() / harness.end(); do not kill collector.",
            "",
            "Exact approval needed before live:",
        ]
    )
    for item in data["exact_approval_needed_before_live"]:
        lines.append(f"  - {item}")
    return "\n".join(lines)
