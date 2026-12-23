"""QORVEX A2.2: Historical Market Regime Validation tests."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
import unittest
from zoneinfo import ZoneInfo

from src.execution import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.market_data.models import VOLUME_UNAVAILABLE, MarketBar
from src.market_regime import (
    LABEL_PROVISIONAL,
    LABEL_UNLABELLED,
    LABEL_VERIFIED,
    REGIME_SIDEWAYS_RANGE,
    REGIME_TRENDING_BULLISH,
    REGIME_UNKNOWN_STALE_OR_UNAVAILABLE,
    LabelledRegimeSample,
    RegimeConfig,
    aggregate_5m_to_15m,
    classify_market_regime,
    derive_provisional_reference_labels,
    evaluate_regime_predictions,
    load_pg_nifty_5m_bars,
    run_historical_regime_validation,
)
from src.monitoring.nifty_ops_connection import connect_nifty_ops

IST = ZoneInfo("Asia/Kolkata")


def _bar(ts: datetime, close: float, *, spread: float = 8.0, complete: bool = True) -> MarketBar:
    o = close - 1.0
    hi = max(o, close) + spread / 2.0
    lo = min(o, close) - spread / 2.0
    return MarketBar(
        symbol="NIFTY",
        exchange="NSE",
        timeframe="5m",
        timestamp=ts,
        open=Decimal(f"{o:.2f}"),
        high=Decimal(f"{hi:.2f}"),
        low=Decimal(f"{lo:.2f}"),
        close=Decimal(f"{close:.2f}"),
        volume=0,
        source="synthetic",
        is_complete=complete,
        volume_status=VOLUME_UNAVAILABLE,
    )


class A22HistoricalValidationTests(unittest.TestCase):
    def test_01_zero_lookahead_and_verified_vs_provisional_separation(self) -> None:
        t0 = datetime(2026, 12, 21, 9, 15, tzinfo=IST)
        bars = [_bar(t0 + timedelta(minutes=5 * i), 25000 + (5 if i % 2 == 0 else -5)) for i in range(25)]
        eval_t = bars[20].timestamp + timedelta(minutes=5, seconds=1)
        samples_prov = [
            LabelledRegimeSample(eval_time=eval_t, reference_regime=REGIME_SIDEWAYS_RANGE, label_status=LABEL_PROVISIONAL),
            LabelledRegimeSample(eval_time=eval_t + timedelta(minutes=5), reference_regime=REGIME_SIDEWAYS_RANGE, label_status=LABEL_UNLABELLED),
        ]
        m1 = evaluate_regime_predictions(bars, samples_prov, config=RegimeConfig(persistence_bars=1))
        # Mutating bars AFTER eval_t + 5m must NOT change predictions at or before eval_t + 5m
        mutated_bars = bars[:22] + [_bar(bars[22].timestamp, 29999.0), _bar(bars[23].timestamp, 20000.0), _bar(bars[24].timestamp, 28000.0)]
        m2 = evaluate_regime_predictions(mutated_bars, samples_prov, config=RegimeConfig(persistence_bars=1))
        self.assertEqual(m1, m2)
        self.assertEqual(m1.provisional_label_count, 1)
        self.assertEqual(m1.unlabelled_count, 1)
        self.assertEqual(m1.verified_label_count, 0)
        self.assertFalse(m1.reference_labels_verified)

        # Only all-VERIFIED samples set reference_labels_verified=True
        samples_ver = [
            LabelledRegimeSample(eval_time=eval_t, reference_regime=REGIME_SIDEWAYS_RANGE, label_status=LABEL_VERIFIED)
        ]
        mv = evaluate_regime_predictions(
            bars, samples_ver, config=RegimeConfig(persistence_bars=1), reference_labels_verified=True
        )
        self.assertTrue(mv.reference_labels_verified)
        self.assertEqual(mv.verified_label_count, 1)

    def test_02_session_alignment_never_crosses_dates_or_missing_bars(self) -> None:
        # Day 1 ends at 15:25 (only 1 bar in 15:15 bucket), Day 2 starts at 09:15 (3 complete bars)
        d1 = datetime(2026, 12, 17, 15, 25, tzinfo=IST)
        d2 = datetime(2026, 12, 18, 9, 15, tzinfo=IST)
        bars = [
            _bar(d1, 25000.0),
            _bar(d2, 25010.0),
            _bar(d2 + timedelta(minutes=5), 25020.0),
            _bar(d2 + timedelta(minutes=10), 25030.0),
        ]
        agg = aggregate_5m_to_15m(bars)
        self.assertEqual(len(agg.bars_15m), 1)
        self.assertEqual(agg.incomplete_buckets_skipped, 1)
        self.assertEqual(agg.bars_15m[0].timestamp, d2)

    def test_03_difficult_conditions_fail_closed(self) -> None:
        t0 = datetime(2026, 12, 21, 9, 15, tzinfo=IST)
        bars = [_bar(t0 + timedelta(minutes=5 * i), 25000 + 10 * i) for i in range(21)]
        # Stale
        self.assertEqual(
            classify_market_regime(bars, now=bars[-1].timestamp + timedelta(minutes=20)).regime,
            REGIME_UNKNOWN_STALE_OR_UNAVAILABLE,
        )
        # Insufficient
        self.assertEqual(
            classify_market_regime(bars[:10], now=bars[9].timestamp + timedelta(minutes=6)).regime,
            REGIME_UNKNOWN_STALE_OR_UNAVAILABLE,
        )
        # Incomplete forming candle
        bad = bars[:-1] + [_bar(bars[-1].timestamp, 25200.0, complete=False)]
        self.assertEqual(
            classify_market_regime(bad, now=bars[-1].timestamp + timedelta(minutes=6)).regime,
            REGIME_UNKNOWN_STALE_OR_UNAVAILABLE,
        )

    def test_04_real_postgres_nifty_ops_reproducible_validation(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())
        bars = load_pg_nifty_5m_bars(connect_nifty_ops, start_date="2026-12-14", end_date="2026-12-18")
        self.assertEqual(len(bars), 375)
        agg = aggregate_5m_to_15m(bars)
        self.assertEqual(len(agg.bars_15m), 125)
        self.assertEqual(agg.incomplete_buckets_skipped, 0)
        self.assertEqual(agg.invalid_buckets_skipped, 0)

        m1 = run_historical_regime_validation(bars)
        m2 = run_historical_regime_validation(bars)
        self.assertEqual(m1, m2)
        self.assertEqual(m1.provisional_label_count, 285)
        self.assertEqual(m1.verified_label_count, 0)
        self.assertFalse(m1.reference_labels_verified)
        self.assertEqual(m1.false_directional_classifications, 0)


if __name__ == "__main__":
    unittest.main()
