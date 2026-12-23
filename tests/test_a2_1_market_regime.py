"""QORVEX A2.1: Deterministic Market Regime Intelligence v1 unit & safety tests."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
import unittest
from zoneinfo import ZoneInfo

from src.execution import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.market_data.models import VOLUME_UNAVAILABLE, MarketBar
from src.market_regime import (
    AGREEMENT_ALIGNED,
    AGREEMENT_CONFLICTING,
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
    LabelledRegimeSample,
    MarketRegimeClassifier,
    RegimeConfig,
    aggregate_5m_to_15m,
    classify_market_regime,
    compute_atr_series,
    compute_efficiency_ratio,
    compute_true_ranges,
    detect_confirmed_swings,
    evaluate_regime_predictions,
)

IST = ZoneInfo("Asia/Kolkata")


def _bar(
    ts: datetime,
    o: str,
    h: str,
    l: str,
    c: str,
    *,
    tf: str = "5m",
    complete: bool = True,
) -> MarketBar:
    return MarketBar(
        symbol="NIFTY",
        exchange="NSE",
        timeframe=tf,
        timestamp=ts,
        open=Decimal(o),
        high=Decimal(h),
        low=Decimal(l),
        close=Decimal(c),
        volume=0,
        source="synthetic",
        is_complete=complete,
        volume_status=VOLUME_UNAVAILABLE,
    )


def _series_from_closes(
    closes: list[float],
    *,
    start: datetime | None = None,
    spread: float = 10.0,
    spreads: list[float] | None = None,
) -> list[MarketBar]:
    t0 = start or datetime(2026, 12, 21, 9, 15, tzinfo=IST)
    out: list[MarketBar] = []
    for i, c in enumerate(closes):
        o = closes[i - 1] if i > 0 else c - 2.0
        sp = spreads[i] if spreads is not None else spread
        hi = max(o, c) + sp / 2.0
        lo = min(o, c) - sp / 2.0
        out.append(
            _bar(
                t0 + timedelta(minutes=5 * i),
                f"{o:.2f}",
                f"{hi:.2f}",
                f"{lo:.2f}",
                f"{c:.2f}",
            )
        )
    return out


class A21FeatureAndTimeframeTests(unittest.TestCase):
    def test_01_true_range_atr_warmup_and_efficiency_ratio(self) -> None:
        bars = _series_from_closes([100, 102, 104, 106, 108, 110], spread=4.0)
        trs = compute_true_ranges(bars)
        self.assertEqual(len(trs), 6)
        self.assertEqual(trs[0], bars[0].high - bars[0].low)

        atr_series = compute_atr_series(bars, period=5)
        self.assertIsNone(atr_series[0])
        self.assertIsNone(atr_series[3])
        self.assertIsNotNone(atr_series[4])
        self.assertIsNotNone(atr_series[5])

        er = compute_efficiency_ratio(bars, lookback=5)
        self.assertEqual(er, Decimal("1.0000"))

        chop = _series_from_closes([100, 105, 100, 105, 100, 105], spread=2.0)
        er_chop = compute_efficiency_ratio(chop, lookback=5)
        self.assertEqual(er_chop, Decimal("0.2000"))

    def test_02_swing_detection_causal_and_non_repainting(self) -> None:
        # Clear HH/HL zigzag with 21 bars
        closes = [
            100, 105, 110, 106, 102,  # peak 110 at idx 2, trough 102 at idx 4
            108, 115, 120, 114, 109,  # peak 120 (HH) at idx 7, trough 109 (HL) at idx 9
            116, 124, 130, 125, 120,  # peak 130 (HH) at idx 12, trough 120 (HL) at idx 14
            126, 132, 136,
        ]
        bars = _series_from_closes(closes, spread=2.0)
        swings_full, struct_full = detect_confirmed_swings(bars, left_bars=2, right_bars=2)
        self.assertEqual(struct_full, SWING_HH_HL)

        # Non-repainting: prefix up to bar 12 has identical earlier confirmed swings
        swings_prefix, _ = detect_confirmed_swings(bars[:12], left_bars=2, right_bars=2)
        self.assertEqual(swings_prefix, swings_full[: len(swings_prefix)])

        # Insufficient bars
        swings_short, struct_short = detect_confirmed_swings(bars[:4], left_bars=2, right_bars=2)
        self.assertEqual(swings_short, ())
        self.assertEqual(struct_short, SWING_INSUFFICIENT)

    def test_03_15m_aggregation_skips_incomplete_and_preserves_ohlc(self) -> None:
        t0 = datetime(2026, 12, 21, 9, 15, tzinfo=IST)
        # 4 bars: first 3 form 09:15 15m bar, 4th (09:30) is incomplete 15m bucket
        bars = [
            _bar(t0, "100", "105", "98", "103"),
            _bar(t0 + timedelta(minutes=5), "103", "108", "101", "106"),
            _bar(t0 + timedelta(minutes=10), "106", "107", "104", "105"),
            _bar(t0 + timedelta(minutes=15), "105", "109", "104", "108"),
        ]
        agg = aggregate_5m_to_15m(bars)
        self.assertEqual(len(agg.bars_15m), 1)
        self.assertEqual(agg.incomplete_buckets_skipped, 1)
        b15 = agg.bars_15m[0]
        self.assertEqual(b15.timestamp, t0)
        self.assertEqual(b15.open, Decimal("100"))
        self.assertEqual(b15.high, Decimal("108"))
        self.assertEqual(b15.low, Decimal("98"))
        self.assertEqual(b15.close, Decimal("105"))


class A21ClassificationAndSafetyTests(unittest.TestCase):
    def test_04_trending_bullish_and_bearish_and_determinism(self) -> None:
        # 21 bars -> 7 complete 15m bars, rising zigzag HH/HL
        bull_closes = [
            25000, 25020, 25045, 25030, 25015,
            25040, 25075, 25105, 25085, 25065,
            25095, 25135, 25170, 25150, 25130,
            25165, 25205, 25245, 25225, 25210,
            25250,
        ]
        bull_bars = _series_from_closes(bull_closes, spread=8.0)
        now = bull_bars[-1].timestamp + timedelta(minutes=6)
        ctx1 = classify_market_regime(bull_bars, now=now)
        ctx2 = classify_market_regime(bull_bars, now=now)
        self.assertEqual(ctx1, ctx2)  # Deterministic
        self.assertEqual(ctx1.regime, REGIME_TRENDING_BULLISH)
        self.assertEqual(ctx1.timeframe_agreement, AGREEMENT_ALIGNED)
        self.assertEqual(ctx1.swing_structure, SWING_HH_HL)

        # Mirror bearish zigzag LH/LL
        bear_closes = [25500 - (c - 25000) for c in bull_closes]
        bear_bars = _series_from_closes(bear_closes, spread=8.0)
        ctx_bear = classify_market_regime(bear_bars, now=bear_bars[-1].timestamp + timedelta(minutes=6))
        self.assertEqual(ctx_bear.regime, REGIME_TRENDING_BEARISH)
        self.assertEqual(ctx_bear.swing_structure, SWING_LH_LL)

    def test_05_sideways_vol_expansion_vol_contraction_and_conflicting_timeframes(self) -> None:
        # Sideways range: low net move, steady spread
        side_closes = [25000 + (5 if i % 2 == 0 else -5) for i in range(21)]
        side_bars = _series_from_closes(side_closes, spread=10.0)
        ctx_side = classify_market_regime(side_bars, now=side_bars[-1].timestamp + timedelta(minutes=6))
        self.assertEqual(ctx_side.regime, REGIME_SIDEWAYS_RANGE)

        # Volatility expansion: narrow early spreads, wide recent spreads
        exp_spreads = [6.0] * 15 + [30.0] * 6
        exp_bars = _series_from_closes(side_closes, spreads=exp_spreads)
        ctx_exp = classify_market_regime(exp_bars, now=exp_bars[-1].timestamp + timedelta(minutes=6))
        self.assertEqual(ctx_exp.regime, REGIME_VOLATILITY_EXPANSION)
        self.assertEqual(ctx_exp.volatility_state, VOL_EXPANDING)

        # Volatility contraction: wide early spreads, narrow recent spreads
        con_spreads = [30.0] * 15 + [4.0] * 6
        con_bars = _series_from_closes(side_closes, spreads=con_spreads)
        ctx_con = classify_market_regime(con_bars, now=con_bars[-1].timestamp + timedelta(minutes=6))
        self.assertEqual(ctx_con.regime, REGIME_VOLATILITY_CONTRACTION)
        self.assertEqual(ctx_con.volatility_state, VOL_CONTRACTING)

        # Conflicting timeframes: 15m overall bearish, recent 5m strongly bullish
        conflict_closes = [
            25300, 25280, 25260, 25240, 25220, 25200, 25180, 25160, 25140, 25050,
            25000, 25005, 25010, 25015, 25020, 25025, 25030, 25035, 25040, 25045, 25050,
        ]
        conflict_bars = _series_from_closes(conflict_closes, spread=8.0)
        ctx_conf = classify_market_regime(
            conflict_bars, now=conflict_bars[-1].timestamp + timedelta(minutes=6)
        )
        self.assertEqual(ctx_conf.regime, REGIME_TRANSITIONAL_UNCERTAIN)
        self.assertEqual(ctx_conf.timeframe_agreement, AGREEMENT_CONFLICTING)

    def test_06_hysteresis_stale_separation_and_validation_interface(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())

        side_closes = [25000 + (5 if i % 2 == 0 else -5) for i in range(21)]
        side_bars = _series_from_closes(side_closes, spread=10.0)
        now_fresh = side_bars[-1].timestamp + timedelta(minutes=6)

        clf = MarketRegimeClassifier(RegimeConfig(persistence_bars=2))
        # First bar -> TRANSITIONAL_UNCERTAIN while awaiting 2-bar confirmation
        c1 = clf.classify(side_bars, now=now_fresh)
        self.assertEqual(c1.candidate_regime, REGIME_SIDEWAYS_RANGE)
        self.assertEqual(c1.confirmed_regime, REGIME_TRANSITIONAL_UNCERTAIN)
        # Second bar -> confirmed SIDEWAYS_RANGE
        c2 = clf.classify(side_bars, now=now_fresh)
        self.assertEqual(c2.confirmed_regime, REGIME_SIDEWAYS_RANGE)

        # Stale data bypasses hysteresis IMMEDIATELY and separates historical_bias from current regime
        bull_closes = [25000 + 15 * i for i in range(21)]
        bull_bars = _series_from_closes(bull_closes, spread=6.0)
        stale_now = bull_bars[-1].timestamp + timedelta(minutes=20)
        c_stale = clf.classify(bull_bars, now=stale_now)
        self.assertEqual(c_stale.regime, REGIME_UNKNOWN_STALE_OR_UNAVAILABLE)
        self.assertEqual(c_stale.confirmed_regime, REGIME_UNKNOWN_STALE_OR_UNAVAILABLE)
        self.assertEqual(c_stale.historical_bias, "BULLISH")

        # Forming/incomplete candle rejected -> UNKNOWN_STALE_OR_UNAVAILABLE
        bad_bars = list(side_bars[:-1]) + [
            _bar(side_bars[-1].timestamp, "25000", "25005", "24995", "25000", complete=False)
        ]
        c_bad = clf.classify(bad_bars, now=now_fresh)
        self.assertEqual(c_bad.regime, REGIME_UNKNOWN_STALE_OR_UNAVAILABLE)

        # Labelled historical validation interface
        samples = [
            LabelledRegimeSample(
                eval_time=side_bars[-1].timestamp + timedelta(minutes=5),
                reference_regime=REGIME_SIDEWAYS_RANGE,
            )
        ]
        metrics = evaluate_regime_predictions(
            side_bars, samples, config=RegimeConfig(persistence_bars=1), reference_labels_verified=False
        )
        self.assertEqual(metrics.total_samples, 1)
        self.assertFalse(metrics.reference_labels_verified)
        self.assertEqual(metrics.precision_by_regime.get(REGIME_SIDEWAYS_RANGE), 1.0)


if __name__ == "__main__":
    unittest.main()
