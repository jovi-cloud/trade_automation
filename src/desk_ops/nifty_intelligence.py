"""Live NIFTY 50 index intelligence, strategy assessment, and decision history.

Consumes completed 1m and 5m NIFTY bars from the collector's in-memory store
(see ops_bars_reader), normalizes symbol NIFTY -> NIFTY 50 at the analysis
boundary, runs the authoritative options_engine.underlying assessment, and keeps
deduplicated analysis history in process memory only (Kite-derived prices are
never written to disk).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Sequence
from zoneinfo import ZoneInfo

from src.desk_ops.historical_research_context import observe_historical_research_context
from src.desk_ops.live_market_quality import assess_live_market_quality
from src.desk_ops.market_session_state import classify_session_state
from src.desk_ops.ops_bars_reader import (
    LiveBarsResult,
    normalize_underlying_bars_for_analysis,
    read_ops_completed_bars,
)
from src.desk_ops.transient_records import buffer_for
from src.market_data.models import MarketBar
from src.market_regime.classifier import classify_market_regime
from src.options_engine.underlying import QUALITY_OK, UnderlyingContext, assess_underlying

NON_EXECUTABLE = True
_REGIME_DISPLAY = {
    "TRENDING_BULLISH": "TRENDING",
    "TRENDING_BEARISH": "TRENDING",
    "SIDEWAYS_RANGE": "RANGE_BOUND",
    "VOLATILITY_EXPANSION": "HIGH_VOLATILITY",
    "VOLATILITY_CONTRACTION": "LOW_VOLATILITY",
    "TRANSITIONAL_UNCERTAIN": "UNCLEAR",
    "UNKNOWN_STALE_OR_UNAVAILABLE": "UNCLEAR",
}

IST = ZoneInfo("Asia/Kolkata")
ANALYSIS_HISTORY_NAMESPACE = "nifty_analysis_history"


@dataclass(frozen=True)
class NiftyIntelligenceReport:
    """Complete explainable NIFTY index analysis without fabricated options data."""

    assessed_at: datetime
    available: bool
    source: str
    freshness_1m: str
    freshness_5m: str
    last_1m_at: str
    last_5m_at: str
    last_close: str
    bias: str
    strength: str
    trend: str
    momentum: str
    momentum_pct: str
    volatility_pct: str
    support: str
    resistance: str
    vwap: str
    sentiment: str
    strategy_assessment: str
    candidate_status: str
    rejection_reason: str
    warnings: tuple[str, ...]
    quality: str
    error: str | None = None
    regime: str = "UNAVAILABLE"
    regime_display: str = "UNCLEAR"
    regime_confidence: str = "NOT AVAILABLE"
    regime_evidence: str = ""
    session_state: str = "UNKNOWN"
    sentiment_source: str = "UNAVAILABLE"
    news_sentiment: str = "UNAVAILABLE"
    market_derived_sentiment: str = "UNAVAILABLE"
    non_executable: bool = True
    data_quality_status: str = "UNVERIFIED"
    no_trade_reason: str = ""
    bar_source: str = ""
    historical_context: str = "UNAVAILABLE"
    contradictory_evidence: str = ""


@dataclass(frozen=True)
class AnalysisHistoryEntry:
    """One persisted decision-history record."""

    recorded_at: str
    candle_timestamp: str
    timeframe: str
    source: str
    freshness: str
    last_close: str
    bias: str
    trend: str
    momentum: str
    volatility_pct: str
    strategy_assessment: str
    candidate_status: str
    rejection_reason: str
    warnings: str


def record_analysis_history(
    journal_path: Path | None,
    report: NiftyIntelligenceReport,
) -> bool:
    """Record one analysis entry in the engine's in-memory history (never written to disk).

    Entries embed Kite-derived prices, so they are transient. ``journal_path`` only scopes the
    buffer. Returns True if a new entry was added, False if deduplicated or skipped.
    """
    if journal_path is None or not report.available:
        return False
    if report.last_5m_at in ("NOT AVAILABLE", "", "NONE"):
        return False
    entry = AnalysisHistoryEntry(
        recorded_at=report.assessed_at.isoformat(),
        candle_timestamp=report.last_5m_at,
        timeframe="5m",
        source=report.source,
        freshness=report.freshness_5m,
        last_close=report.last_close,
        bias=report.bias,
        trend=report.trend,
        momentum=report.momentum,
        volatility_pct=report.volatility_pct,
        strategy_assessment=report.strategy_assessment,
        candidate_status=report.candidate_status,
        rejection_reason=report.rejection_reason,
        warnings=", ".join(str(x) for x in report.warnings) or "NONE",
    )
    return buffer_for(ANALYSIS_HISTORY_NAMESPACE, journal_path).add(
        (report.last_5m_at, "5m", report.source), entry
    )


def list_analysis_history(
    journal_path: Path | None,
    *,
    limit: int = 30,
) -> tuple[AnalysisHistoryEntry, ...]:
    """In-memory NIFTY analysis history, newest first. Legacy SQLite rows are not read."""
    if journal_path is None:
        return ()
    return buffer_for(ANALYSIS_HISTORY_NAMESPACE, journal_path).latest(limit)


def _regime_fields(bars_5m: Sequence[MarketBar], *, now: datetime, stale: bool) -> dict[str, str]:
    if not bars_5m:
        return {
            "regime": "UNKNOWN_STALE_OR_UNAVAILABLE",
            "regime_display": "UNCLEAR",
            "regime_confidence": "NOT AVAILABLE",
            "regime_evidence": "no_completed_5m_bars",
            "contradictory_evidence": "",
        }
    try:
        ctx = classify_market_regime(bars_5m, now=now, is_stale=stale)
    except Exception as exc:  # noqa: BLE001
        return {
            "regime": "UNKNOWN_STALE_OR_UNAVAILABLE",
            "regime_display": "UNCLEAR",
            "regime_confidence": "NOT AVAILABLE",
            "regime_evidence": f"regime_classification_failed:{type(exc).__name__}",
            "contradictory_evidence": "",
        }
    display = _REGIME_DISPLAY.get(ctx.regime, "UNCLEAR")
    if ctx.regime in {"TRENDING_BULLISH", "TRENDING_BEARISH"} and ctx.confidence >= 0.7:
        display = "STRONG_DIRECTIONAL"
    contra = ""
    if ctx.timeframe_agreement == "CONFLICTING":
        contra = "5m_15m_direction_conflict"
    return {
        "regime": ctx.regime,
        "regime_display": display,
        "regime_confidence": str(ctx.confidence),
        "regime_evidence": ctx.explanation or ctx.data_quality_status,
        "contradictory_evidence": contra,
    }


def evaluate_live_nifty_intelligence(
    *,
    bars_1m_result: LiveBarsResult | None = None,
    bars_5m_result: LiveBarsResult | None = None,
    journal_path: Path | None = None,
    now: datetime | None = None,
    connect_fn: Callable[[], Any] | None = None,
    sentiment_regime: str | None = None,
    record_history: bool = True,
    account_reason: str | None = None,
) -> NiftyIntelligenceReport:
    """Evaluate live NIFTY 1m/5m completed bars and optionally record decision history."""
    now_ist = (now or datetime.now(IST)).astimezone(IST)
    r1 = bars_1m_result or read_ops_completed_bars(
        timeframe="1m", limit=60, now=now_ist, connect_fn=connect_fn
    )
    r5 = bars_5m_result or read_ops_completed_bars(
        timeframe="5m", limit=60, now=now_ist, connect_fn=connect_fn
    )

    last_1m = r1.last_bar_at.isoformat() if r1.last_bar_at is not None else "NOT AVAILABLE"
    last_5m = r5.last_bar_at.isoformat() if r5.last_bar_at is not None else "NOT AVAILABLE"
    session_state = classify_session_state(
        now_ist,
        bars_available=bool(r5.bars),
        freshness=r5.freshness,
        feed_connected=False if (not r5.bars and r5.error) else None,
    )
    quality = assess_live_market_quality(
        bars_1m=r1.bars,
        bars_5m=r5.bars,
        source=r5.source,
        bar_source=r5.bar_source,
        now=now_ist,
        freshness_1m=r1.freshness,
        freshness_5m=r5.freshness,
    )
    historical = observe_historical_research_context(allow_presence_check=False)
    regime = _regime_fields(r5.bars, now=now_ist, stale=r5.freshness != "FRESH")
    news_sentiment = "UNAVAILABLE"
    market_sentiment = "UNAVAILABLE" if not sentiment_regime else str(sentiment_regime)
    sentiment_source = "UNAVAILABLE" if market_sentiment == "UNAVAILABLE" else "MARKET_DERIVED"

    if not r5.bars:
        no_trade = r5.error or "No completed 5m bars available"
        if session_state in {"WEEKEND", "HOLIDAY", "MARKET_CLOSE", "PRE_MARKET"}:
            no_trade = f"{session_state}: {no_trade}"
        if account_reason:
            no_trade = f"{no_trade}; account:{account_reason}"
        return NiftyIntelligenceReport(
            assessed_at=now_ist,
            available=False,
            source=r5.source,
            freshness_1m=r1.freshness,
            freshness_5m=r5.freshness,
            last_1m_at=last_1m,
            last_5m_at=last_5m,
            last_close=str(r1.bars[-1].close) if r1.bars else "NOT AVAILABLE",
            bias="NONE",
            strength="0.00",
            trend="UNAVAILABLE",
            momentum="UNAVAILABLE",
            momentum_pct="NOT AVAILABLE",
            volatility_pct="NOT AVAILABLE",
            support="NOT AVAILABLE",
            resistance="NOT AVAILABLE",
            vwap="UNAVAILABLE",
            sentiment="UNAVAILABLE" if sentiment_regime is None else sentiment_regime,
            strategy_assessment="BLOCKED (no completed 5m NIFTY bars)",
            candidate_status="REJECTED",
            rejection_reason=r5.error or "No completed 5m bars available",
            warnings=("5m_bars_unavailable", "nfo_options_unavailable"),
            quality="UNAVAILABLE",
            error=r5.error,
            session_state=session_state,
            sentiment_source=sentiment_source,
            news_sentiment=news_sentiment,
            market_derived_sentiment=market_sentiment,
            non_executable=True,
            data_quality_status=quality.status,
            no_trade_reason=no_trade,
            bar_source=r5.bar_source,
            historical_context=historical.detail,
            **regime,
        )

    normalized_5m = normalize_underlying_bars_for_analysis(r5.bars)
    ctx: UnderlyingContext = assess_underlying(
        normalized_5m, sentiment_regime=sentiment_regime
    )

    warnings = list(ctx.warnings)
    if r5.freshness != "FRESH":
        warnings.append(f"5m_bars_{r5.freshness.lower()}")
    if r1.freshness != "FRESH":
        warnings.append(f"1m_bars_{r1.freshness.lower()}")
    warnings.append("nfo_options_unavailable")
    dedup_warnings = tuple(dict.fromkeys(warnings))

    trend = str(ctx.factors.get("trend", "UNAVAILABLE"))
    momentum = str(ctx.factors.get("momentum", "UNAVAILABLE"))

    if ctx.quality != QUALITY_OK:
        strategy_assessment = f"BLOCKED ({ctx.quality}: {', '.join(ctx.reasons)})"
        candidate_status = "REJECTED"
        rejection_reason = ", ".join(ctx.reasons) or "UNDERLYING_NOT_USABLE"
    elif r5.freshness != "FRESH":
        strategy_assessment = f"SETUP_{ctx.bias} (STALE_DATA_HOLD)"
        candidate_status = "REJECTED"
        rejection_reason = f"5m candle data is {r5.freshness}; fresh live bars required for admission"
    else:
        strategy_assessment = f"INDEX_SETUP_{ctx.bias} (strength={ctx.strength})"
        candidate_status = "NO_SUITABLE_CANDIDATE"
        rejection_reason = (
            "NFO options access unavailable — directional index bias computed, "
            "no options contract/premium fabricated"
        )

    no_trade = rejection_reason
    if session_state in {"WEEKEND", "HOLIDAY", "MARKET_CLOSE", "PRE_MARKET"} and r5.freshness != "FRESH":
        no_trade = f"{session_state}: stale or closed-session evidence is not live execution data"
    if quality.status != "OK":
        no_trade = f"{no_trade}; data_quality:{','.join(quality.issues[:3]) or quality.status}"
    if account_reason:
        no_trade = f"{no_trade}; account:{account_reason}"
    if regime["regime_display"] == "UNCLEAR" and candidate_status != "REJECTED":
        no_trade = f"{no_trade}; unclear_regime"

    report = NiftyIntelligenceReport(
        assessed_at=now_ist,
        available=True,
        source=f"{r5.source} ({r5.bar_source})",
        freshness_1m=r1.freshness,
        freshness_5m=r5.freshness,
        last_1m_at=last_1m,
        last_5m_at=last_5m,
        last_close=str(ctx.last_close) if ctx.last_close is not None else "NOT AVAILABLE",
        bias=ctx.bias,
        strength=str(ctx.strength),
        trend=trend,
        momentum=momentum,
        momentum_pct=str(ctx.momentum_pct) if ctx.momentum_pct is not None else "NOT AVAILABLE",
        volatility_pct=str(ctx.volatility_pct) if ctx.volatility_pct is not None else "NOT AVAILABLE",
        support=str(ctx.support) if ctx.support is not None else "NOT AVAILABLE",
        resistance=str(ctx.resistance) if ctx.resistance is not None else "NOT AVAILABLE",
        vwap=str(ctx.vwap) if ctx.vwap is not None else "UNAVAILABLE",
        sentiment=ctx.sentiment_regime if ctx.sentiment_regime is not None else "UNAVAILABLE",
        strategy_assessment=strategy_assessment,
        candidate_status=candidate_status,
        rejection_reason=rejection_reason,
        warnings=dedup_warnings,
        quality=ctx.quality,
        error=None,
        session_state=session_state,
        sentiment_source=sentiment_source,
        news_sentiment=news_sentiment,
        market_derived_sentiment=market_sentiment,
        non_executable=True,
        data_quality_status=quality.status,
        no_trade_reason=no_trade,
        bar_source=r5.bar_source,
        historical_context=historical.detail,
        **regime,
    )
    if record_history:
        record_analysis_history(journal_path, report)
    return report
