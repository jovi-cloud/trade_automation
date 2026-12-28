"""Independent account and market observation assembly (M7+M8).

Account failure does not suppress market observation. Market failure does not
suppress account observation. Historical research is never used to relabel live
Kite bars.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.desk_ops.historical_research_context import observe_historical_research_context
from src.execution.account_snapshot_service import UNAVAILABLE, AccountObservation
from src.execution.execution_readiness import ExecutionReadinessReport


def _account_block(obs: AccountObservation | None) -> dict[str, Any]:
    if obs is None:
        return {
            "status": UNAVAILABLE,
            "freshness": UNAVAILABLE,
            "reason": "broker_account_unavailable",
            "genuine": False,
            "independent": True,
        }
    public = obs.to_public_dict()
    public["status"] = "AVAILABLE" if obs.current is not None and obs.freshness == "FRESH" else UNAVAILABLE
    public["independent"] = True
    return public


def _market_block(market: dict[str, Any] | None) -> dict[str, Any]:
    payload = dict(market or {})
    payload.setdefault("status", UNAVAILABLE if not payload else payload.get("freshness_5m") or UNAVAILABLE)
    payload.setdefault("provenance", payload.get("source") or UNAVAILABLE)
    payload["independent"] = True
    return payload


def build_unified_observation(
    *,
    now: datetime | None = None,
    account: AccountObservation | None = None,
    market: dict[str, Any] | None = None,
    intelligence: dict[str, Any] | None = None,
    quality: dict[str, Any] | None = None,
    readiness: ExecutionReadinessReport | dict[str, Any] | None = None,
    historical: dict[str, Any] | None = None,
) -> dict[str, Any]:
    stamp = now or datetime.now(timezone.utc)
    hist = historical if historical is not None else observe_historical_research_context().to_dict()
    ready = readiness.to_dict() if hasattr(readiness, "to_dict") else dict(readiness or {})
    account_block = _account_block(account)
    market_block = _market_block(market)
    intel = dict(intelligence or {})
    intel.setdefault("non_executable", True)
    intel["independent"] = True
    return {
        "as_of": stamp.astimezone(timezone.utc).isoformat(),
        "account": account_block,
        "market": market_block,
        "historical_research": hist,
        "data_quality": dict(quality or {"status": UNAVAILABLE}),
        "intelligence": intel,
        "readiness": ready,
        "fault_isolation": {
            "account_independent_of_market": True,
            "market_independent_of_account": True,
            "historical_not_relabelled_as_live": True,
        },
        "execution_ready": False,
        "observational_analysis_available": True,
    }
