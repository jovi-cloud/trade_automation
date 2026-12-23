"""Deterministic NIFTY Market Regime Classifier v1 with hysteresis and fail-closed stale handling."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Sequence
from zoneinfo import ZoneInfo

from src.market_data.models import MarketBar
from src.market_regime.features import (
    compute_efficiency_ratio,
    compute_true_ranges,
    detect_confirmed_swings,
    latest_atr,
)
from src.market_regime.models import (
    AGREEMENT_ALIGNED,
    AGREEMENT_CONFLICTING,
    AGREEMENT_NEUTRAL_ANCHOR,
    AGREEMENT_UNAVAILABLE,
    DIR_BEARISH,
    DIR_BULLISH,
    DIR_SIDEWAYS,
    DIR_UNKNOWN,
    REGIME_SIDEWAYS_RANGE,
    REGIME_TRANSITIONAL_UNCERTAIN,
    REGIME_TRENDING_BEARISH,
    REGIME_TRENDING_BULLISH,
    REGIME_UNKNOWN_STALE_OR_UNAVAILABLE,
    REGIME_VOLATILITY_CONTRACTION,
    REGIME_VOLATILITY_EXPANSION,
    SWING_HH_HL,
    SWING_INSUFFICIENT,
    SWING_LH_LL,
    VOL_CONTRACTING,
    VOL_EXPANDING,
    VOL_NORMAL,
    VOL_UNKNOWN,
    RegimeConfig,
    RegimeContext,
)
from src.market_regime.timeframe import (
    aggregate_5m_to_15m,
    validate_completed_5m_bars,
)

IST = ZoneInfo("Asia/Kolkata")


def _bar_completion(bar: MarketBar) -> datetime:
    mins = 15 if bar.timeframe == "15m" else 5
    return bar.timestamp.astimezone(IST) + timedelta(minutes=mins)


def _direction_from_bars(bars: Sequence[MarketBar], *, lookback: int, band_pct: Decimal = Decimal("0.04")) -> str:
    if len(bars) < lookback + 1:
        return DIR_UNKNOWN
    start_c = bars[-(lookback + 1)].close
    end_c = bars[-1].close
    if start_c <= 0:
        return DIR_UNKNOWN
    pct = (end_c - start_c) / start_c * Decimal("100")
    if pct > band_pct:
        return DIR_BULLISH
    if pct < -band_pct:
        return DIR_BEARISH
    return DIR_SIDEWAYS


def _timeframe_agreement(dir_5m: str, dir_15m: str) -> str:
    if dir_5m == DIR_UNKNOWN or dir_15m == DIR_UNKNOWN:
        return AGREEMENT_UNAVAILABLE
    if dir_5m == dir_15m and dir_5m in (DIR_BULLISH, DIR_BEARISH):
        return AGREEMENT_ALIGNED
    if dir_5m == DIR_SIDEWAYS and dir_15m == DIR_SIDEWAYS:
        return AGREEMENT_ALIGNED
    if dir_5m in (DIR_BULLISH, DIR_BEARISH) and dir_15m in (DIR_BULLISH, DIR_BEARISH) and dir_5m != dir_15m:
        return AGREEMENT_CONFLICTING
    return AGREEMENT_NEUTRAL_ANCHOR


class MarketRegimeClassifier:
    """Stateful deterministic Market Regime Classifier v1 with hysteresis."""

    def __init__(self, config: RegimeConfig = RegimeConfig()) -> None:
        self._config = config
        self._confirmed_regime: str | None = None
        self._confirmed_streak: int = 0
        self._candidate_regime: str | None = None
        self._candidate_streak: int = 0

    def reset_hysteresis(self) -> None:
        self._confirmed_regime = None
        self._confirmed_streak = 0
        self._candidate_regime = None
        self._candidate_streak = 0

    def _fail_closed(
        self,
        *,
        now_ist: datetime,
        data_as_of: datetime | None,
        quality_status: str,
        historical_bias: str,
        explanation: str,
        dir_5m: str = DIR_UNKNOWN,
        dir_15m: str = DIR_UNKNOWN,
        agreement: str = AGREEMENT_UNAVAILABLE,
        swing_struct: str = SWING_INSUFFICIENT,
        er: Decimal | None = None,
        tr: Decimal | None = None,
        atr_5m: Decimal | None = None,
        atr_15m: Decimal | None = None,
        atr_ratio: Decimal | None = None,
        vol_state: str = VOL_UNKNOWN,
    ) -> RegimeContext:
        # Hysteresis NEVER delays UNKNOWN_STALE_OR_UNAVAILABLE.
        self.reset_hysteresis()
        return RegimeContext(
            regime=REGIME_UNKNOWN_STALE_OR_UNAVAILABLE,
            regime_timestamp=now_ist,
            data_as_of=data_as_of,
            data_quality_status=quality_status,
            primary_timeframe=self._config.primary_timeframe,
            secondary_timeframe=self._config.secondary_timeframe,
            direction_5m=dir_5m,
            direction_15m=dir_15m,
            timeframe_agreement=agreement,
            swing_structure=swing_struct,
            directional_efficiency=er,
            true_range=tr,
            atr_5m=atr_5m,
            atr_15m=atr_15m,
            atr_ratio=atr_ratio,
            volatility_state=vol_state,
            candidate_regime=REGIME_UNKNOWN_STALE_OR_UNAVAILABLE,
            confirmed_regime=REGIME_UNKNOWN_STALE_OR_UNAVAILABLE,
            regime_persistence=0,
            confidence=Decimal("0.00"),
            historical_bias=historical_bias,
            explanation=explanation,
            configuration_version=self._config.configuration_version,
        )

    def _apply_hysteresis(self, candidate: str) -> tuple[str, int]:
        req = self._config.persistence_bars
        if self._confirmed_regime is None:
            if candidate == self._candidate_regime:
                self._candidate_streak += 1
            else:
                self._candidate_regime = candidate
                self._candidate_streak = 1
            if self._candidate_streak >= req:
                self._confirmed_regime = candidate
                self._confirmed_streak = self._candidate_streak
                return self._confirmed_regime, self._confirmed_streak
            return REGIME_TRANSITIONAL_UNCERTAIN, self._candidate_streak

        if candidate == self._confirmed_regime:
            self._candidate_regime = candidate
            self._candidate_streak = 0
            self._confirmed_streak += 1
            return self._confirmed_regime, self._confirmed_streak

        if candidate == self._candidate_regime:
            self._candidate_streak += 1
        else:
            self._candidate_regime = candidate
            self._candidate_streak = 1

        if self._candidate_streak >= req:
            self._confirmed_regime = candidate
            self._confirmed_streak = self._candidate_streak
            self._candidate_streak = 0
        else:
            self._confirmed_streak += 1
        return self._confirmed_regime, self._confirmed_streak

    def classify(
        self,
        bars_5m: Sequence[MarketBar],
        *,
        bars_15m: Sequence[MarketBar] | None = None,
        now: datetime | None = None,
        is_stale: bool = False,
    ) -> RegimeContext:
        cfg = self._config
        now_ist = (now or datetime.now(IST)).astimezone(IST)

        err_5m = validate_completed_5m_bars(bars_5m)
        if err_5m is not None:
            return self._fail_closed(
                now_ist=now_ist,
                data_as_of=None,
                quality_status=f"INVALID:{err_5m}",
                historical_bias="UNKNOWN",
                explanation=f"UNKNOWN_STALE_OR_UNAVAILABLE: invalid 5m input ({err_5m}).",
            )

        data_as_of = _bar_completion(bars_5m[-1])
        age_sec = (now_ist - data_as_of).total_seconds()
        stale_flag = bool(is_stale or age_sec > cfg.max_5m_age_seconds)

        # Compute historical bias from 5m bars if enough bars exist, even when stale
        hist_dir_5m = _direction_from_bars(bars_5m, lookback=min(cfg.efficiency_lookback, max(1, len(bars_5m) - 1)))
        hist_bias = hist_dir_5m if hist_dir_5m in (DIR_BULLISH, DIR_BEARISH) else "UNKNOWN"

        if stale_flag:
            return self._fail_closed(
                now_ist=now_ist,
                data_as_of=data_as_of,
                quality_status=f"STALE:age_seconds={int(max(0, age_sec))}",
                historical_bias=hist_bias,
                explanation=(
                    f"UNKNOWN_STALE_OR_UNAVAILABLE: 5m data is stale (as_of={data_as_of.isoformat()}); "
                    f"historical_bias={hist_bias} is not a current regime."
                ),
            )

        if len(bars_5m) < cfg.min_5m_bars:
            return self._fail_closed(
                now_ist=now_ist,
                data_as_of=data_as_of,
                quality_status=f"INSUFFICIENT_5M:{len(bars_5m)}<{cfg.min_5m_bars}",
                historical_bias=hist_bias,
                explanation=f"UNKNOWN_STALE_OR_UNAVAILABLE: {len(bars_5m)} 5m bars < {cfg.min_5m_bars} required.",
            )

        if bars_15m is None:
            agg = aggregate_5m_to_15m(bars_5m)
            eff_15m = agg.bars_15m
        else:
            eff_15m = tuple(bars_15m)

        if len(eff_15m) < cfg.min_15m_bars:
            return self._fail_closed(
                now_ist=now_ist,
                data_as_of=data_as_of,
                quality_status=f"INSUFFICIENT_15M:{len(eff_15m)}<{cfg.min_15m_bars}",
                historical_bias=hist_bias,
                explanation=f"UNKNOWN_STALE_OR_UNAVAILABLE: {len(eff_15m)} 15m bars < {cfg.min_15m_bars} required.",
            )

        trs = compute_true_ranges(bars_5m)
        latest_tr = trs[-1].quantize(Decimal("0.0001")) if trs else None
        atr_short = latest_atr(bars_5m, cfg.atr_short_period)
        atr_long = latest_atr(bars_5m, cfg.atr_long_period)
        atr_15m = latest_atr(eff_15m, min(cfg.atr_short_period, len(eff_15m)))
        atr_ratio: Decimal | None = None
        vol_state = VOL_UNKNOWN
        if atr_short is not None and atr_long is not None and atr_long > Decimal("0"):
            atr_ratio = (atr_short / atr_long).quantize(Decimal("0.0001"))
            if atr_ratio >= cfg.atr_expansion_ratio:
                vol_state = VOL_EXPANDING
            elif atr_ratio <= cfg.atr_contraction_ratio:
                vol_state = VOL_CONTRACTING
            else:
                vol_state = VOL_NORMAL

        er = compute_efficiency_ratio(bars_5m, cfg.efficiency_lookback)
        swings, swing_struct = detect_confirmed_swings(
            bars_5m, left_bars=cfg.swing_left_bars, right_bars=cfg.swing_right_bars
        )
        dir_5m = _direction_from_bars(bars_5m, lookback=cfg.efficiency_lookback)
        dir_15m = _direction_from_bars(eff_15m, lookback=min(4, len(eff_15m) - 1))
        agreement = _timeframe_agreement(dir_5m, dir_15m)

        # Deterministic precedence hierarchy
        if agreement == AGREEMENT_CONFLICTING:
            candidate = REGIME_TRANSITIONAL_UNCERTAIN
        elif (
            dir_5m == DIR_BULLISH
            and swing_struct == SWING_HH_HL
            and er is not None
            and er >= cfg.efficiency_trend_min
            and agreement in (AGREEMENT_ALIGNED, AGREEMENT_NEUTRAL_ANCHOR)
            and vol_state != VOL_CONTRACTING
        ):
            candidate = REGIME_TRENDING_BULLISH
        elif (
            dir_5m == DIR_BEARISH
            and swing_struct == SWING_LH_LL
            and er is not None
            and er >= cfg.efficiency_trend_min
            and agreement in (AGREEMENT_ALIGNED, AGREEMENT_NEUTRAL_ANCHOR)
            and vol_state != VOL_CONTRACTING
        ):
            candidate = REGIME_TRENDING_BEARISH
        elif vol_state == VOL_EXPANDING and dir_5m == DIR_SIDEWAYS:
            candidate = REGIME_VOLATILITY_EXPANSION
        elif vol_state == VOL_CONTRACTING and (dir_5m == DIR_SIDEWAYS or (er is not None and er < cfg.efficiency_trend_min)):
            candidate = REGIME_VOLATILITY_CONTRACTION
        elif er is not None and er <= cfg.efficiency_sideways_max and dir_5m == DIR_SIDEWAYS:
            candidate = REGIME_SIDEWAYS_RANGE
        elif vol_state == VOL_EXPANDING:
            candidate = REGIME_VOLATILITY_EXPANSION
        else:
            candidate = REGIME_TRANSITIONAL_UNCERTAIN

        confirmed, persistence = self._apply_hysteresis(candidate)

        # Explainable evidence strength (not a statistical probability)
        evidence_points = 0
        if agreement == AGREEMENT_ALIGNED:
            evidence_points += 2
        elif agreement == AGREEMENT_NEUTRAL_ANCHOR:
            evidence_points += 1
        if swing_struct in (SWING_HH_HL, SWING_LH_LL):
            evidence_points += 2
        if er is not None and (er >= cfg.efficiency_trend_min or er <= cfg.efficiency_sideways_max):
            evidence_points += 1
        if confirmed == candidate:
            evidence_points += 1
        confidence = (Decimal(evidence_points) / Decimal("6")).quantize(Decimal("0.01"))

        explanation = (
            f"confirmed={confirmed} (candidate={candidate}, persistence={persistence}); "
            f"5m={dir_5m}, 15m={dir_15m} ({agreement}), swing={swing_struct}, "
            f"ER={er}, ATR_ratio={atr_ratio} ({vol_state})."
        )
        return RegimeContext(
            regime=confirmed,
            regime_timestamp=now_ist,
            data_as_of=data_as_of,
            data_quality_status="OK",
            primary_timeframe=cfg.primary_timeframe,
            secondary_timeframe=cfg.secondary_timeframe,
            direction_5m=dir_5m,
            direction_15m=dir_15m,
            timeframe_agreement=agreement,
            swing_structure=swing_struct,
            directional_efficiency=er,
            true_range=latest_tr,
            atr_5m=atr_short,
            atr_15m=atr_15m,
            atr_ratio=atr_ratio,
            volatility_state=vol_state,
            candidate_regime=candidate,
            confirmed_regime=confirmed,
            regime_persistence=persistence,
            confidence=confidence,
            historical_bias=hist_bias,
            explanation=explanation,
            configuration_version=cfg.configuration_version,
            confirmed_swings=swings,
        )


def classify_market_regime(
    bars_5m: Sequence[MarketBar],
    *,
    bars_15m: Sequence[MarketBar] | None = None,
    now: datetime | None = None,
    is_stale: bool = False,
    config: RegimeConfig = RegimeConfig(persistence_bars=1),
) -> RegimeContext:
    """Stateless one-shot deterministic regime classification."""
    return MarketRegimeClassifier(config=config).classify(
        bars_5m, bars_15m=bars_15m, now=now, is_stale=is_stale
    )
