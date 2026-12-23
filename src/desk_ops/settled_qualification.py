"""Settlement-aware qualification of the engine's decision, shared by the engine API and the desktop fallback.

The canonical re-evaluation runs the same deterministic engine functions (intelligence, risk evaluation,
decision classification) on the canonical candle versions. Nothing is journaled or persisted, no order
or paper session is created, and `executable` stays False.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from src.settlement.qualification import (
    CanonicalEvaluator,
    HistoricalEvidence,
    QualificationResult,
    provisional_plan,
    qualify_decision,
)

IST = ZoneInfo("Asia/Kolkata")
CANONICAL_SOURCE = "POSTGRES_NIFTY_OPS_CANONICAL"


def canonical_bars_result(timeframe: str, bars: tuple, now: datetime) -> Any:
    """LiveBarsResult over canonical bars with the reader's freshness rule."""
    from src.desk_ops.ops_bars_reader import FRESHNESS_THRESHOLDS_SECONDS, LiveBarsResult

    last = bars[-1].timestamp.astimezone(IST)
    completion = last + timedelta(minutes=5 if timeframe == "5m" else 1)
    age = round(max(0.0, (now.astimezone(IST) - completion).total_seconds()), 1)
    return LiveBarsResult(
        symbol=bars[-1].symbol,
        timeframe=timeframe,
        bars=tuple(bars),
        source=CANONICAL_SOURCE,
        bar_source="canonical_settled",
        last_bar_at=last,
        age_seconds=age,
        freshness="FRESH" if age <= FRESHNESS_THRESHOLDS_SECONDS[timeframe] else "STALE",
    )


def canonical_evaluator(*, now: datetime, desk_config_path: Path | None) -> CanonicalEvaluator:
    def _evaluate(bars_1m: tuple, bars_5m: tuple) -> tuple[Any, Any]:
        from src.desk_ops.nifty_intelligence import evaluate_live_nifty_intelligence
        from src.desk_ops.trade_decision_engine import evaluate_risk_constraints, evaluate_trade_decision

        intel = evaluate_live_nifty_intelligence(
            bars_1m_result=canonical_bars_result("1m", bars_1m, now),
            bars_5m_result=canonical_bars_result("5m", bars_5m, now),
            journal_path=None,
            now=now,
            record_history=False,
        )
        risk = evaluate_risk_constraints(desk_config_path=desk_config_path)
        return evaluate_trade_decision(intel, risk=risk, now=now), intel

    return _evaluate


def _historical_evidence(decision: Any, intel: Any) -> HistoricalEvidence:
    """Owner-gated evidence (default DISABLED). An integration failure is reported, never raised."""
    try:
        from src.desk_ops.historical_evidence import historical_evidence_for

        return historical_evidence_for(decision, intel)
    except Exception as exc:  # noqa: BLE001
        detail = f"historical evidence integration unavailable ({type(exc).__name__})"
        return HistoricalEvidence(detail=detail, context={
            "gate": "UNKNOWN", "status": "ERROR", "label": "UNAVAILABLE", "summary": detail,
            "influences_qualification": False, "evidence": []})


def qualify_engine_decision(
    decision: Any,
    intel: Any,
    *,
    now: datetime,
    desk_config_path: Path | None,
    provider: Any = None,
    evidence: HistoricalEvidence | None = None,
) -> QualificationResult:
    if provider is None:
        from src.settlement.pg import settlement_provider_from_env

        provider = settlement_provider_from_env()
    if evidence is None:
        evidence = _historical_evidence(decision, intel)
    return qualify_decision(
        decision,
        provider=provider,
        evidence=evidence,
        plan=provisional_plan(decision, intel),
        canonical_evaluator=canonical_evaluator(now=now, desk_config_path=desk_config_path),
        now=now,
    )


__all__ = ["CANONICAL_SOURCE", "canonical_bars_result", "canonical_evaluator", "qualify_engine_decision"]
