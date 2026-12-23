"""Regression tests for the Historical NIFTY Decision Engine Validation Harness."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
import os
from pathlib import Path
import unittest
from zoneinfo import ZoneInfo

from src.desk_ops.decision_validation_harness import (
    replay_historical_decisions,
    run_data_quality_validation,
    verify_replay_determinism,
)
from src.desk_ops.ops_bars_reader import read_ops_completed_bars
from src.desk_ops.trade_decision_engine import (
    DECISION_DATA_UNAVAILABLE,
    DECISION_QUALIFIED,
    DECISION_REJECTED,
    DECISION_WAIT,
)
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.market_data.models import MarketBar

IST = ZoneInfo("Asia/Kolkata")
REPO_ROOT = Path(__file__).resolve().parents[1]
DESK_CONFIG_PATH = REPO_ROOT / "config" / "operator" / "desk_config.json"


def _bar(ts: datetime, tf: str, o: float, h: float, l: float, c: float) -> MarketBar:
    return MarketBar(
        symbol="NIFTY",
        exchange="NSE",
        timeframe=tf,
        timestamp=ts,
        open=Decimal(f"{o:.2f}"),
        high=Decimal(f"{h:.2f}"),
        low=Decimal(f"{l:.2f}"),
        close=Decimal(f"{c:.2f}"),
        volume=0,
        source="historical_fixture",
        is_complete=True,
        volume_status="UNAVAILABLE",
    )


def _multi_regime_series() -> tuple[list[MarketBar], list[MarketBar]]:
    """Construct chronological multi-regime 5m & 1m bars: bullish -> sideways -> bearish -> reversal."""
    t0 = datetime(2026, 12, 18, 9, 15, 0, tzinfo=IST)
    closes_5m: list[float] = []
    px = 25700.0
    # 16 bars bullish (+3/bar)
    for _ in range(16):
        px += 3.0
        closes_5m.append(px)
    # 14 bars sideways/range-bound
    for i in range(14):
        closes_5m.append(px + (1.0 if i % 2 == 0 else -1.0))
    # 16 bars bearish (-3/bar)
    for _ in range(16):
        px -= 3.0
        closes_5m.append(px)
    # 10 bars bullish reversal (+3.5/bar)
    for _ in range(10):
        px += 3.5
        closes_5m.append(px)

    bars_5m: list[MarketBar] = []
    bars_1m: list[MarketBar] = []
    prev_c = 25700.0
    for idx, c in enumerate(closes_5m):
        ts5 = t0 + timedelta(minutes=5 * idx)
        hi = max(prev_c, c) + 2.0
        lo = min(prev_c, c) - 2.0
        bars_5m.append(_bar(ts5, "5m", prev_c, hi, lo, c))
        for m in range(5):
            ts1 = ts5 + timedelta(minutes=m)
            sub_o = prev_c + (c - prev_c) * (m / 5.0)
            sub_c = prev_c + (c - prev_c) * ((m + 1) / 5.0)
            bars_1m.append(_bar(ts1, "1m", sub_o, max(sub_o, sub_c) + 0.5, min(sub_o, sub_c) - 0.5, sub_c))
        prev_c = c
    return bars_1m, bars_5m


class HistoricalDecisionValidationTests(unittest.TestCase):
    def test_01_safety_gates_remain_disabled(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())

    def test_02_multi_regime_chronological_replay_and_no_lookahead(self) -> None:
        b1, b5 = _multi_regime_series()
        summary = replay_historical_decisions(b1, b5, desk_config_path=DESK_CONFIG_PATH)
        self.assertEqual(summary.total_evaluations, len(b5) - 11)
        self.assertGreaterEqual(len(summary.regimes_observed), 2)
        self.assertGreater(summary.regime_transitions, 0)
        self.assertIn(DECISION_QUALIFIED, summary.decision_counts)
        self.assertIn(DECISION_WAIT, summary.decision_counts)
        self.assertEqual(summary.risk_outcomes.get("APPROVED", 0), summary.total_evaluations)

        # Mutating future bars after bar #20 must NOT alter decisions for bars <= #20
        b5_mut = list(b5)
        b1_mut = list(b1)
        for i in range(25, len(b5_mut)):
            b5_mut[i] = _bar(b5_mut[i].timestamp, "5m", 24000.0, 24010.0, 23990.0, 24000.0)
        summary_mut = replay_historical_decisions(b1_mut, b5_mut, desk_config_path=DESK_CONFIG_PATH)
        for step_a, step_b in zip(summary.steps[:10], summary_mut.steps[:10]):
            self.assertEqual(step_a.decision_id, step_b.decision_id)
            self.assertEqual(step_a.final_decision, step_b.final_decision)

    def test_03_determinism_and_reproducibility(self) -> None:
        b1, b5 = _multi_regime_series()
        self.assertTrue(verify_replay_determinism(b1, b5, desk_config_path=DESK_CONFIG_PATH))

    def test_04_data_quality_and_volatility_rejections(self) -> None:
        b1, b5 = _multi_regime_series()
        res = run_data_quality_validation(
            desk_config_path=DESK_CONFIG_PATH,
            bars_1m=b1,
            bars_5m=b5,
        )
        self.assertEqual(res["stale_5m"].final_decision, DECISION_REJECTED)
        self.assertEqual(res["incomplete_5m"].final_decision, DECISION_DATA_UNAVAILABLE)
        self.assertEqual(res["invalid_symbol"].final_decision, DECISION_REJECTED)
        self.assertEqual(res["high_volatility"].final_decision, DECISION_REJECTED)

    @unittest.skipUnless(os.environ.get("NIFTY_OPS_DSN", "").strip(), "Live NIFTY_OPS_DSN not configured")
    def test_05_postgres_historical_5day_replay(self) -> None:
        r1 = read_ops_completed_bars(timeframe="1m", limit=5000)
        r5 = read_ops_completed_bars(timeframe="5m", limit=5000)
        self.assertTrue(bool(r1.bars) and bool(r5.bars))
        summary = replay_historical_decisions(
            r1.bars,
            r5.bars,
            desk_config_path=DESK_CONFIG_PATH,
            source_label="POSTGRES_NIFTY_OPS (2026-12-14..2026-12-18)",
        )
        self.assertGreaterEqual(summary.total_evaluations, 300)
        self.assertGreater(summary.regime_transitions, 0)
        self.assertTrue(verify_replay_determinism(r1.bars, r5.bars, desk_config_path=DESK_CONFIG_PATH))


if __name__ == "__main__":
    unittest.main()
