"""Order-tagging and algo order-type readiness.

Software can represent Kite `tag` and `algo_id` as distinct fields. An exchange
algo ID is never fabricated. MARKET, SL-M and IOC remain refused on the M9/M10
path. API support is not treated as algo permission.
"""

from __future__ import annotations

from typing import Any

from src.compliance.algo_id import ALGO_MODE_UNVERIFIED, AlgoIdentificationError, OrderIdentification
from src.execution.m9.contracts import (
    M9_PERMITTED_ORDER_TYPES,
    M9_RESTRICTED_ORDER_TYPES,
    M9_RESTRICTED_VALIDITIES,
)
from src.execution.oms.model import broker_tag_for, validate_broker_tag


def assess_tagging_readiness(*, client_order_id: str = "m10d-synthetic-intent") -> dict[str, Any]:
    tag = broker_tag_for(client_order_id)
    validate_broker_tag(tag)
    unverified = OrderIdentification(
        registration_mode=ALGO_MODE_UNVERIFIED,
        broker_order_tag=tag[:8],
        strategy_version_id="qorvex-m10d",
        decision_id="m10d-decision",
        correlation_id="m10d-correlation",
    )
    algo_fail_closed = False
    try:
        unverified.effective_algo_id()
    except AlgoIdentificationError:
        algo_fail_closed = True
    return {
        "broker_tag_representable": True,
        "broker_tag_is_not_algo_id": True,
        "sample_tag_length": len(tag),
        "algo_id_fabricated": False,
        "algo_id_mode": ALGO_MODE_UNVERIFIED,
        "unverified_algo_id_fails_closed": algo_fail_closed,
        "kite_fields": ["tag", "algo_id"],
        "permitted_order_types": sorted(M9_PERMITTED_ORDER_TYPES),
        "restricted_order_types": sorted(M9_RESTRICTED_ORDER_TYPES),
        "restricted_validities": sorted(M9_RESTRICTED_VALIDITIES),
        "market_orders_permitted": False,
        "ioc_orders_permitted": False,
        "sl_m_orders_permitted": False,
        "api_support_is_not_algo_permission": True,
        "live_test_orders_sent": False,
        "classification": "SOFTWARE_IMPLEMENTED_NOT_BROKER_CONFIRMED",
        "ready": False,
    }


def refuse_unverified_order_type(order_type: str, validity: str = "DAY") -> dict[str, Any]:
    order = str(order_type or "").upper()
    valid = str(validity or "").upper()
    allowed = order in M9_PERMITTED_ORDER_TYPES and valid not in M9_RESTRICTED_VALIDITIES
    if order in M9_RESTRICTED_ORDER_TYPES or valid in M9_RESTRICTED_VALIDITIES or not allowed:
        return {
            "allowed": False,
            "order_type": order,
            "validity": valid,
            "reason": "unsupported_or_unverified_algo_order_type",
        }
    return {"allowed": True, "order_type": order, "validity": valid, "reason": "permitted_pending_execution_authorization"}
