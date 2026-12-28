"""Broker-side versus internal risk-control assessment.

Internal software controls are not treated as broker RMS evidence.
Documented broker rules are not treated as configured account limits.
"""

from __future__ import annotations

from typing import Any

DOCUMENTED = "DOCUMENTED_NOT_ACCOUNT_CONFIRMED"
UNVERIFIED = "REQUIRES_EXTERNAL_VERIFICATION"
INTERNAL = "INTERNAL_SOFTWARE_ONLY"


def broker_risk_assessment() -> dict[str, Any]:
    items = (
        {
            "control": "order_quantity_limits",
            "internal": "lot-multiple validation in OMS; max_open_positions 1",
            "broker_side": "broker quantity caps unverified",
            "evidence_class": UNVERIFIED,
            "documented": "exchange freeze quantities exist; account caps unconfirmed",
            "configured_on_account": False,
        },
        {
            "control": "order_value_limits",
            "internal": "internal exposure 10000 and fat-finger checks",
            "broker_side": "broker value caps unverified",
            "evidence_class": UNVERIFIED,
            "documented": "broker RMS remains authoritative",
            "configured_on_account": False,
        },
        {
            "control": "exposure",
            "internal": "internal max_exposure 10000 enforced",
            "broker_side": "broker RMS unverified",
            "evidence_class": UNVERIFIED,
            "documented": "SEBI/NSE require broker RMS on API orders",
            "configured_on_account": False,
        },
        {
            "control": "position_limits",
            "internal": "max_open_positions 1",
            "broker_side": "broker position limits unverified",
            "evidence_class": UNVERIFIED,
            "documented": "account position limits unconfirmed",
            "configured_on_account": False,
        },
        {
            "control": "daily_loss",
            "internal": "internal daily_loss_ceiling 400 enforced",
            "broker_side": "broker daily-loss control unverified",
            "evidence_class": UNVERIFIED,
            "documented": "broker loss controls unconfirmed for this account",
            "configured_on_account": False,
        },
        {
            "control": "rate_limits",
            "internal": "internal 5 OPS / 10 exchange ceiling / 400 per min / 5000 per day",
            "broker_side": "broker frequency confirmation pending",
            "evidence_class": DOCUMENTED,
            "documented": "Zerodha forum: 10 orders per second; 429 above that",
            "configured_on_account": False,
        },
        {
            "control": "rejection_behaviour",
            "internal": "local refusal before network while execution disabled",
            "broker_side": "live broker rejection behaviour unverified",
            "evidence_class": UNVERIFIED,
            "documented": "unregistered IP and missing market protection are documented rejection causes",
            "configured_on_account": False,
        },
        {
            "control": "emergency_controls",
            "internal": "local admission block; live cancel-all disabled",
            "broker_side": "broker-side kill-switch unverified",
            "evidence_class": UNVERIFIED,
            "documented": "local stop is not broker-cancel proof",
            "configured_on_account": False,
        },
        {
            "control": "allowed_instruments",
            "internal": "NFO identity required on M9 path",
            "broker_side": "NFO segment confirmation pending",
            "evidence_class": UNVERIFIED,
            "documented": "NFO enablement is an account setting",
            "configured_on_account": False,
        },
        {
            "control": "allowed_order_types",
            "internal": "LIMIT and SL DAY only on M10 path",
            "broker_side": "broker algo order-type confirmation pending",
            "evidence_class": UNVERIFIED,
            "documented": "MARKET/SL-M require market protection; MCX IOC unsupported in algo segment",
            "configured_on_account": False,
        },
    )
    return {
        "internal_controls_replace_broker_rms": False,
        "broker_rms_verified": False,
        "internal_class": INTERNAL,
        "items": [
            {
                **item,
                "classification": UNVERIFIED,
            }
            for item in items
        ],
    }
