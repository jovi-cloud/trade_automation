"""Reproducible historical validation runner for Market Regime Intelligence v1 (A2.2).

Reads genuine completed 5m NIFTY bars from PostgreSQL (or supplied bars), derives
explicitly PROVISIONAL reference labels via an independent market-structure rule
(never claiming VERIFIED human ground truth), and evaluates chronological
out-of-sample performance without look-ahead bias.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Sequence
from zoneinfo import ZoneInfo

from src.market_data.models import VOLUME_AVAILABLE, VOLUME_UNAVAILABLE, MarketBar
from src.market_regime.classifier import _bar_completion
from src.market_regime.models import (
    REGIME_SIDEWAYS_RANGE,
    REGIME_TRANSITIONAL_UNCERTAIN,
    REGIME_TRENDING_BEARISH,
    REGIME_TRENDING_BULLISH,
    REGIME_VOLATILITY_CONTRACTION,
    REGIME_VOLATILITY_EXPANSION,
    RegimeConfig,
)
from src.market_regime.validation import (
    LABEL_PROVISIONAL,
    LabelledRegimeSample,
    RegimeValidationMetrics,
    evaluate_regime_predictions,
)

IST = ZoneInfo("Asia/Kolkata")


def load_pg_nifty_5m_bars(
    connect_fn,
    *,
    start_date: str,
    end_date: str,
) -> tuple[MarketBar, ...]:
    """Read-only fetch of completed 5m NIFTY bars between IST dates (inclusive)."""
    with connect_fn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT bar_time::timestamptz, open, high, low, close, volume, source, is_complete, volume_status
            FROM market_bars
            WHERE symbol = %s
              AND timeframe = %s
              AND is_complete = true
              AND (bar_time::timestamptz AT TIME ZONE 'Asia/Kolkata')::date >= %s::date
              AND (bar_time::timestamptz AT TIME ZONE 'Asia/Kolkata')::date <= %s::date
            ORDER BY bar_time::timestamptz ASC
            """,
            ("NIFTY", "5m", start_date, end_date),
        )
        rows = cur.fetchall()

    out: list[MarketBar] = []
    for bt, o, h, l, c, v, src, comp, vstat in rows:
        ts_ist = bt.astimezone(IST)
        out.append(
            MarketBar(
                symbol="NIFTY",
                exchange="NSE",
                timeframe="5m",
                timestamp=ts_ist,
                open=Decimal(str(o)),
                high=Decimal(str(h)),
                low=Decimal(str(l)),
                close=Decimal(str(c)),
                volume=int(v or 0),
                source=str(src or "postgres"),
                is_complete=bool(comp),
                volume_status=VOLUME_AVAILABLE if str(vstat) == VOLUME_AVAILABLE else VOLUME_UNAVAILABLE,
            )
        )
    return tuple(out)


def derive_provisional_reference_labels(
    bars_5m: Sequence[MarketBar],
    *,
    window: int = 12,
    start_index: int = 18,
) -> tuple[LabelledRegimeSample, ...]:
    """Independent market-structure reference labeller (tagged PROVISIONAL).

    Uses centered/window net return, directional bar consistency, and bar-range
    expansion vs baseline median range. Explicitly marked PROVISIONAL (not
    human-verified ground truth).
    """
    if len(bars_5m) <= start_index:
        return ()
    samples: list[LabelledRegimeSample] = []
    for i in range(start_index, len(bars_5m)):
        win = bars_5m[max(0, i - window + 1) : i + 1]
        base = bars_5m[max(0, i - 24) : max(1, i - 5)]
        net_pct = (win[-1].close - win[0].open) / win[0].open * Decimal("100")
        ranges_win = [b.high - b.low for b in win[-5:]]
        ranges_base = sorted(b.high - b.low for b in base)
        med_range = ranges_base[len(ranges_base) // 2] if ranges_base else Decimal("1")
        avg_recent_range = sum(ranges_win, Decimal("0")) / Decimal(len(ranges_win))
        range_ratio = (avg_recent_range / med_range) if med_range > 0 else Decimal("1")

        # Directional consistency across window bars
        up_bars = sum(1 for b in win if b.close > b.open)
        dn_bars = sum(1 for b in win if b.close < b.open)

        if net_pct >= Decimal("0.20") and up_bars >= int(len(win) * 0.6):
            lbl = REGIME_TRENDING_BULLISH
        elif net_pct <= Decimal("-0.20") and dn_bars >= int(len(win) * 0.6):
            lbl = REGIME_TRENDING_BEARISH
        elif range_ratio >= Decimal("1.40") and abs(net_pct) < Decimal("0.20"):
            lbl = REGIME_VOLATILITY_EXPANSION
        elif range_ratio <= Decimal("0.70") and abs(net_pct) < Decimal("0.15"):
            lbl = REGIME_VOLATILITY_CONTRACTION
        elif abs(net_pct) < Decimal("0.12"):
            lbl = REGIME_SIDEWAYS_RANGE
        else:
            lbl = REGIME_TRANSITIONAL_UNCERTAIN

        samples.append(
            LabelledRegimeSample(
                eval_time=_bar_completion(bars_5m[i]) + timedelta(seconds=1),
                reference_regime=lbl,
                label_status=LABEL_PROVISIONAL,
            )
        )
    return tuple(samples)


def run_historical_regime_validation(
    bars_5m: Sequence[MarketBar],
    *,
    config: RegimeConfig = RegimeConfig(),
) -> RegimeValidationMetrics:
    """Run chronological causal validation per IST session against provisional labels."""
    by_date: dict[object, list[MarketBar]] = {}
    for b in bars_5m:
        by_date.setdefault(b.timestamp.astimezone(IST).date(), []).append(b)

    all_samples: list[LabelledRegimeSample] = []
    for d in sorted(by_date.keys()):
        sess_bars = by_date[d]
        all_samples.extend(derive_provisional_reference_labels(sess_bars))

    return evaluate_regime_predictions(
        bars_5m,
        all_samples,
        config=config,
        reference_labels_verified=False,
    )
