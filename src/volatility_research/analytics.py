"""Reproducible India VIX, NIFTY realised volatility, and validation analytics."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Sequence

from .models import (
    VIX_ELEVATED,
    VIX_LOW,
    VIX_NORMAL,
    VIX_SHOCK,
    VIX_UNAVAILABLE,
    ChronologicalValidationReport,
    CombinedVolatilityPoint,
    OhlcBar,
    RealisedVolatilityPoint,
    VixAnalyticsPoint,
    VixObservation,
    VolatilityValidationError,
)


def _parse_dt(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts.strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def classify_vix_regime(vix_level: float, *, pct_change: float | None = None, shock_pct_threshold: float = 15.0) -> tuple[str, bool]:
    """Classify VIX level and single-step shock without trading authority."""
    is_shock = vix_level >= 28.0 or (pct_change is not None and pct_change >= shock_pct_threshold)
    if is_shock:
        return VIX_SHOCK, True
    if vix_level < 13.0:
        return VIX_LOW, False
    if vix_level < 20.0:
        return VIX_NORMAL, False
    return VIX_ELEVATED, False


def analyze_vix_series(
    observations: Sequence[VixObservation],
    *,
    rolling_window: int = 5,
    shock_pct_threshold: float = 15.0,
) -> list[VixAnalyticsPoint]:
    """Compute VIX level, changes, rolling changes, and regime classification."""
    if rolling_window < 1:
        raise VolatilityValidationError("rolling_window must be >= 1")
    ordered = sorted(observations, key=lambda o: _parse_dt(o.observation_timestamp))
    out: list[VixAnalyticsPoint] = []
    for idx, obs in enumerate(ordered):
        lvl = float(obs.vix_value)
        abs_chg: float | None = None
        pct_chg: float | None = None
        roll_chg: float | None = None
        if idx > 0:
            prev = float(ordered[idx - 1].vix_value)
            abs_chg = round(lvl - prev, 4)
            if prev > 0:
                pct_chg = round(((lvl - prev) / prev) * 100.0, 4)
        if idx >= rolling_window:
            base = float(ordered[idx - rolling_window].vix_value)
            roll_chg = round(lvl - base, 4)
        regime, is_shock = classify_vix_regime(
            lvl, pct_change=pct_chg, shock_pct_threshold=shock_pct_threshold
        )
        out.append(
            VixAnalyticsPoint(
                timestamp=obs.observation_timestamp,
                vix_level=round(lvl, 4),
                abs_change=abs_chg,
                pct_change=pct_chg,
                rolling_change=roll_chg,
                regime=regime,
                is_shock=is_shock,
                data_classification=obs.data_classification,
            )
        )
    return out


def compute_realised_volatility(
    bars: Sequence[OhlcBar],
    *,
    window: int = 14,
    trading_days_per_year: int = 252,
    bars_per_day: int = 1,
) -> list[RealisedVolatilityPoint]:
    """Compute rolling & annualised NIFTY realised volatility, ATR, and vol state."""
    if window < 2:
        raise VolatilityValidationError("Realised volatility window must be >= 2")
    if trading_days_per_year <= 0 or bars_per_day <= 0:
        raise VolatilityValidationError("Annualisation parameters must be positive")

    ordered = sorted(bars, key=lambda b: _parse_dt(b.timestamp))
    for b in ordered:
        if b.high < max(b.open, b.close) or b.low > min(b.open, b.close) or b.low > b.high or b.close <= 0:
            raise VolatilityValidationError(f"Invalid OHLC bar at {b.timestamp}")

    ann_factor = math.sqrt(trading_days_per_year * bars_per_day)
    assumption = f"sqrt({trading_days_per_year} * {bars_per_day})"

    log_rets: list[float | None] = [None]
    true_ranges: list[float] = []
    for idx, b in enumerate(ordered):
        h, l, c = float(b.high), float(b.low), float(b.close)
        if idx == 0:
            true_ranges.append(h - l)
        else:
            prev_c = float(ordered[idx - 1].close)
            log_rets.append(math.log(c / prev_c) * 100.0 if prev_c > 0 else None)
            true_ranges.append(max(h - l, abs(h - prev_c), abs(l - prev_c)))

    out: list[RealisedVolatilityPoint] = []
    prev_ann_vols: list[float] = []
    for idx, b in enumerate(ordered):
        c = float(b.close)
        intraday_rng_pct = round(((float(b.high) - float(b.low)) / c) * 100.0, 4)

        rolling_vol: float | None = None
        ann_vol: float | None = None
        atr_val: float | None = None
        atr_pct: float | None = None

        if idx >= window:
            win_rets = [r for r in log_rets[idx - window + 1 : idx + 1] if r is not None]
            if len(win_rets) == window:
                mean = sum(win_rets) / len(win_rets)
                var = sum((x - mean) ** 2 for x in win_rets) / (len(win_rets) - 1)
                rolling_vol = round(math.sqrt(var), 4)
                ann_vol = round(rolling_vol * ann_factor, 4)

            win_tr = true_ranges[idx - window + 1 : idx + 1]
            atr_val = round(sum(win_tr) / len(win_tr), 4)
            atr_pct = round((atr_val / c) * 100.0, 4)

        vol_state = "UNAVAILABLE"
        if ann_vol is not None:
            if len(prev_ann_vols) >= 3:
                baseline = sum(prev_ann_vols[-5:]) / len(prev_ann_vols[-5:])
                if ann_vol > baseline * 1.15:
                    vol_state = "EXPANDING"
                elif ann_vol < baseline * 0.85:
                    vol_state = "CONTRACTING"
                else:
                    vol_state = "STABLE"
            else:
                vol_state = "STABLE"
            prev_ann_vols.append(ann_vol)

        out.append(
            RealisedVolatilityPoint(
                timestamp=b.timestamp,
                close=c,
                rolling_realised_vol_pct=rolling_vol,
                annualised_realised_vol_pct=ann_vol,
                atr=atr_val,
                atr_pct=atr_pct,
                intraday_range_pct=intraday_rng_pct,
                vol_state=vol_state,
                annualisation_assumption=assumption,
            )
        )
    return out


def align_vix_and_realised(
    vix_points: Sequence[VixAnalyticsPoint],
    realised_points: Sequence[RealisedVolatilityPoint],
    bars: Sequence[OhlcBar],
) -> list[CombinedVolatilityPoint]:
    """Align India VIX (implied) and NIFTY realised volatility on exact timestamps."""
    vix_by_ts = {p.timestamp: p for p in vix_points}
    ordered_bars = sorted(bars, key=lambda b: _parse_dt(b.timestamp))
    bar_ret_by_ts: dict[str, float | None] = {}
    for idx, b in enumerate(ordered_bars):
        if idx == 0:
            bar_ret_by_ts[b.timestamp] = None
        else:
            prev_c = float(ordered_bars[idx - 1].close)
            curr_c = float(b.close)
            bar_ret_by_ts[b.timestamp] = round(((curr_c - prev_c) / prev_c) * 100.0, 4) if prev_c > 0 else None

    combined: list[CombinedVolatilityPoint] = []
    for rp in realised_points:
        vp = vix_by_ts.get(rp.timestamp)
        spread: float | None = None
        if vp is not None and rp.annualised_realised_vol_pct is not None:
            spread = round(vp.vix_level - rp.annualised_realised_vol_pct, 4)
        combined.append(
            CombinedVolatilityPoint(
                timestamp=rp.timestamp,
                vix_level=vp.vix_level if vp else None,
                vix_pct_change=vp.pct_change if vp else None,
                nifty_return_pct=bar_ret_by_ts.get(rp.timestamp),
                annualised_realised_vol_pct=rp.annualised_realised_vol_pct,
                implied_minus_realised_pct=spread,
                vix_regime=vp.regime if vp else VIX_UNAVAILABLE,
                realised_vol_state=rp.vol_state,
            )
        )
    return combined


def _pearson_corr(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    if len(xs) != len(ys) or len(xs) < 3:
        return None
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - mx) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - my) ** 2 for y in ys))
    if den_x == 0 or den_y == 0:
        return None
    return round(num / (den_x * den_y), 4)


def run_chronological_validation(
    combined: Sequence[CombinedVolatilityPoint],
    *,
    train_fraction: float = 0.6,
) -> ChronologicalValidationReport:
    """Evaluate volatility persistence, expansion->forward-move, and VIX-return correlation chronologically."""
    if not (0.1 < train_fraction < 0.9):
        raise VolatilityValidationError("train_fraction must be between 0.1 and 0.9")

    n = len(combined)
    if n < 6:
        return ChronologicalValidationReport(
            sample_size=n,
            observation_period="INSUFFICIENT_DATA",
            methodology="Chronological train/out-of-sample split (no look-ahead)",
            in_sample_results={"status": "INSUFFICIENT_DATA"},
            out_of_sample_results={"status": "INSUFFICIENT_DATA"},
            limitations=["Fewer than 6 aligned observations available."],
        )

    split = max(3, min(n - 3, int(n * train_fraction)))
    train = combined[:split]
    oos = combined[split:]

    def _summarize(segment: Sequence[CombinedVolatilityPoint]) -> dict[str, float | int | str | None]:
        # 1. Low-vol persistence: P(t+1 is LOW_VOLATILITY | t is LOW_VOLATILITY)
        low_total = 0
        low_persist = 0
        exp_fwd_abs: list[float] = []
        non_exp_fwd_abs: list[float] = []
        vix_chgs: list[float] = []
        nifty_rets: list[float] = []
        spreads: list[float] = []

        for idx, pt in enumerate(segment):
            if pt.vix_pct_change is not None and pt.nifty_return_pct is not None:
                vix_chgs.append(pt.vix_pct_change)
                nifty_rets.append(pt.nifty_return_pct)
            if pt.implied_minus_realised_pct is not None:
                spreads.append(pt.implied_minus_realised_pct)

            if idx + 1 < len(segment):
                nxt = segment[idx + 1]
                if pt.vix_regime == VIX_LOW:
                    low_total += 1
                    if nxt.vix_regime == VIX_LOW:
                        low_persist += 1
                if nxt.nifty_return_pct is not None:
                    if pt.realised_vol_state == "EXPANDING":
                        exp_fwd_abs.append(abs(nxt.nifty_return_pct))
                    elif pt.realised_vol_state in {"CONTRACTING", "STABLE"}:
                        non_exp_fwd_abs.append(abs(nxt.nifty_return_pct))

        return {
            "count": len(segment),
            "low_vol_persistence": round(low_persist / low_total, 4) if low_total > 0 else None,
            "expanding_next_abs_ret_pct": round(sum(exp_fwd_abs) / len(exp_fwd_abs), 4) if exp_fwd_abs else None,
            "non_expanding_next_abs_ret_pct": round(sum(non_exp_fwd_abs) / len(non_exp_fwd_abs), 4) if non_exp_fwd_abs else None,
            "vix_chg_vs_nifty_ret_corr": _pearson_corr(vix_chgs, nifty_rets),
            "mean_implied_minus_realised_pct": round(sum(spreads) / len(spreads), 4) if spreads else None,
        }

    period = f"{combined[0].timestamp} -> {combined[-1].timestamp}"
    return ChronologicalValidationReport(
        sample_size=n,
        observation_period=period,
        methodology=f"Chronological split ({split} in-sample / {n - split} out-of-sample), zero look-ahead.",
        in_sample_results=_summarize(train),
        out_of_sample_results=_summarize(oos),
        limitations=[
            "Implied volatility (India VIX) and realised volatility measure different horizons and must not be conflated.",
            "Results depend on sample length and authorised VIX availability; no trading authority is implied.",
        ],
    )
