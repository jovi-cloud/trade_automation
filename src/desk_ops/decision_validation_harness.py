"""Read-only chronological historical validation harness for NIFTY Trade Decision Engine v1.

Replays persisted NIFTY 1m and 5m completed candles chronologically without
look-ahead bias, evaluates market intelligence and deterministic risk constraints
using the existing production decision engine, and verifies reproducibility and
data-quality rejection gates.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from src.desk_ops.nifty_intelligence import evaluate_live_nifty_intelligence
from src.desk_ops.ops_bars_reader import (
    FRESHNESS_THRESHOLDS_SECONDS,
    LiveBarsResult,
    _bar_completion_time,
)
from src.desk_ops.trade_decision_engine import (
    TradeDecisionRecord,
    evaluate_risk_constraints,
    evaluate_trade_decision,
)
from src.market_data.models import MarketBar

IST = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class HistoricalReplayStep:
    """Single chronological replay evaluation point."""

    evaluated_at: str
    candle_timestamp_5m: str
    candle_timestamp_1m: str
    bias: str
    trend: str
    momentum: str
    volatility_pct: str
    setup_classification: str
    confirmation_status: str
    risk_status: str
    final_decision: str
    failed_conditions: tuple[str, ...]
    explanation: str
    decision_id: str


@dataclass(frozen=True)
class HistoricalValidationSummary:
    """Aggregated results from chronological historical NIFTY replay."""

    period_start: str
    period_end: str
    source: str
    total_evaluations: int
    regimes_observed: dict[str, int]
    setup_counts: dict[str, int]
    decision_counts: dict[str, int]
    rejection_reasons: dict[str, int]
    risk_outcomes: dict[str, int]
    volatility_min_pct: str
    volatility_max_pct: str
    regime_transitions: int
    steps: tuple[HistoricalReplayStep, ...]


def _build_causal_bars_result(
    bars: Sequence[MarketBar],
    *,
    timeframe: str,
    eval_time: datetime,
    window_bars: int,
) -> LiveBarsResult:
    """Slice only completed bars whose completion time <= eval_time (no look-ahead)."""
    visible = [
        b
        for b in bars
        if getattr(b, "is_complete", False) is True and _bar_completion_time(b) <= eval_time
    ]
    if window_bars > 0 and len(visible) > window_bars:
        visible = visible[-window_bars:]
    if not visible:
        return LiveBarsResult(
            symbol="NIFTY",
            timeframe=timeframe,
            bars=(),
            source="HISTORICAL_REPLAY",
            bar_source="UNAVAILABLE",
            last_bar_at=None,
            age_seconds=None,
            freshness="UNAVAILABLE",
            error=f"No completed {timeframe} bars at {eval_time.isoformat()}",
        )
    last_bar = visible[-1]
    age_s = round(max(0.0, (eval_time - _bar_completion_time(last_bar)).total_seconds()), 1)
    threshold = FRESHNESS_THRESHOLDS_SECONDS[timeframe]
    freshness = "FRESH" if age_s <= threshold else "STALE"
    return LiveBarsResult(
        symbol=last_bar.symbol,
        timeframe=timeframe,
        bars=tuple(visible),
        source="HISTORICAL_REPLAY",
        bar_source=str(last_bar.source or "UNKNOWN"),
        last_bar_at=last_bar.timestamp,
        age_seconds=age_s,
        freshness=freshness,
        error=None,
    )


def replay_historical_decisions(
    bars_1m: Sequence[MarketBar],
    bars_5m: Sequence[MarketBar],
    *,
    desk_config_path: Path,
    warmup_5m_bars: int = 12,
    window_bars: int = 60,
    source_label: str = "POSTGRES_NIFTY_OPS",
) -> HistoricalValidationSummary:
    """Replay completed 1m/5m NIFTY bars chronologically without look-ahead bias."""
    c1 = sorted(
        (b for b in bars_1m if getattr(b, "is_complete", False) is True),
        key=lambda b: b.timestamp,
    )
    c5 = sorted(
        (b for b in bars_5m if getattr(b, "is_complete", False) is True),
        key=lambda b: b.timestamp,
    )
    if len(c5) < max(1, warmup_5m_bars):
        raise ValueError(f"Insufficient 5m bars for replay: {len(c5)} < {warmup_5m_bars}")

    risk = evaluate_risk_constraints(desk_config_path=desk_config_path)
    steps: list[HistoricalReplayStep] = []
    regime_counts: Counter[str] = Counter()
    setup_counts: Counter[str] = Counter()
    decision_counts: Counter[str] = Counter()
    rejection_reasons: Counter[str] = Counter()
    risk_outcomes: Counter[str] = Counter()
    vols: list[Decimal] = []
    prev_bias: str | None = None
    transitions = 0

    for idx in range(warmup_5m_bars - 1, len(c5)):
        anchor = c5[idx]
        eval_time = _bar_completion_time(anchor) + timedelta(seconds=10)

        r1 = _build_causal_bars_result(c1, timeframe="1m", eval_time=eval_time, window_bars=window_bars)
        r5 = _build_causal_bars_result(c5, timeframe="5m", eval_time=eval_time, window_bars=window_bars)

        # Enforce zero look-ahead invariant
        if r5.bars and _bar_completion_time(r5.bars[-1]) > eval_time:
            raise AssertionError("Look-ahead bias detected in 5m slice.")
        if r1.bars and _bar_completion_time(r1.bars[-1]) > eval_time:
            raise AssertionError("Look-ahead bias detected in 1m slice.")

        intel = evaluate_live_nifty_intelligence(
            bars_1m_result=r1,
            bars_5m_result=r5,
            journal_path=None,
            now=eval_time,
            record_history=False,
        )
        dec = evaluate_trade_decision(intel, risk=risk, now=eval_time)

        regime_counts[intel.bias] += 1
        setup_counts[dec.setup_classification] += 1
        decision_counts[dec.final_decision] += 1
        risk_outcomes[dec.risk_status] += 1
        if dec.final_decision == "REJECTED":
            key = "; ".join(dec.failed_conditions) if dec.failed_conditions else dec.explanation
            rejection_reasons[key] += 1
        try:
            vols.append(Decimal(intel.volatility_pct))
        except Exception:
            pass
        if prev_bias is not None and intel.bias != prev_bias:
            transitions += 1
        prev_bias = intel.bias

        steps.append(
            HistoricalReplayStep(
                evaluated_at=dec.evaluated_at,
                candle_timestamp_5m=dec.candle_timestamp_5m,
                candle_timestamp_1m=dec.candle_timestamp_1m,
                bias=intel.bias,
                trend=intel.trend,
                momentum=intel.momentum,
                volatility_pct=intel.volatility_pct,
                setup_classification=dec.setup_classification,
                confirmation_status=dec.confirmation_status,
                risk_status=dec.risk_status,
                final_decision=dec.final_decision,
                failed_conditions=dec.failed_conditions,
                explanation=dec.explanation,
                decision_id=dec.decision_id,
            )
        )

    return HistoricalValidationSummary(
        period_start=c5[warmup_5m_bars - 1].timestamp.astimezone(IST).isoformat(),
        period_end=c5[-1].timestamp.astimezone(IST).isoformat(),
        source=source_label,
        total_evaluations=len(steps),
        regimes_observed=dict(regime_counts),
        setup_counts=dict(setup_counts),
        decision_counts=dict(decision_counts),
        rejection_reasons=dict(rejection_reasons),
        risk_outcomes=dict(risk_outcomes),
        volatility_min_pct=str(min(vols)) if vols else "N/A",
        volatility_max_pct=str(max(vols)) if vols else "N/A",
        regime_transitions=transitions,
        steps=tuple(steps),
    )


def verify_replay_determinism(
    bars_1m: Sequence[MarketBar],
    bars_5m: Sequence[MarketBar],
    *,
    desk_config_path: Path,
    warmup_5m_bars: int = 12,
    window_bars: int = 60,
) -> bool:
    """Verify two independent replays over the same history yield identical decisions."""
    run_a = replay_historical_decisions(
        bars_1m,
        bars_5m,
        desk_config_path=desk_config_path,
        warmup_5m_bars=warmup_5m_bars,
        window_bars=window_bars,
    )
    run_b = replay_historical_decisions(
        bars_1m,
        bars_5m,
        desk_config_path=desk_config_path,
        warmup_5m_bars=warmup_5m_bars,
        window_bars=window_bars,
    )
    if run_a.total_evaluations != run_b.total_evaluations:
        return False
    return all(
        (
            a.decision_id == b.decision_id
            and a.setup_classification == b.setup_classification
            and a.confirmation_status == b.confirmation_status
            and a.risk_status == b.risk_status
            and a.final_decision == b.final_decision
            and a.failed_conditions == b.failed_conditions
            and a.explanation == b.explanation
        )
        for a, b in zip(run_a.steps, run_b.steps)
    )


def run_data_quality_validation(
    *,
    desk_config_path: Path,
    bars_1m: Sequence[MarketBar],
    bars_5m: Sequence[MarketBar],
) -> dict[str, TradeDecisionRecord]:
    """Verify stale, incomplete, invalid-symbol, and high-volatility rejection gates."""
    risk_ok = evaluate_risk_constraints(desk_config_path=desk_config_path)
    c1 = list(bars_1m[-20:])
    c5 = list(bars_5m[-20:])
    eval_fresh = _bar_completion_time(c5[-1]) + timedelta(seconds=10)
    r1_ok = _build_causal_bars_result(c1, timeframe="1m", eval_time=eval_fresh, window_bars=20)
    r5_ok = _build_causal_bars_result(c5, timeframe="5m", eval_time=eval_fresh, window_bars=20)

    # 1. Stale 5m data
    eval_stale = _bar_completion_time(c5[-1]) + timedelta(minutes=25)
    r5_stale = _build_causal_bars_result(c5, timeframe="5m", eval_time=eval_stale, window_bars=20)
    intel_stale = evaluate_live_nifty_intelligence(
        bars_1m_result=r1_ok, bars_5m_result=r5_stale, now=eval_stale, record_history=False
    )
    dec_stale = evaluate_trade_decision(intel_stale, risk=risk_ok, now=eval_stale)

    # 2. Incomplete forming bars only
    incomplete_5m = [
        MarketBar(
            symbol=b.symbol,
            exchange=b.exchange,
            timeframe=b.timeframe,
            timestamp=b.timestamp,
            open=b.open,
            high=b.high,
            low=b.low,
            close=b.close,
            volume=b.volume,
            source=b.source,
            is_complete=False,
            volume_status=b.volume_status,
        )
        for b in c5
    ]
    r5_incomplete = _build_causal_bars_result(
        incomplete_5m, timeframe="5m", eval_time=eval_fresh, window_bars=20
    )
    intel_incomplete = evaluate_live_nifty_intelligence(
        bars_1m_result=r1_ok, bars_5m_result=r5_incomplete, now=eval_fresh, record_history=False
    )
    dec_incomplete = evaluate_trade_decision(intel_incomplete, risk=risk_ok, now=eval_fresh)

    # 3. Invalid symbol
    bad_sym_5m = [
        MarketBar(
            symbol="BANKNIFTY",
            exchange=b.exchange,
            timeframe=b.timeframe,
            timestamp=b.timestamp,
            open=b.open,
            high=b.high,
            low=b.low,
            close=b.close,
            volume=b.volume,
            source=b.source,
            is_complete=True,
            volume_status=b.volume_status,
        )
        for b in c5
    ]
    r5_bad = _build_causal_bars_result(bad_sym_5m, timeframe="5m", eval_time=eval_fresh, window_bars=20)
    intel_bad = evaluate_live_nifty_intelligence(
        bars_1m_result=r1_ok, bars_5m_result=r5_bad, now=eval_fresh, record_history=False
    )
    dec_bad = evaluate_trade_decision(intel_bad, risk=risk_ok, now=eval_fresh)

    # 4. High volatility spike (> 0.50% close-to-close return stddev across window)
    vol_5m = [
        MarketBar(
            symbol=b.symbol,
            exchange=b.exchange,
            timeframe=b.timeframe,
            timestamp=b.timestamp,
            open=b.open,
            high=b.open * Decimal("1.015"),
            low=b.open * Decimal("0.985"),
            close=b.open * (Decimal("1.012") if i % 2 == 0 else Decimal("0.988")),
            volume=b.volume,
            source=b.source,
            is_complete=True,
            volume_status=b.volume_status,
        )
        for i, b in enumerate(c5)
    ]
    r5_vol = _build_causal_bars_result(vol_5m, timeframe="5m", eval_time=eval_fresh, window_bars=20)
    intel_vol = evaluate_live_nifty_intelligence(
        bars_1m_result=r1_ok, bars_5m_result=r5_vol, now=eval_fresh, record_history=False
    )
    dec_vol = evaluate_trade_decision(intel_vol, risk=risk_ok, now=eval_fresh)

    return {
        "stale_5m": dec_stale,
        "incomplete_5m": dec_incomplete,
        "invalid_symbol": dec_bad,
        "high_volatility": dec_vol,
    }
