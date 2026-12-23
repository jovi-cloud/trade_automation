"""Descriptive market-behaviour analyses (descriptive.m33.v1). Statistics only; no hypothesis tests.

Every table is reported for the whole sample and for the DISCOVERY / CONFIRMATION / HOLDOUT periods so
that stability over time is visible. Variance ratios use the autocorrelation form
VR(q) = 1 + 2 * sum_{k<q} (1 - k/q) * rho_k on within-session 5-minute returns.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .evaluation import PERIOD_NAMES, Periods
from .frame import MarketFrame
from .library import B_HOUR, B_OR30, Context, _norm_range, _random_walk_extreme_null, kmeans_regimes
from .stats import autocorr_grouped, moments, run_lengths, transition_matrix

DESCRIPTIVE_VERSION = "descriptive.m33.v1"


def _periods(frame: MarketFrame, periods: Periods) -> dict[str, slice]:
    b = periods.bounds
    out = {"ALL": slice(0, frame.S)}
    out.update({n: slice(a, z) for n, a, z in zip(PERIOD_NAMES, b[:-1], b[1:])})
    return out


def _r(x, nd=6):
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


def distributions(f: MarketFrame, periods: Periods) -> dict[str, Any]:
    out = {}
    for name, sl in _periods(f, periods).items():
        out[name] = {"bar_return_pct": moments(f.ret[sl, 1:].ravel()), "first_bar_return_pct": moments(f.ret[sl, 0]),
                     "gap_pct": moments(f.gap_pct[sl]), "open_to_close_pct": moments(f.s_ret_oc[sl]),
                     "close_to_close_pct": moments(f.s_ret_cc[sl]), "session_range_pct": moments(f.s_range_pct[sl])}
    return out


def memory(f: MarketFrame, periods: Periods) -> dict[str, Any]:
    out = {}
    r = f.ret.copy()
    r[:, 0] = np.nan
    for name, sl in _periods(f, periods).items():
        ac = autocorr_grouped(r[sl], range(1, 13))
        aac = autocorr_grouped(np.abs(r[sl]), (1, 2, 3, 6, 12, 24, 48))
        vr = {q: _r(1 + 2 * sum((1 - k / q) * ac[k] for k in range(1, q))) for q in (3, 6, 12)}
        out[name] = {"return_autocorrelation": {k: _r(v) for k, v in ac.items()},
                     "abs_return_autocorrelation": {k: _r(v) for k, v in aac.items()}, "variance_ratio": vr,
                     "approx_se_rho": _r(1 / np.sqrt(np.isfinite(r[sl]).sum()))}
    return out


def intraday_profile(f: MarketFrame, periods: Periods) -> dict[str, Any]:
    out = {}
    times = [f"{9 + (15 + 5 * b) // 60:02d}:{(15 + 5 * b) % 60:02d}" for b in range(f.B)]
    for name, sl in _periods(f, periods).items():
        r = f.ret[sl]
        out[name] = {"bar_open_time": times,
                     "mean_return_pct": [_r(v) for v in np.nanmean(r, axis=0)],
                     "mean_abs_return_pct": [_r(v) for v in np.nanmean(np.abs(r), axis=0)],
                     "share_positive": [_r(v, 4) for v in np.mean(r > 0, axis=0)],
                     "mean_range_atr": [_r(v, 4) for v in np.nanmean((f.rng / f.atr)[sl], axis=0)]}
    return out


def extremes_timing(f: MarketFrame, periods: Periods) -> dict[str, Any]:
    segs = f.segments()
    names = list(dict.fromkeys(segs.tolist()))
    rng = np.random.default_rng(20261222)
    path = np.concatenate([np.zeros((100_000, 1)), np.cumsum(rng.standard_normal((100_000, f.B)), axis=1)], axis=1)
    hi_null = np.minimum(path[:, 1:].argmax(axis=1), f.B - 1)
    null = {s: _r(np.mean(np.isin(hi_null, np.flatnonzero(segs == s))), 4) for s in names}
    out = {"random_walk_share_by_segment": null,
           "random_walk_p_extreme_in_opening_30m": _r(_random_walk_extreme_null(f.B, B_OR30), 4)}
    for name, sl in _periods(f, periods).items():
        hi_t, lo_t = f.h[sl].argmax(axis=1), f.l[sl].argmin(axis=1)
        out[name] = {"high_share_by_segment": {s: _r(np.mean(segs[hi_t] == s), 4) for s in names},
                     "low_share_by_segment": {s: _r(np.mean(segs[lo_t] == s), 4) for s in names},
                     "either_extreme_in_opening_30m": _r(np.mean((hi_t < B_OR30) | (lo_t < B_OR30)), 4),
                     "either_extreme_in_last_30m": _r(np.mean((hi_t >= f.B - 6) | (lo_t >= f.B - 6)), 4),
                     "high_slot_histogram": np.bincount(hi_t, minlength=f.B).tolist(),
                     "low_slot_histogram": np.bincount(lo_t, minlength=f.B).tolist()}
    return out


def regimes(f: MarketFrame, periods: Periods, ctx: Context) -> dict[str, Any]:
    nr = _norm_range(f, f.s_range_pct)
    out: dict[str, Any] = {}
    for label, states, names in (("volatility", f.vol_regime, ("LOW", "MID", "HIGH")),
                                 ("trend", f.trend_regime, ("TREND_UP", "CHOPPY", "TREND_DOWN"))):
        known = [s for s in states if s != "UNKNOWN"]
        tbl = {}
        for name, sl in _periods(f, periods).items():
            st = states[sl]
            tbl[name] = {r: {"sessions": int((st == r).sum()),
                             "mean_norm_range": _r(np.nanmean(nr[sl][st == r]), 4) if (st == r).any() else None,
                             "mean_oc_return_pct": _r(np.nanmean(f.s_ret_oc[sl][st == r])) if (st == r).any() else None,
                             "mean_cc_return_pct": _r(np.nanmean(f.s_ret_cc[sl][st == r])) if (st == r).any() else None,
                             "mean_session_ac1": _r(np.nanmean(f.session_ac1[sl][st == r]), 4) if (st == r).any() else None}
                         for r in names}
        out[label] = {"definition": "causal (prior sessions only)", "by_period": tbl,
                      "transition_matrix": transition_matrix(known, names), "run_lengths": run_lengths(known)}
    km = kmeans_regimes(f, ctx, 4)
    labels = km["labels"]
    prof = {}
    for name, sl in _periods(f, periods).items():
        lab = labels[sl]
        prof[name] = {int(j): {"sessions": int((lab == j).sum()),
                               "mean_norm_range": _r(np.nanmean(nr[sl][lab == j]), 4) if (lab == j).any() else None,
                               "mean_oc_return_pct": _r(np.nanmean(f.s_ret_oc[sl][lab == j])) if (lab == j).any() else None}
                      for j in range(4)}
    seq = [int(x) for x in labels if x >= 0]
    out["kmeans"] = {k: v for k, v in km.items() if k != "labels"} | {
        "profile_by_period": prof, "transition_matrix": transition_matrix(seq, list(range(4))),
        "run_lengths": {str(k): v for k, v in run_lengths(seq).items()}}
    return out


def calendar(f: MarketFrame, periods: Periods) -> dict[str, Any]:
    nr = _norm_range(f, f.s_range_pct)
    out: dict[str, Any] = {"note": "Weekdays/months from session dates; closures before 2024 are derived from the data "
                                   "and are unverified against an official NSE calendar."}
    for name, sl in _periods(f, periods).items():
        wd, mo = f.weekday[sl], f.month[sl]
        out[name] = {
            "weekday": {d: {"n": int((wd == i).sum()), "mean_cc_pct": _r(np.nanmean(f.s_ret_cc[sl][wd == i])),
                            "mean_oc_pct": _r(np.nanmean(f.s_ret_oc[sl][wd == i])),
                            "mean_gap_pct": _r(np.nanmean(f.gap_pct[sl][wd == i])),
                            "mean_norm_range": _r(np.nanmean(nr[sl][wd == i]), 4)}
                        for i, d in enumerate(("Mon", "Tue", "Wed", "Thu", "Fri")) if (wd == i).any()},
            "month": {m: {"n": int((mo == m).sum()), "mean_cc_pct": _r(np.nanmean(f.s_ret_cc[sl][mo == m]))}
                      for m in range(1, 13) if (mo == m).any()}}
    return out


def gaps(f: MarketFrame, periods: Periods) -> dict[str, Any]:
    pc = f.prev(f.s_close)
    filled = np.where(f.gap_pct > 0, f.s_low <= pc, f.s_high >= pc)
    out = {}
    buckets = ((0, 0.25), (0.25, 0.5), (0.5, 1.0), (1.0, 99.0))
    for name, sl in _periods(f, periods).items():
        g, fl = np.abs(f.gap_pct[sl]), filled[sl]
        out[name] = {f"{a}-{b}%": {"n": int(((g >= a) & (g < b)).sum()),
                                   "fill_rate": _r(np.mean(fl[(g >= a) & (g < b)]), 4) if ((g >= a) & (g < b)).any()
                                   else None} for a, b in buckets}
        out[name]["share_gap_up"] = _r(np.nanmean(f.gap_pct[sl] > 0), 4)
    return out


def early_range(f: MarketFrame, periods: Periods) -> dict[str, Any]:
    or30 = (f.h[:, :B_OR30].max(axis=1) - f.l[:, :B_OR30].min(axis=1)) / f.s_open * 100
    hour = (f.h[:, :B_HOUR].max(axis=1) - f.l[:, :B_HOUR].min(axis=1)) / f.s_open * 100
    first_dir = np.sign(f.c[:, B_HOUR - 1] - f.s_open)
    out = {}
    for name, sl in _periods(f, periods).items():
        rr = f.s_range_pct[sl]
        out[name] = {"corr_log_or30_vs_session_range": _r(np.corrcoef(np.log(or30[sl]), np.log(rr))[0, 1], 4),
                     "corr_log_first_hour_vs_session_range": _r(np.corrcoef(np.log(hour[sl]), np.log(rr))[0, 1], 4),
                     "median_or30_share_of_session_range": _r(np.median(or30[sl] / rr), 4),
                     "median_first_hour_share_of_session_range": _r(np.median(hour[sl] / rr), 4),
                     "close_beyond_first_hour_in_same_direction": _r(np.mean(
                         np.sign(f.s_close[sl] - f.c[sl, B_HOUR - 1]) == first_dir[sl]), 4)}
    return out


def yearly(f: MarketFrame) -> dict[str, Any]:
    out = {}
    for y in sorted(set(f.year.tolist())):
        m = f.year == y
        out[int(y)] = {"sessions": int(m.sum()), "mean_session_range_pct": _r(f.s_range_pct[m].mean(), 4),
                       "mean_bar_abs_return_pct": _r(np.nanmean(np.abs(f.ret[m, 1:])), 5),
                       "first_open": _r(f.s_open[m][0], 2), "last_close": _r(f.s_close[m][-1], 2),
                       "year_return_pct": _r((f.s_close[m][-1] / f.s_open[m][0] - 1) * 100, 3),
                       "sum_intraday_oc_pct": _r(np.nansum(f.s_ret_oc[m]), 3),
                       "sum_overnight_gap_pct": _r(np.nansum(f.gap_pct[m]), 3)}
    return out


def describe_all(f: MarketFrame, periods: Periods, ctx: Context) -> dict[str, Any]:
    return {"version": DESCRIPTIVE_VERSION, "distributions": distributions(f, periods), "memory": memory(f, periods),
            "intraday_profile": intraday_profile(f, periods), "extremes_timing": extremes_timing(f, periods),
            "regimes": regimes(f, periods, ctx), "calendar": calendar(f, periods), "gaps": gaps(f, periods),
            "early_range": early_range(f, periods), "yearly": yearly(f)}


__all__ = ["DESCRIPTIVE_VERSION", "describe_all"]
