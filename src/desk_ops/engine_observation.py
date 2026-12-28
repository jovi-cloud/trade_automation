"""Engine-owned observational assembly for account, market, and readiness (M7+M8).

Read-only. Does not enable broker authentication, order mutation, or PAPER OMS.
Account and market observations are collected independently.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.desk_ops.historical_research_context import observe_historical_research_context
from src.desk_ops.live_market_quality import assess_live_market_quality
from src.desk_ops.market_session_state import classify_session_state
from src.desk_ops.nifty_intelligence import evaluate_live_nifty_intelligence
from src.desk_ops.ops_bars_reader import read_ops_completed_bars
from src.desk_ops.unified_observation import build_unified_observation
from src.execution.account_snapshot_service import AccountSnapshotService
from src.execution.execution_readiness import assess_execution_readiness
from src.execution.m9.readiness import build_m9_execution_view
from src.execution.m10.readiness import build_m10_readiness_view
from src.execution.m11.readiness import build_m11_execution_view
from src.execution.read_only_account_runtime import default_runtime_account_service
from src.market_data.session import IST


def default_account_service() -> AccountSnapshotService:
    """Production default: read-only account composition when the M7A gate is enabled.

    Isolated tests remain unwired. Desktop live authentication stays independently gated.
    """
    return default_runtime_account_service()


def _intel_payload(rep: Any) -> dict[str, Any]:
    return {
        "assessed_at": rep.assessed_at.isoformat(),
        "available": rep.available,
        "source": rep.source,
        "freshness_1m": rep.freshness_1m,
        "freshness_5m": rep.freshness_5m,
        "last_1m_at": rep.last_1m_at,
        "last_5m_at": rep.last_5m_at,
        "last_close": rep.last_close,
        "bias": rep.bias,
        "strength": rep.strength,
        "trend": rep.trend,
        "momentum": rep.momentum,
        "momentum_pct": rep.momentum_pct,
        "volatility_pct": rep.volatility_pct,
        "support": rep.support,
        "resistance": rep.resistance,
        "vwap": rep.vwap,
        "sentiment": rep.sentiment,
        "strategy_assessment": rep.strategy_assessment,
        "candidate_status": rep.candidate_status,
        "rejection_reason": rep.rejection_reason,
        "warnings": list(rep.warnings),
        "quality": rep.quality,
        "error": rep.error,
        "regime": getattr(rep, "regime", "UNAVAILABLE"),
        "regime_display": getattr(rep, "regime_display", "UNCLEAR"),
        "regime_confidence": getattr(rep, "regime_confidence", "NOT AVAILABLE"),
        "regime_evidence": getattr(rep, "regime_evidence", ""),
        "session_state": getattr(rep, "session_state", "UNKNOWN"),
        "sentiment_source": getattr(rep, "sentiment_source", "UNAVAILABLE"),
        "news_sentiment": getattr(rep, "news_sentiment", "UNAVAILABLE"),
        "market_derived_sentiment": getattr(rep, "market_derived_sentiment", "UNAVAILABLE"),
        "non_executable": True,
        "data_quality_status": getattr(rep, "data_quality_status", "UNVERIFIED"),
        "no_trade_reason": getattr(rep, "no_trade_reason", rep.rejection_reason),
        "bar_source": getattr(rep, "bar_source", ""),
        "historical_context": getattr(rep, "historical_context", "UNAVAILABLE"),
        "contradictory_evidence": getattr(rep, "contradictory_evidence", ""),
    }


def collect_engine_observation(
    *,
    account_service: AccountSnapshotService | None = None,
    now: datetime | None = None,
    journal_path: Any = None,
    record_history: bool = False,
) -> dict[str, Any]:
    stamp = now or datetime.now(timezone.utc)
    now_ist = stamp.astimezone(IST)
    service = account_service or default_account_service()

    account_obs = None
    account_error = None
    try:
        account_obs = service.observe(stamp)
    except Exception as exc:  # noqa: BLE001
        account_error = f"account_observation_failed:{type(exc).__name__}"

    market: dict[str, Any] = {
        "status": "UNAVAILABLE",
        "source": "UNAVAILABLE",
        "bar_source": "UNAVAILABLE",
        "freshness_1m": "UNAVAILABLE",
        "freshness_5m": "UNAVAILABLE",
        "session_state": "UNKNOWN",
    }
    quality_payload: dict[str, Any] = {"status": "UNAVAILABLE"}
    intel_payload: dict[str, Any] = {"available": False, "non_executable": True, "error": None}
    try:
        bars_1m = read_ops_completed_bars(timeframe="1m", limit=60, now=now_ist)
        bars_5m = read_ops_completed_bars(timeframe="5m", limit=60, now=now_ist)
        session_state = classify_session_state(
            now_ist,
            bars_available=bool(bars_5m.bars),
            freshness=bars_5m.freshness,
            feed_connected=False if (not bars_5m.bars and bars_5m.error) else None,
        )
        quality = assess_live_market_quality(
            bars_1m=bars_1m.bars,
            bars_5m=bars_5m.bars,
            source=bars_5m.source,
            bar_source=bars_5m.bar_source,
            now=now_ist,
            freshness_1m=bars_1m.freshness,
            freshness_5m=bars_5m.freshness,
        )
        quality_payload = quality.to_dict()
        market = {
            "status": bars_5m.freshness,
            "source": bars_5m.source,
            "bar_source": bars_5m.bar_source,
            "freshness_1m": bars_1m.freshness,
            "freshness_5m": bars_5m.freshness,
            "last_1m_at": None if bars_1m.last_bar_at is None else bars_1m.last_bar_at.isoformat(),
            "last_5m_at": None if bars_5m.last_bar_at is None else bars_5m.last_bar_at.isoformat(),
            "session_state": session_state,
            "error": bars_5m.error,
            "persistence": "TRANSIENT_KITE_MEMORY_UNPERSISTED",
        }
        account_reason = None if account_obs is None else account_obs.reason
        rep = evaluate_live_nifty_intelligence(
            bars_1m_result=bars_1m,
            bars_5m_result=bars_5m,
            journal_path=journal_path,
            now=now_ist,
            record_history=record_history,
            account_reason=account_reason,
        )
        intel_payload = _intel_payload(rep)
    except Exception as exc:  # noqa: BLE001
        market["error"] = f"market_observation_failed:{type(exc).__name__}"
        intel_payload = {
            "available": False,
            "non_executable": True,
            "error": f"intelligence_failed:{type(exc).__name__}",
            "candidate_status": "REJECTED",
        }

    account_snap = None
    account_reason = "broker_account_unavailable"
    if account_obs is not None:
        account_reason = account_obs.reason
        if (
            account_obs.current is not None
            and account_obs.genuine
            and account_obs.freshness == "FRESH"
            and account_obs.current.positions_verified
            and account_obs.current.orders_reconciled
        ):
            account_snap = account_obs.current
    elif account_error:
        account_reason = account_error

    market_ok = (
        market.get("freshness_5m") == "FRESH"
        and market.get("session_state") in {"MARKET_OPEN", "INTRADAY"}
        and quality_payload.get("status") == "OK"
        and quality_payload.get("provenance_ok") is True
    )
    market_reason = "ok" if market_ok else str(
        market.get("session_state")
        if market.get("session_state") not in {None, "UNKNOWN", "MARKET_OPEN", "INTRADAY"}
        else (market.get("freshness_5m") or "market_data_unverified")
    )
    if not market_ok and market_reason == "FRESH":
        market_reason = "market_data_unverified"

    readiness = assess_execution_readiness(
        now=stamp if stamp.tzinfo is not None else stamp.replace(tzinfo=timezone.utc),
        market_data_ok=market_ok,
        market_data_reason=market_reason if not market_ok else "ok",
        account=account_snap,
        account_reason=account_reason,
        funds_available=bool(account_snap is not None and account_snap.available_funds is not None),
        positions_reconciled=bool(account_snap is not None and account_snap.positions_verified),
        quote_fresh=market.get("freshness_1m") == "FRESH",
    )
    historical = observe_historical_research_context(allow_presence_check=True).to_dict()
    unified = build_unified_observation(
        now=stamp if stamp.tzinfo is not None else datetime.now(timezone.utc),
        account=account_obs,
        market=market,
        intelligence=intel_payload,
        quality=quality_payload,
        readiness=readiness,
        historical=historical,
    )
    account_public = None if account_obs is None else account_obs.to_public_dict()
    readiness_dict = readiness.to_dict()
    return {
        "account_observation": account_public,
        "account_error": account_error,
        "market_observation": market,
        "intelligence": intel_payload,
        "data_quality": quality_payload,
        "historical_research": historical,
        "execution_readiness": readiness_dict,
        "m9_execution": build_m9_execution_view(
            now=stamp if stamp.tzinfo is not None else datetime.now(timezone.utc),
            readiness=readiness_dict,
            account=account_public,
        ),
        "m10_readiness": build_m10_readiness_view(
            now=stamp if stamp.tzinfo is not None else datetime.now(timezone.utc),
            readiness=readiness_dict,
            account=account_public,
        ),
        "m11_execution": build_m11_execution_view(
            now=stamp if stamp.tzinfo is not None else datetime.now(timezone.utc),
            readiness=readiness_dict,
            account=account_public,
        ),
        "unified_health": unified,
    }
