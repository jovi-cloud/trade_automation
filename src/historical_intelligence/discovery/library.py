"""Builders (causal conditions and relations) and the pre-specified M3.3 hypothesis library.

A builder turns (frame, context, params) into an EventDef or a RelationDef. Builders read only the
causal features in frame.py; any data-derived threshold or model (deciles, k-means centroids) is
fitted on DISCOVERY sessions only (context.discovery_end) and then frozen.

The pre-specified hypotheses come from the owner's M3.3 brief (domains A-J). Their test direction is
not assumed: for direction-free hypotheses the sign is fixed from the discovery period and then
tested on later data; trade-like setups (domain J) carry a fixed, pre-declared direction.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np

from .frame import MarketFrame, bar_of_time
from .hypotheses import (
    CLAIM_DIRECTION,
    CLAIM_ECONOMIC,
    CLAIM_RELATION,
    KIND_EVENT,
    KIND_RELATION,
    KIND_UNTESTABLE,
    ORIGIN_PRESPECIFIED,
    HypothesisSpec,
)
from .measures import EXIT_BRACKET, EXIT_CLOSE, EXIT_NEXT_CLOSE, EXIT_NEXT_OPEN, EXIT_TIME, EventDef, ExitSpec, RelationDef
from .stats import SE_CLUSTER, SE_HAC, assign, kmeans

LIBRARY_VERSION = "library.m33.v1"
B_OR30 = 6          # bars in the 30-minute opening range (09:15-09:45)
B_HOUR = 12         # bars in the first hour
B_1130 = bar_of_time("11:30")
B_1330 = bar_of_time("13:30")
B_1430 = bar_of_time("14:30")


@dataclass
class Context:
    discovery_end: int
    cache: dict[str, Any] = field(default_factory=dict)


BUILDERS: dict[str, Callable[[MarketFrame, Context, dict[str, Any]], Any]] = {}


def builder(name: str):
    def deco(fn):
        BUILDERS[name] = fn
        return fn
    return deco


def build(spec_builder: str, frame: MarketFrame, ctx: Context, params: dict[str, Any]):
    return BUILDERS[spec_builder](frame, ctx, params)


# ---------------------------------------------------------------------- helpers


def _shift(a: np.ndarray, k: int = 1) -> np.ndarray:
    out = np.full(a.shape, np.nan)
    out[:, k:] = a[:, :-k]
    return out


def _bshift(mask: np.ndarray, k: int = 1) -> np.ndarray:
    """Boolean shift within the session; bars before the session start are False."""
    out = np.zeros(mask.shape, dtype=bool)
    out[:, k:] = mask[:, :-k]
    return out


def _sgn(a: np.ndarray) -> np.ndarray:
    return np.sign(np.nan_to_num(a)).astype(int)


def _first(mask: np.ndarray) -> np.ndarray:
    return mask & (np.cumsum(mask, axis=1) == 1)


def _two_sided(up: np.ndarray, dn: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    both = up & dn
    mask = (up | dn) & ~both
    return mask, np.where(up, 1, -1)


def _cross(f: MarketFrame, level: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    pc = _shift(f.c)
    return (pc <= level) & (f.c > level), (pc >= level) & (f.c < level)


def _bl(f: MarketFrame, a) -> np.ndarray:
    return f.bar_level(a)


def _exit(p: dict[str, Any]) -> ExitSpec:
    return ExitSpec(p.get("exit", EXIT_TIME), int(p.get("horizon", 6)), p.get("stop_atr"), p.get("target_atr"))


def _event(mask, direction, p, stop_level=None) -> EventDef:
    return EventDef(np.asarray(mask, dtype=bool), np.asarray(direction), _exit(p), stop_level)


def _fwd(f: MarketFrame, k: int) -> np.ndarray:
    """Return % from the close of bar b to the close of bar b+k (same session)."""
    out = np.full(f.c.shape, np.nan)
    out[:, :-k] = (f.c[:, k:] / f.c[:, :-k] - 1) * 100
    return out


def _sample(f: MarketFrame, x: np.ndarray, y: np.ndarray, slots, mask: np.ndarray | None = None) -> RelationDef:
    slots = np.asarray(list(slots))
    xs, ys = x[:, slots], y[:, slots]
    sess = np.repeat(np.arange(f.S)[:, None], len(slots), axis=1)
    keep = np.isfinite(xs) & np.isfinite(ys)
    if mask is not None:
        keep &= mask[:, slots]
    return RelationDef(y=ys[keep], x=xs[keep], session=sess[keep], se=SE_CLUSTER, unit="bar")


def _session_rel(f: MarketFrame, x, y, *, mask=None, mu0: float = 0.0) -> RelationDef:
    y = np.asarray(y, dtype=float)
    keep = np.isfinite(y)
    if x is not None:
        x = np.asarray(x, dtype=float)
        keep &= np.isfinite(x)
    if mask is not None:
        keep &= np.asarray(mask, dtype=bool)
    return RelationDef(y=y[keep], x=None if x is None else x[keep], session=np.arange(f.S)[keep], se=SE_HAC,
                       unit="session", mu0=mu0)


def _norm_range(f: MarketFrame, a: np.ndarray) -> np.ndarray:
    """Divide a session quantity by the mean session range % of the previous 20 sessions."""
    return a / f.trailing_mean(f.s_range_pct, 20)


def _range_bars(f: MarketFrame, b0: int, b1: int) -> np.ndarray:
    """Session range % over bars b0..b1 inclusive."""
    return (f.h[:, b0:b1 + 1].max(axis=1) - f.l[:, b0:b1 + 1].min(axis=1)) / f.s_open * 100


def _pdh(f): return _bl(f, f.prev(f.s_high))
def _pdl(f): return _bl(f, f.prev(f.s_low))


# ---------------------------------------------------------------------- domain A: price action


@builder("false_breakout_prev_day")
def b_false_breakout(f, ctx, p):
    k = int(p.get("lookback", 3))
    hi_c = np.full(f.c.shape, -np.inf)
    lo_c = np.full(f.c.shape, np.inf)
    for j in range(1, k + 1):
        hi_c = np.fmax(hi_c, _shift(f.c, j))
        lo_c = np.fmin(lo_c, _shift(f.c, j))
    up = _first((hi_c > _pdh(f)) & (f.c < _pdh(f)))
    dn = _first((lo_c < _pdl(f)) & (f.c > _pdl(f)))
    return _event(*_two_sided(up, dn), p)


def _breaks(f):
    u, _ = _cross(f, _pdh(f))
    _, d = _cross(f, _pdl(f))
    return _first(u), _first(d)


@builder("breakout_prev_day")
def b_breakout(f, ctx, p):
    up, dn = _breaks(f)
    big = f.rng >= float(p.get("min_range_atr", 0)) * f.atr
    return _event(*_two_sided(up & big, dn & big), p)


def _rejection(f, wick=0.5):
    up = (f.h >= _pdh(f)) & (f.c < _pdh(f)) & (f.upper_wick >= wick * f.rng)
    dn = (f.l <= _pdl(f)) & (f.c > _pdl(f)) & (f.lower_wick >= wick * f.rng)
    return _first(up), _first(dn)


@builder("level_rejection_prev_day")
def b_rejection(f, ctx, p):
    up, dn = _rejection(f, float(p.get("wick", 0.5)))
    return _event(*_two_sided(up, dn), p)


def _retests(f, tol_pct=0.05):
    """Bars re-testing the prior session extreme (within tol) without closing beyond it; with test counts."""
    hp, lp = f.session_high_prior, f.session_low_prior
    t_up = (f.h >= hp * (1 - tol_pct / 100)) & (f.c < hp)
    t_dn = (f.l <= lp * (1 + tol_pct / 100)) & (f.c > lp)
    t_up[:, :3] = False
    t_dn[:, :3] = False
    return t_up, t_dn, np.cumsum(t_up, axis=1), np.cumsum(t_dn, axis=1)


@builder("repeated_rejection_session_extreme")
def b_repeated_rejection(f, ctx, p):
    n = int(p.get("min_tests", 2))
    t_up, t_dn, cu, cd = _retests(f)
    up, dn = t_up & (cu == n), t_dn & (cd == n)
    if p.get("declining_ranges"):
        dec = (f.rng < _shift(f.rng)) & (_shift(f.rng) < _shift(f.rng, 2))
        up, dn = t_up & (cu >= n) & dec, t_dn & (cd >= n) & dec
        up, dn = _first(up), _first(dn)
    return _event(*_two_sided(up, dn), p)


@builder("long_wick")
def b_long_wick(f, ctx, p):
    big = f.rng >= float(p.get("min_range_atr", 1.5)) * f.atr
    w = float(p.get("wick", 0.6))
    bear = big & (f.upper_wick >= w * f.rng)
    bull = big & (f.lower_wick >= w * f.rng)
    return _event(*_two_sided(bull, bear), p)


@builder("strong_body")
def b_strong_body(f, ctx, p):
    m = (np.abs(f.body) >= float(p.get("body", 0.8)) * f.rng) & (f.rng >= float(p.get("min_range_atr", 1.5)) * f.atr)
    m &= f.body != 0
    if p.get("vol_regime"):
        m &= _bl(f, f.vol_regime == p["vol_regime"])
    if p.get("segment"):
        m &= f.segments()[None, :] == p["segment"]
    return _event(m, _sgn(f.body), p)


@builder("momentum_exhaustion")
def b_exhaustion(f, ctx, p):
    mv = f.move_atr(12)
    prev3 = (np.abs(_shift(f.body)) + np.abs(_shift(f.body, 2)) + np.abs(_shift(f.body, 3))) / 3
    m = (np.abs(mv) >= float(p.get("move_atr", 3.0))) & (np.abs(f.body) < 0.5 * prev3)
    m = m & ~_bshift(m)
    return _event(m, _sgn(mv), p)


@builder("sharp_reversal")
def b_sharp_reversal(f, ctx, p):
    mv = _shift(f.move_atr(12))
    rev = (np.sign(f.body) == -np.sign(mv)) & (f.rng >= float(p.get("bar_atr", 1.5)) * f.atr)
    m = (np.abs(mv) >= float(p.get("move_atr", 3.0))) & rev
    return _event(m, _sgn(f.body), p)


@builder("consolidation_after_move")
def b_consolidation(f, ctx, p):
    move = (_shift(f.c, 6) - _shift(f.c, 12)) / f.atr
    quiet = f.window_range_atr(6) <= float(p.get("quiet_atr", 1.2))
    m = (np.abs(move) >= float(p.get("move_atr", 2.5))) & quiet
    m = m & ~_bshift(m)
    return _event(m, _sgn(move), p)


@builder("failed_reversal")
def b_failed_reversal(f, ctx, p):
    trend = _shift(f.move_atr(12), 2)
    pb, prng, ph, pl = _shift(f.body), _shift(f.rng), _shift(f.h), _shift(f.l)
    thr = float(p.get("trend_atr", 2.0))
    up = (trend >= thr) & (pb < 0) & (prng >= f.atr) & (f.c > ph)
    dn = (trend <= -thr) & (pb > 0) & (prng >= f.atr) & (f.c < pl)
    return _event(*_two_sided(up, dn), p)


@builder("compression_expansion")
def b_compression(f, ctx, p):
    comp = _shift(f.window_range_atr(12)) <= float(p.get("compress_atr", 2.0))
    m = comp & (f.rng >= float(p.get("bar_atr", 1.5)) * f.atr) & (f.body != 0)
    return _event(m, _sgn(f.body), p)


@builder("expansion_retracement")
def b_expansion_retrace(f, ctx, p):
    pb, prng = _shift(f.body), _shift(f.rng)
    big = prng >= float(p.get("bar_atr", 2.0)) * _shift(f.atr)
    retrace = (np.sign(f.body) == -np.sign(pb)) & (np.abs(f.body) >= float(p.get("retrace", 0.5)) * np.abs(pb))
    return _event(big & retrace & (pb != 0), _sgn(pb), p)


@builder("large_failed_continuation")
def b_large_failed(f, ctx, p):
    pb, prng = _shift(f.body), _shift(f.rng)
    big = (prng >= float(p.get("bar_atr", 2.0)) * _shift(f.atr)) & (pb != 0)
    fail = np.sign(f.body) == -np.sign(pb)
    return _event(big & fail, _sgn(pb), p)


@builder("repeated_failed_attempts")
def b_failed_attempts(f, ctx, p):
    lower_half = f.c < (f.h + f.l) / 2
    upper_half = f.c > (f.h + f.l) / 2
    fu = (f.h > f.session_high_prior) & lower_half
    fd = (f.l < f.session_low_prior) & upper_half
    w = int(p.get("window", 12))
    cu = np.full(f.c.shape, np.nan)
    cd = np.full(f.c.shape, np.nan)
    csu, csd = np.cumsum(fu, axis=1), np.cumsum(fd, axis=1)
    cu[:, w:] = csu[:, w:] - csu[:, :-w]
    cd[:, w:] = csd[:, w:] - csd[:, :-w]
    n = int(p.get("min_attempts", 3))
    return _event(*_two_sided(_first(cu >= n), _first(cd >= n)), p)


@builder("large_candle_asymmetry")
def b_asymmetry(f, ctx, p):
    big = (f.rng >= float(p.get("bar_atr", 2.0)) * f.atr) & (f.body != 0)
    y = _fwd(f, int(p.get("horizon", 6))) * np.sign(f.body)
    x = (f.body > 0).astype(float)
    return _sample(f, x, y, range(0, f.B), mask=big)


# ---------------------------------------------------------------------- domain B: volatility


@builder("vol_clustering_intraday")
def b_vol_cluster(f, ctx, p):
    k = int(p.get("window", 12))
    rv20 = _bl(f, f.trailing_mean(f.daily_rv, 20))
    x = f.mean_abs_ret(k) / rv20
    fut = np.full(f.c.shape, np.nan)
    fut[:, :-k] = f.mean_abs_ret(k)[:, k:]
    return _sample(f, x, fut / rv20, range(k - 1, f.B - k, k))


@builder("vol_persistence_sessions")
def b_vol_persist(f, ctx, p):
    nr = _norm_range(f, f.s_range_pct)
    return _session_rel(f, f.prev(nr), nr)


@builder("compression_future_range")
def b_comp_future(f, ctx, p):
    k = int(p.get("window", 12))
    fut = np.full(f.c.shape, np.nan)
    fh = np.full(f.c.shape, np.nan)
    fl = np.full(f.c.shape, np.nan)
    fh[:, :-k] = f.window_high(k)[:, k:]
    fl[:, :-k] = f.window_low(k)[:, k:]
    fut = (fh - fl) / f.atr
    return _sample(f, f.window_range_atr(k), fut, range(k - 1, f.B - k, k))


@builder("consecutive_large_candles")
def b_consec_large(f, ctx, p):
    big = f.rng >= float(p.get("bar_atr", 1.5)) * f.atr
    same = np.sign(f.body) == np.sign(_shift(f.body))
    m = big & _bshift(big) & same & (f.body != 0)
    return _event(m, _sgn(f.body), p)


@builder("large_candle_count_future_range")
def b_large_count(f, ctx, p):
    big = (f.rng >= 1.5 * f.atr).astype(float)
    cnt = np.full(f.c.shape, np.nan)
    cs = np.cumsum(big, axis=1)
    cnt[:, 6:] = cs[:, 6:] - cs[:, :-6]
    fh = np.full(f.c.shape, np.nan)
    fl = np.full(f.c.shape, np.nan)
    fh[:, :-6] = f.window_high(6)[:, 6:]
    fl[:, :-6] = f.window_low(6)[:, 6:]
    return _sample(f, cnt, (fh - fl) / f.atr, range(11, f.B - 6, 6))


@builder("vol_after_quiet")
def b_vol_quiet(f, ctx, p):
    r = f.s_range_pct
    x = np.log(f.trailing_mean(r, 5) / f.trailing_mean(r, 60))
    y = np.log(r / f.trailing_mean(r, 60))
    return _session_rel(f, x, y)


@builder("vol_after_gap")
def b_vol_gap(f, ctx, p):
    return _session_rel(f, _norm_range(f, np.abs(f.gap_pct)), _norm_range(f, f.s_range_pct))


@builder("opening_vol_reversal")
def b_open_vol_rev(f, ctx, p):
    first = (f.c[:, B_HOUR - 1] / f.s_open - 1)
    rest = (f.s_close / f.c[:, B_HOUR - 1] - 1)
    y = (np.sign(rest) == -np.sign(first)).astype(float)
    return _session_rel(f, _norm_range(f, _range_bars(f, 0, B_HOUR - 1)), y, mask=first != 0)


@builder("opening_vol_rest_range")
def b_open_vol_rest(f, ctx, p):
    return _session_rel(f, np.log(_norm_range(f, _range_bars(f, 0, B_OR30 - 1))),
                        np.log(_norm_range(f, _range_bars(f, B_OR30, f.B - 1))))


@builder("high_vol_bar")
def b_high_vol_bar(f, ctx, p):
    m = (f.rng >= float(p.get("bar_atr", 2.5)) * f.atr) & (f.body != 0)
    return _event(m, _sgn(f.body), p)


@builder("atr_expansion_direction")
def b_atr_expansion(f, ctx, p):
    ratio = f.atr / _shift(f.atr, 12)
    mv = f.move_atr(12)
    m = (ratio >= float(p.get("ratio", 1.3))) & (np.abs(mv) >= 1.5)
    m = m & ~_bshift(m)
    return _event(m, _sgn(mv), p)


# ---------------------------------------------------------------------- domain C: intraday


@builder("early_to_later_return")
def b_early_later(f, ctx, p):
    b_end = int(p["early_bars"]) - 1
    b_to = int(p.get("to_bar", f.B - 1))
    x = (f.c[:, b_end] / f.s_open - 1) * 100
    y = (f.c[:, b_to] / f.c[:, b_end] - 1) * 100
    return _session_rel(f, x, y)


@builder("first_hour_bias")
def b_first_hour_bias(f, ctx, p):
    return _session_rel(f, None, (f.c[:, B_HOUR - 1] / f.s_open - 1) * 100)


def _or_breaks(f, bars=B_OR30):
    orh, orl = f.opening_range(bars)
    orh, orl = _bl(f, orh), _bl(f, orl)
    up = (f.c > orh)
    dn = (f.c < orl)
    up[:, :bars] = False
    dn[:, :bars] = False
    first_any = _first(up | dn)
    return first_any & up, first_any & dn, orh, orl


@builder("or_breakout")
def b_or_breakout(f, ctx, p):
    up, dn, orh, orl = _or_breaks(f)
    if p.get("max_prev_range_norm") is not None:
        calm = _bl(f, f.prev(_norm_range(f, f.s_range_pct)) < float(p["max_prev_range_norm"]))
        up, dn = up & calm, dn & calm
    stop = (orh + orl) / 2 if p.get("stop_or_mid") else None
    return _event(*_two_sided(up, dn), p, stop_level=stop)


@builder("or_breakout_failure")
def b_or_failure(f, ctx, p):
    up, dn, orh, orl = _or_breaks(f)
    w = int(p.get("within", 2))
    back_up = np.zeros(f.c.shape, dtype=bool)
    back_dn = np.zeros(f.c.shape, dtype=bool)
    for j in range(1, w + 1):
        back_up |= _bshift(up, j) & (f.c < orh)
        back_dn |= _bshift(dn, j) & (f.c > orl)
    return _event(*_two_sided(_first(back_up), _first(back_dn)), p)


@builder("range_ratio_relation")
def b_range_ratio(f, ctx, p):
    morning = _range_bars(f, 0, B_1130 - 1)
    mid = _range_bars(f, B_1130, B_1330 - 1)
    aft = _range_bars(f, B_1330, f.B - 1)
    return _session_rel(f, np.log(mid / morning), np.log(aft / morning))


@builder("afternoon_expansion")
def b_afternoon_exp(f, ctx, p):
    mid = f.rng[:, B_1130:B_1330].mean(axis=1)
    aft = f.rng[:, B_1330:].mean(axis=1)
    return _session_rel(f, None, np.log(aft / mid))


@builder("segment_persistence")
def b_segment_persist(f, ctx, p):
    bounds = [0, B_OR30, B_1130, B_1430, f.B]
    start = [f.o[:, a] for a in bounds[:-1]]
    rets = [(f.c[:, b - 1] / s - 1) * 100 for s, b in zip(start, bounds[1:])]
    xs = np.concatenate(rets[:-1])
    ys = np.concatenate(rets[1:])
    sess = np.concatenate([np.arange(f.S)] * (len(rets) - 1))
    order = np.argsort(sess, kind="stable")
    return RelationDef(y=ys[order], x=xs[order], session=sess[order], se=SE_CLUSTER, unit="segment pair")


def _random_walk_extreme_null(bars: int, first: int, n: int = 200_000, seed: int = 20261222,
                              scale: np.ndarray | None = None) -> float:
    """P(session high or low inside the first `first` bars) for a Gaussian random walk of `bars` steps.

    With `scale`, step k has standard deviation scale[k] (a volatility-matched walk)."""
    rng = np.random.default_rng(seed)
    steps = rng.standard_normal((n, bars))
    if scale is not None:
        steps *= np.asarray(scale)[None, :]
    path = np.cumsum(steps, axis=1)
    hi_t, lo_t = path.argmax(axis=1), path.argmin(axis=1)
    return float(np.mean((hi_t < first) | (lo_t < first)))


@builder("extremes_in_opening")
def b_extremes_opening(f, ctx, p):
    first = int(p.get("bars", B_OR30))
    hi_t, lo_t = f.h.argmax(axis=1), f.l.argmin(axis=1)
    y = ((hi_t < first) | (lo_t < first)).astype(float)
    key = f"rw_null_{first}"
    if key not in ctx.cache:
        profile = np.nanmean(np.abs(f.ret[:ctx.discovery_end]), axis=0)
        ctx.cache[key] = (_random_walk_extreme_null(f.B, first),
                          _random_walk_extreme_null(f.B, first, scale=profile / profile.mean()))
    iid, matched = ctx.cache[key]
    rel = _session_rel(f, None, y, mu0=matched)
    rel.extra["null"] = (f"volatility-matched Gaussian random walk ({f.B} steps scaled by the discovery-period mean "
                         f"|return| of each bar slot; 200,000 seeded paths): {matched:.4f}; constant-volatility walk: "
                         f"{iid:.4f}")
    return rel


@builder("early_range_session_range")
def b_early_session_range(f, ctx, p):
    # The outcome excludes the first hour so the relation is not mechanical.
    return _session_rel(f, np.log(_norm_range(f, _range_bars(f, 0, B_HOUR - 1))),
                        np.log(_norm_range(f, _range_bars(f, B_HOUR, f.B - 1))))


@builder("early_move_retraced")
def b_early_retraced(f, ctx, p):
    move = f.c[:, B_HOUR - 1] - f.s_open
    frac = np.clip(1 - (f.s_close - f.s_open) / np.where(move != 0, move, np.nan), -3, 3)
    return _session_rel(f, _norm_range(f, np.abs(move) / f.s_open * 100), frac)


# ---------------------------------------------------------------------- domain D: reference levels


@builder("prev_day_first_touch")
def b_pd_touch(f, ctx, p):
    up = _first(f.h >= _pdh(f)) & (f.o < _pdh(f))
    dn = _first(f.l <= _pdl(f)) & (f.o > _pdl(f))
    up[:, 0] = False
    dn[:, 0] = False
    return _event(*_two_sided(up, dn), p)


def _level_cross(f, level, min_bar=3):
    u, d = _cross(f, level)
    u[:, :min_bar] = False
    d[:, :min_bar] = False
    first = _first(u | d)
    return first & u, first & d


@builder("level_cross")
def b_level_cross(f, ctx, p):
    which = p["level"]
    if which == "PDC":
        lvl = _bl(f, f.prev(f.s_close))
    elif which == "PDMID":
        lvl = (_pdh(f) + _pdl(f)) / 2
    elif which == "OPEN":
        lvl = _bl(f, f.s_open)
    else:
        raise ValueError(which)
    return _event(*_two_sided(*_level_cross(f, lvl, int(p.get("min_bar", 3)))), p)


@builder("or_retest")
def b_or_retest(f, ctx, p):
    up_b, dn_b, orh, orl = _or_breaks(f)
    after_up = np.cumsum(up_b, axis=1) > 0
    after_dn = np.cumsum(dn_b, axis=1) > 0
    tol = float(p.get("tol_pct", 0.05)) / 100
    up = after_up & ~up_b & (f.l <= orh * (1 + tol)) & (f.c > orh)
    dn = after_dn & ~dn_b & (f.h >= orl * (1 - tol)) & (f.c < orl)
    return _event(*_two_sided(_first(up), _first(dn)), p)


@builder("swing_break")
def b_swing_break(f, ctx, p):
    sh, sl = f.swing_levels()
    u, _ = _cross(f, _shift(sh))
    _, d = _cross(f, _shift(sl))
    return _event(*_two_sided(u, d), p)


@builder("level_tests_before_break")
def b_tests_break(f, ctx, p):
    pdh, pdl = _pdh(f), _pdl(f)
    tol = float(p.get("tol_pct", 0.1)) / 100
    t_up = (f.h >= pdh * (1 - tol)) & (f.c <= pdh)
    t_dn = (f.l <= pdl * (1 + tol)) & (f.c >= pdl)
    up, dn = _breaks(f)
    cnt_up = _shift(np.cumsum(t_up, axis=1).astype(float))
    cnt_dn = _shift(np.cumsum(t_dn, axis=1).astype(float))
    y6 = _fwd(f, 6)
    x = np.where(up, cnt_up, np.where(dn, cnt_dn, np.nan))
    y = np.where(up, y6, np.where(dn, -y6, np.nan))
    return _sample(f, x, y, range(1, f.B), mask=(up | dn))


def _round_cross(f, step):
    pc = _shift(f.c)
    lvl_up = np.floor(f.c / step) * step
    lvl_dn = np.ceil(f.c / step) * step
    up = (pc < lvl_up) & (f.c >= lvl_up)
    dn = (pc > lvl_dn) & (f.c <= lvl_dn)
    return up, dn


@builder("round_number_cross")
def b_round_cross(f, ctx, p):
    up, dn = _round_cross(f, float(p.get("step", 100)))
    return _event(*_two_sided(up, dn), p)


@builder("round_number_rejection")
def b_round_reject(f, ctx, p):
    """Touches of multiples of 50 from below/above: rejection rate at x00 versus x50 levels."""
    pc = _shift(f.c)
    lvl_up = np.ceil(pc / 50) * 50
    touch_up = (f.h >= lvl_up) & (pc < lvl_up)
    rej_up = (f.c < lvl_up).astype(float)
    lvl_dn = np.floor(pc / 50) * 50
    touch_dn = (f.l <= lvl_dn) & (pc > lvl_dn)
    rej_dn = (f.c > lvl_dn).astype(float)
    x = np.concatenate([(np.mod(lvl_up, 100) == 0)[touch_up], (np.mod(lvl_dn, 100) == 0)[touch_dn]]).astype(float)
    y = np.concatenate([rej_up[touch_up], rej_dn[touch_dn]])
    sess = np.concatenate([np.nonzero(touch_up)[0], np.nonzero(touch_dn)[0]])
    order = np.argsort(sess, kind="stable")
    return RelationDef(y=y[order], x=x[order], session=sess[order], se=SE_CLUSTER, unit="level touch")


@builder("touch_approach_momentum")
def b_touch_momentum(f, ctx, p):
    ev = b_pd_touch(f, ctx, {})
    mv = f.move_atr(6) * ev.direction
    y = _fwd(f, 6) * ev.direction
    return _sample(f, mv, y, range(1, f.B), mask=ev.mask)


# ---------------------------------------------------------------------- domain E: sequences


@builder("autocorr")
def b_autocorr(f, ctx, p):
    lag = int(p.get("lag", 1))
    x = f.ret.copy()
    x[:, 0] = np.nan
    y = np.full(f.c.shape, np.nan)
    y[:, :-lag] = f.ret[:, lag:]
    mask = np.ones(f.c.shape, dtype=bool)
    if p.get("vol_regime"):
        mask &= _bl(f, f.vol_regime == p["vol_regime"])
    if p.get("segment"):
        mask &= f.segments()[None, :] == p["segment"]
    return _sample(f, x, y, range(1, f.B - lag), mask=mask)


@builder("multi_bar_memory")
def b_multi_memory(f, ctx, p):
    k = int(p.get("k", 6))
    return _sample(f, f.ret_k(k), _fwd(f, k), range(k, f.B - k, k))


@builder("candle_streak")
def b_streak(f, ctx, p):
    n = int(p.get("n", 4))
    up, dn = f.streak()
    return _event(*_two_sided(up == n, dn == n), p)


@builder("alternating_candles")
def b_alternating(f, ctx, p):
    s = np.sign(f.body)
    alt = (s != 0) & (s == -_shift(s)) & (_shift(s) == -_shift(s, 2)) & (_shift(s, 2) == -_shift(s, 3))
    return _event(alt, s.astype(int), p)


@builder("body_expansion")
def b_body_expansion(f, ctx, p):
    s, ab = np.sign(f.body), np.abs(f.body)
    m = (s != 0) & (s == _shift(s)) & (s == _shift(s, 2)) & (ab > _shift(ab)) & (_shift(ab) > _shift(ab, 2))
    return _event(m, s.astype(int), p)


@builder("wick_asymmetry")
def b_wick_asym(f, ctx, p):
    k = 6
    lw = np.full(f.c.shape, np.nan)
    uw = np.full(f.c.shape, np.nan)
    rg = np.full(f.c.shape, np.nan)
    for arr, src in ((lw, f.lower_wick), (uw, f.upper_wick), (rg, f.rng)):
        cs = np.cumsum(src, axis=1)
        arr[:, k - 1] = cs[:, k - 1]
        arr[:, k:] = cs[:, k:] - cs[:, :-k]
    x = (lw - uw) / np.where(rg > 0, rg, np.nan)
    return _sample(f, x, _fwd(f, 6), range(k - 1, f.B - 6, 6))


@builder("large_then_small")
def b_large_small(f, ctx, p):
    pb, prng = _shift(f.body), _shift(f.rng)
    m = (prng >= 2.0 * _shift(f.atr)) & (f.rng <= 0.5 * f.atr) & (pb != 0)
    return _event(m, _sgn(pb), p)


@builder("quiet_then_large")
def b_quiet_large(f, ctx, p):
    small = (f.rng <= float(p.get("small_atr", 0.6)) * f.atr).astype(float)
    cs = np.cumsum(small, axis=1)
    run6 = np.full(f.c.shape, np.nan)
    run6[:, 6:] = cs[:, 5:-1] - np.concatenate([np.zeros((f.S, 1)), cs[:, :-7]], axis=1)
    m = (run6 >= 6) & (f.rng >= 1.5 * f.atr) & (f.body != 0)
    return _event(m, _sgn(f.body), p)


@builder("up_fraction")
def b_up_fraction(f, ctx, p):
    k = int(p.get("k", 20))
    bull = (f.c > f.o).astype(float)
    cs = np.cumsum(bull, axis=1)
    frac = np.full(f.c.shape, np.nan)
    frac[:, k - 1] = cs[:, k - 1] / k
    frac[:, k:] = (cs[:, k:] - cs[:, :-k]) / k
    return _sample(f, frac, _fwd(f, 12), range(k - 1, f.B - 12, 12))


# ---------------------------------------------------------------------- domain F: regimes


@builder("vol_regime_persistence")
def b_vol_regime_persist(f, ctx, p):
    today_rank = np.full(f.S, np.nan)
    rv = f.daily_rv
    for s in range(250, f.S):
        today_rank[s] = float(np.mean(rv[s - 250:s] < rv[s]))
    return _session_rel(f, f.vol_rank, today_rank)


@builder("trend_regime_followthrough")
def b_trend_follow(f, ctx, p):
    return _session_rel(f, f.trend_er, f.s_ret_cc)


@builder("vol_transition_move")
def b_vol_transition(f, ctx, p):
    vr = f.vol_regime
    known = (vr != "UNKNOWN") & (f.prev(np.arange(f.S, dtype=float)) >= 0)
    prev = np.concatenate([["UNKNOWN"], vr[:-1]])
    x = ((vr == "HIGH") & (prev != "HIGH") & (prev != "UNKNOWN")).astype(float)
    y = np.abs(f.s_ret_cc) / f.trailing_mean(np.nan_to_num(np.abs(f.s_ret_cc)), 20)
    return _session_rel(f, x, y, mask=known & (prev != "UNKNOWN"))


def _regime_features(f: MarketFrame) -> np.ndarray:
    nr = _norm_range(f, f.s_range_pct)
    absr = np.abs(f.s_ret_cc)
    return np.column_stack([f.vol_rank, f.trend_er, f.memory_prior, f.prev(nr),
                            f.prev(absr) / f.trailing_mean(np.nan_to_num(absr), 20)])


def kmeans_regimes(f: MarketFrame, ctx: Context, k: int = 4) -> dict[str, Any]:
    """K-means on causal prior-session features, fitted on discovery sessions only."""
    key = f"kmeans{k}"
    if key in ctx.cache:
        return ctx.cache[key]
    x = _regime_features(f)
    ok = np.isfinite(x).all(axis=1)
    disc = ok & (np.arange(f.S) < ctx.discovery_end)
    labels = np.full(f.S, -1)
    features = ["vol_rank", "trend_er", "memory_prior", "prev_range_norm", "prev_abs_return_norm"]
    if disc.sum() < 10 * k:
        out = {"labels": labels, "centroids_z": [], "feature_mean": [], "feature_sd": [], "features": features,
               "fitted_on": f"not fitted: {int(disc.sum())} complete discovery sessions < {10 * k}"}
        ctx.cache[key] = out
        return out
    mu, sd = x[disc].mean(axis=0), x[disc].std(axis=0)
    z = (x - mu) / sd
    cents, _ = kmeans(z[disc], k)
    labels[ok] = assign(z[ok], cents)
    out = {"labels": labels, "centroids_z": cents.tolist(), "feature_mean": mu.tolist(), "feature_sd": sd.tolist(),
           "features": features, "fitted_on": f"sessions 0..{ctx.discovery_end - 1} (discovery only)"}
    ctx.cache[key] = out
    return out


@builder("kmeans_regime_predictive")
def b_kmeans_pred(f, ctx, p):
    km = kmeans_regimes(f, ctx, int(p.get("k", 4)))
    target = p.get("target", "range")
    y = np.log(_norm_range(f, f.s_range_pct)) if target == "range" else f.s_ret_oc
    labels = km["labels"]
    disc = (np.arange(f.S) < ctx.discovery_end) & (labels >= 0) & np.isfinite(y)
    means = {j: float(np.mean(y[disc & (labels == j)])) for j in set(labels[disc].tolist())}
    x = np.array([means.get(int(j), np.nan) if j >= 0 else np.nan for j in labels])
    rel = _session_rel(f, x, y)
    rel.extra["cluster_discovery_means"] = means
    return rel


@builder("memory_regime_persistence")
def b_memory_persist(f, ctx, p):
    return _session_rel(f, f.memory_prior, f.session_ac1)


# ---------------------------------------------------------------------- domain G: calendar


@builder("calendar_relation")
def b_calendar(f, ctx, p):
    kind = p["kind"]
    first, last = f.month_position()
    if kind == "monday_range":
        return _session_rel(f, (f.weekday == 0).astype(float), _norm_range(f, f.s_range_pct))
    if kind == "weekend_gap":
        return _session_rel(f, (f.gap_days >= 3).astype(float), _norm_range(f, np.abs(f.gap_pct)))
    if kind == "turn_of_month":
        tom = ((last == 0) | (first <= 2)).astype(float)
        return _session_rel(f, tom, f.s_ret_cc, mask=last >= 0)
    if kind == "quarter_turn":
        qend = np.isin(f.month, [3, 6, 9, 12]) & (last == 0)
        qstart = np.isin(f.month, [1, 4, 7, 10]) & (first <= 2)
        return _session_rel(f, (qend | qstart).astype(float), f.s_ret_cc, mask=last >= 0)
    if kind == "month_last_session":
        return _session_rel(f, (last == 0).astype(float), f.s_ret_oc, mask=last >= 0)
    if kind == "post_closure_gap":
        long_closure = (f.gap_days >= 4) | ((f.gap_days >= 2) & (f.weekday != 0))
        return _session_rel(f, long_closure.astype(float), _norm_range(f, np.abs(f.gap_pct)))
    if kind == "pre_closure":
        nxt = np.concatenate([f.gap_days[1:], [np.nan]])
        wd_next = np.concatenate([f.weekday[1:], [-1]])
        pre = (nxt >= 4) | ((nxt >= 2) & (wd_next != 0))
        return _session_rel(f, pre.astype(float), f.s_ret_oc, mask=np.isfinite(nxt))
    if kind == "post_large_move":
        prev = f.prev(f.s_ret_cc)
        rank = f.trailing_rank(np.abs(np.nan_to_num(prev)), 250)
        return _session_rel(f, prev, f.s_ret_cc, mask=rank >= 0.9)
    raise ValueError(kind)


# ---------------------------------------------------------------------- domain H: interactions


@builder("trend_regime_pullback")
def b_trend_pullback(f, ctx, p):
    pb = _shift(f.move_atr(6))
    thr = float(p.get("pullback_atr", 1.5))
    up = (pb <= -thr) & (f.body > 0)
    dn = (pb >= thr) & (f.body < 0)
    if p.get("regime_filter", True):
        up &= _bl(f, f.trend_regime == "TREND_UP")
        dn &= _bl(f, f.trend_regime == "TREND_DOWN")
    return _event(*_two_sided(up, dn), p)


@builder("opening_direction_afternoon")
def b_open_dir_afternoon(f, ctx, p):
    first = np.sign(f.c[:, B_HOUR - 1] - f.s_open)
    m = np.zeros(f.c.shape, dtype=bool)
    sel = first != 0
    if p.get("max_mid_morning_ratio") is not None:
        ratio = _range_bars(f, B_1130, B_1330 - 1) / _range_bars(f, 0, B_1130 - 1)
        sel &= ratio < float(p["max_mid_morning_ratio"])
    m[:, B_1330 - 1] = sel
    return _event(m, _bl(f, first).astype(int), p)


@builder("gap_fade")
def b_gap_fade(f, ctx, p):
    g = f.gap_pct
    sel = np.abs(g) >= float(p.get("min_gap_pct", 0.3))
    if p.get("min_prev_range_norm") is not None:
        sel &= f.prev(_norm_range(f, f.s_range_pct)) >= float(p["min_prev_range_norm"])
    m = np.zeros(f.c.shape, dtype=bool)
    m[:, 0] = sel
    return _event(m, _bl(f, np.sign(np.nan_to_num(g))).astype(int), p)


@builder("rejection_with_exhaustion")
def b_rej_exhaust(f, ctx, p):
    up, dn = _rejection(f, 0.5)
    mv = f.move_atr(12)
    thr = float(p.get("move_atr", 2.0))
    return _event(*_two_sided(up & (mv >= thr), dn & (mv <= -thr)), p)


@builder("rejection_after_prev_trend")
def b_rej_prev_trend(f, ctx, p):
    up, dn = _rejection(f, 0.5)
    prev = _bl(f, f.prev(f.s_ret_oc))
    thr = float(p.get("prev_ret_pct", 0.5))
    return _event(*_two_sided(up & (prev >= thr), dn & (prev <= -thr)), p)


# ---------------------------------------------------------------------- domain I: statistical


@builder("tail_direction")
def b_tail_direction(f, ctx, p):
    sigma = _bl(f, f.trailing_mean(f.daily_rv, 20))
    big = np.abs(f.ret) > float(p.get("k_sigma", 3.0)) * sigma
    big[:, 0] = False
    y = (f.ret < 0).astype(float)
    sess = np.repeat(np.arange(f.S)[:, None], f.B, axis=1)
    return RelationDef(y=y[big], session=sess[big], mu0=0.5, se=SE_CLUSTER, unit="bar")


@builder("body_range_signal")
def b_body_range(f, ctx, p):
    x = (f.body / np.where(f.rng > 0, f.rng, np.nan)) * (f.rng / f.atr)
    return _sample(f, x, _fwd(f, 6), range(5, f.B - 6, 6))


@builder("session_component_mean")
def b_component_mean(f, ctx, p):
    y = f.gap_pct if p["component"] == "overnight" else f.s_ret_oc
    return _session_rel(f, None, y)


@builder("excursion_asymmetry")
def b_excursion(f, ctx, p):
    k = 12
    fh = np.full(f.c.shape, np.nan)
    fl = np.full(f.c.shape, np.nan)
    fh[:, :-k] = f.window_high(k)[:, k:]
    fl[:, :-k] = f.window_low(k)[:, k:]
    y = ((fh - f.c) - (f.c - fl)) / f.atr
    slots = list(range(0, f.B - k, k))
    ys = y[:, slots]
    sess = np.repeat(np.arange(f.S)[:, None], len(slots), axis=1)
    ok = np.isfinite(ys)
    return RelationDef(y=ys[ok], session=sess[ok], mu0=0.0, se=SE_CLUSTER, unit="bar")


# ---------------------------------------------------------------------- domain J: setups


@builder("momentum_continuation")
def b_momentum(f, ctx, p):
    mv = f.move_atr(12)
    thr = float(p.get("move_atr", 2.5))
    cross = (np.abs(mv) >= thr) & ~(np.abs(_shift(mv)) >= thr)
    if p.get("regime_aligned"):
        tr = _bl(f, f.trend_regime)
        cross &= ((mv > 0) & (tr == "TREND_UP")) | ((mv < 0) & (tr == "TREND_DOWN"))
    return _event(cross, _sgn(mv), p)


@builder("mean_reversion_stretch")
def b_mean_rev(f, ctx, p):
    w = int(p.get("window", 20))
    ma = np.full(f.c.shape, np.nan)
    cs = np.cumsum(f.c, axis=1)
    ma[:, w - 1] = cs[:, w - 1] / w
    ma[:, w:] = (cs[:, w:] - cs[:, :-w]) / w
    dev = (f.c - ma) / f.atr
    thr = float(p.get("dev_atr", 2.5))
    cross = (np.abs(dev) >= thr) & ~(np.abs(_shift(dev)) >= thr)
    return _event(cross, _sgn(dev), p)


@builder("intraday_trend_pullback")
def b_intraday_pullback(f, ctx, p):
    trend = _shift(f.move_atr(36), 3)
    pb = _shift(f.move_atr(3))
    up = (trend >= 3) & (pb <= -1) & (f.body > 0)
    dn = (trend <= -3) & (pb >= 1) & (f.body < 0)
    return _event(*_two_sided(up, dn), p)


@builder("first_hour_directional")
def b_first_hour_dir(f, ctx, p):
    r = (f.c[:, B_HOUR - 1] / f.s_open - 1) * 100
    m = np.zeros(f.c.shape, dtype=bool)
    m[:, B_HOUR - 1] = np.abs(r) >= float(p.get("min_move_pct", 0.3))
    return _event(m, _bl(f, np.sign(r)).astype(int), p)


@builder("every_session_bar")
def b_every_session(f, ctx, p):
    m = np.zeros(f.c.shape, dtype=bool)
    m[:, int(p["bar"])] = True
    return _event(m, np.ones(f.c.shape, dtype=int), p)


@builder("trend_regime_overnight")
def b_trend_overnight(f, ctx, p):
    tr = f.trend_er
    m = np.zeros(f.c.shape, dtype=bool)
    m[:, f.B - 2] = np.abs(np.nan_to_num(tr)) >= 0.3
    return _event(m, _bl(f, np.sign(np.nan_to_num(tr))).astype(int), p)


@builder("m32_pattern")
def b_m32_pattern(f, ctx, p):
    """Events of an M3.2 pattern family (patterns.PATTERNS) mapped onto the frame."""
    key = "m32_events"
    if key not in ctx.cache:
        raise KeyError("M3.2 pattern events were not supplied to the discovery context")
    mask = np.zeros(f.c.shape, dtype=bool)
    direction = np.zeros(f.c.shape, dtype=int)
    for flat_i, d in ctx.cache[key].get(p["pattern_id"], ()):
        s, b = divmod(flat_i, f.B)
        mask[s, b] = True
        direction[s, b] = d
    return _event(mask, direction, p)


# ---------------------------------------------------------------------- generic (autonomous scanners)


@builder("slot_drift")
def b_slot_drift(f, ctx, p):
    m = np.zeros(f.c.shape, dtype=bool)
    m[:, int(p["bar"])] = True
    if p.get("weekday") is not None:
        m &= (f.weekday == int(p["weekday"]))[:, None]
    return _event(m, np.ones(f.c.shape, dtype=int), p)


@builder("subset_mean")
def b_subset_mean(f, ctx, p):
    """Mean of a session quantity on a calendar subset (weekday x segment, month)."""
    if p["quantity"] == "segment_return":
        a, b = int(p["from_bar"]), int(p["to_bar"])
        y = (f.c[:, b] / f.o[:, a] - 1) * 100
    else:
        y = f.s_ret_cc
    sel = np.ones(f.S, dtype=bool)
    if p.get("weekday") is not None:
        sel &= f.weekday == int(p["weekday"])
    if p.get("month") is not None:
        sel &= f.month == int(p["month"])
    return _session_rel(f, None, y, mask=sel)


def candle_code(f: MarketFrame, n: int) -> np.ndarray:
    """Code of the last n candle colours (bit = bullish) ending at b; -1 when unavailable or doji."""
    code = np.zeros(f.c.shape, dtype=int)
    ok = np.ones(f.c.shape, dtype=bool)
    for j in range(n):
        body = _shift(f.body, j) if j else f.body
        ok &= np.isfinite(body) & (body != 0)
        code = code * 2 + (np.nan_to_num(body) > 0)
    return np.where(ok, code, -1)


@builder("sequence_regime")
def b_sequence_regime(f, ctx, p):
    m = (candle_code(f, int(p["n"])) == int(p["code"]))
    if p.get("vol_regime"):
        m &= _bl(f, f.vol_regime == p["vol_regime"])
    return _event(m, np.ones(f.c.shape, dtype=int), p)


SCAN_FEATURES: dict[str, Callable[[MarketFrame], np.ndarray]] = {
    "move_atr_6": lambda f: f.move_atr(6),
    "move_atr_12": lambda f: f.move_atr(12),
    "move_atr_36": lambda f: f.move_atr(36),
    "range_atr_12": lambda f: f.window_range_atr(12),
    "body_fraction": lambda f: f.body / np.where(f.rng > 0, f.rng, np.nan),
    "upper_wick_fraction": lambda f: f.upper_wick / np.where(f.rng > 0, f.rng, np.nan),
    "lower_wick_fraction": lambda f: f.lower_wick / np.where(f.rng > 0, f.rng, np.nan),
    "dist_prev_high_atr": lambda f: (f.c - _pdh(f)) / f.atr,
    "dist_prev_low_atr": lambda f: (f.c - _pdl(f)) / f.atr,
    "dist_open_atr": lambda f: (f.c - _bl(f, f.s_open)) / f.atr,
    "dist_session_high_atr": lambda f: (f.c - f.session_high_incl) / f.atr,
    "bar_range_atr": lambda f: f.rng / f.atr,
}


@builder("feature_extreme")
def b_feature_extreme(f, ctx, p):
    x = SCAN_FEATURES[p["feature"]](f)
    m = x >= float(p["threshold"]) if p["side"] == "HIGH" else x <= float(p["threshold"])
    m = m & np.isfinite(x)
    return _event(m, np.ones(f.c.shape, dtype=int), p)


CONTEXT_FILTERS: dict[str, Callable[[MarketFrame, np.ndarray], np.ndarray]] = {
    "vol_regime_LOW": lambda f, d: _bl(f, f.vol_regime == "LOW"),
    "vol_regime_HIGH": lambda f, d: _bl(f, f.vol_regime == "HIGH"),
    "trend_aligned": lambda f, d: ((d > 0) & _bl(f, f.trend_regime == "TREND_UP"))
    | ((d < 0) & _bl(f, f.trend_regime == "TREND_DOWN")),
    "trend_opposed": lambda f, d: ((d > 0) & _bl(f, f.trend_regime == "TREND_DOWN"))
    | ((d < 0) & _bl(f, f.trend_regime == "TREND_UP")),
    "segment_OPENING": lambda f, d: np.broadcast_to(f.segments()[None, :] == "OPENING", d.shape),
    "segment_MIDDAY": lambda f, d: np.broadcast_to(f.segments()[None, :] == "MIDDAY", d.shape),
    "segment_CLOSING": lambda f, d: np.broadcast_to(f.segments()[None, :] == "CLOSING", d.shape),
    "gap_aligned": lambda f, d: np.sign(_bl(f, np.nan_to_num(f.gap_pct))) == d,
    "prev_range_high": lambda f, d: _bl(f, f.prev(_norm_range(f, f.s_range_pct)) >= 1.2),
}
BASE_CONDITIONS: dict[str, tuple[str, dict[str, Any]]] = {
    "breakout_prev_day": ("breakout_prev_day", {}),
    "rejection_prev_day": ("level_rejection_prev_day", {}),
    "strong_body": ("strong_body", {}),
    "momentum_exhaustion": ("momentum_exhaustion", {}),
    "compression_expansion": ("compression_expansion", {}),
    "or_breakout": ("or_breakout", {}),
    "pdc_cross": ("level_cross", {"level": "PDC"}),
    "open_recross": ("level_cross", {"level": "OPEN", "min_bar": 6}),
    "streak_4": ("candle_streak", {"n": 4}),
    "quiet_then_large": ("quiet_then_large", {}),
    "swing_break": ("swing_break", {}),
    "high_vol_bar": ("high_vol_bar", {}),
    "long_wick": ("long_wick", {}),
    "false_breakout": ("false_breakout_prev_day", {}),
}


@builder("condition_in_context")
def b_condition_context(f, ctx, p):
    name, base_params = BASE_CONDITIONS[p["base"]]
    ev = BUILDERS[name](f, ctx, {**base_params, **{k: v for k, v in p.items() if k in ("horizon", "exit")}})
    d = np.broadcast_to(ev.direction, ev.mask.shape)
    m = ev.mask & CONTEXT_FILTERS[p["context"]](f, d)
    return EventDef(m, ev.direction, ev.exit)


@builder("conditional_range")
def b_conditional_range(f, ctx, p):
    k = 12
    fh = np.full(f.c.shape, np.nan)
    fl = np.full(f.c.shape, np.nan)
    fh[:, :-k] = f.window_high(k)[:, k:]
    fl[:, :-k] = f.window_low(k)[:, k:]
    y = (fh - fl) / f.atr
    mask = (f.segments()[None, :] == p["segment"]) & _bl(f, f.vol_regime == p["vol_regime"])
    slots = range(0, f.B - k, 3)
    rel = _sample(f, np.zeros(f.c.shape), y, slots, mask=mask)
    return RelationDef(y=rel.y, session=rel.session, mu0=float(p["mu0"]), se=SE_CLUSTER, unit="bar")


# ---------------------------------------------------------------------- pre-specified library


_EVENT_NULL = ("The forward return after the condition, in the tested direction, has zero mean and zero median "
               "(no directional information).")
_REL_NULL = "The slope of the outcome on the predictor is zero (no relation)."
_MEAN_NULL = "The mean of the measured quantity equals the stated null value."
_ECON_NULL = "The mean net return per trade after the approved costs is zero or negative."


def _ev(hid, domain, title, bld, params, motivation, prior="", *, claim=CLAIM_DIRECTION, fixed_sign=None,
        components=(), sensitivity=(), variables=()) -> HypothesisSpec:
    ex = _exit(params)
    what = ("net return per trade after the approved costs is positive" if claim == CLAIM_ECONOMIC else
            "forward return has a consistent direction (continuation or reversal, fixed from the discovery period)")
    return HypothesisSpec(
        hypothesis_id=hid, title=title, domain=domain, origin=ORIGIN_PRESPECIFIED, kind=KIND_EVENT, claim=claim,
        motivation=motivation, statement=f"After: {title}. Over {ex.label()} from the next bar's open, the {what}.",
        null_hypothesis=_ECON_NULL if claim == CLAIM_ECONOMIC else _EVENT_NULL,
        measurement=("Decision at the bar close; entry at the next bar's open; exit " + ex.label()
                     + "; single position (no overlapping trades); gross and net (approved costs) returns, MFE, MAE."),
        builder=bld, params=dict(params), variables=tuple(variables) or ("condition at bar close", "forward return"),
        sample_requirements={"discovery": 30, "confirmation": 20, "holdout": 20}, sensitivity=tuple(sensitivity),
        components=tuple(components), prior_expectation=prior, fixed_sign=fixed_sign)


def _rel(hid, domain, title, bld, params, motivation, x_label, y_label, prior="", *, mean_mu0: str | None = None,
         sensitivity=()) -> HypothesisSpec:
    if mean_mu0 is not None:
        statement = f"{title}: the mean of {y_label} differs from {mean_mu0} in a consistent direction."
        null = _MEAN_NULL + f" (null value: {mean_mu0})"
    else:
        statement = f"{title}: {x_label} predicts {y_label} with a consistent slope sign out of sample."
        null = _REL_NULL
    return HypothesisSpec(
        hypothesis_id=hid, title=title, domain=domain, origin=ORIGIN_PRESPECIFIED, kind=KIND_RELATION,
        claim=CLAIM_RELATION, motivation=motivation, statement=statement, null_hypothesis=null,
        measurement=f"Predictor: {x_label or '(none: mean test)'}; outcome: {y_label}. Robust slope / mean test "
                    "(cluster-by-session for intraday data, Newey-West HAC for session series).",
        builder=bld, params=dict(params), variables=tuple(v for v in (x_label, y_label) if v),
        sample_requirements={"discovery": 100, "confirmation": 100, "holdout": 100}, sensitivity=tuple(sensitivity),
        prior_expectation=prior)


def _untestable(hid, domain, title, reason, motivation) -> HypothesisSpec:
    return HypothesisSpec(
        hypothesis_id=hid, title=title, domain=domain, origin=ORIGIN_PRESPECIFIED, kind=KIND_UNTESTABLE,
        claim=CLAIM_RELATION, motivation=motivation, statement=f"{title} (not testable with the available data).",
        null_hypothesis="Not evaluated.", measurement="Not evaluated.", builder="", untestable_reason=reason,
        data_requirements=("Verified external data not available",))


def _brk(stop, target, hold) -> dict[str, Any]:
    return {"exit": EXIT_BRACKET, "stop_atr": stop, "target_atr": target, "horizon": hold}


def _grid(stop, target) -> tuple[dict[str, Any], ...]:
    return tuple({"stop_atr": s, "target_atr": t} for s in (stop * 0.67, stop, stop * 1.5)
                 for t in (target * 0.67, target, target * 1.5) if (s, t) != (stop, target))


M32_PATTERN_IDS = ("trend_continuation", "trend_reversal", "swing_breakout", "swing_breakdown", "range_expansion",
                   "range_contraction", "volatility_shift_high", "momentum_ignition", "pullback_recovery",
                   "opening_segment_continuation", "nifty_index_decision_v1.momentum_setup")


def prespecified_specs() -> list[HypothesisSpec]:
    H6, H12 = {"horizon": 6}, {"horizon": 12}
    close = {"exit": EXIT_CLOSE, "horizon": 75}
    s: list[HypothesisSpec] = [
        # A. price action
        _ev("A01", "A", "False breakout of the previous-day high/low (close back inside within 3 bars)",
            "false_breakout_prev_day", {"lookback": 3, **H6}, "Brief A: false breakouts.", "reversal"),
        _ev("A02", "A", "First close beyond the previous-day high/low (breakout)", "breakout_prev_day", H12,
            "Brief A: breakout continuation.", "continuation"),
        _ev("A03", "A", "Breakout beyond the previous-day extreme on a large bar (range >= 2 ATR)",
            "breakout_prev_day", {"min_range_atr": 2.0, **H12}, "Brief A: breakout exhaustion.", "reversal"),
        _ev("A04", "A", "Test and rejection of the previous-day high/low (wick >= 50% of the bar)",
            "level_rejection_prev_day", H6, "Brief A: rejection after testing previous highs and lows.", "reversal"),
        _ev("A05", "A", "Second re-test without a close beyond the session extreme", "repeated_rejection_session_extreme",
            {"min_tests": 2, **H6}, "Brief A: repeated rejection around the same price region.", "reversal"),
        _ev("A06", "A", "Long-wick rejection bar (wick >= 60%, range >= 1.5 ATR)", "long_wick", H6,
            "Brief A: long-wick rejection behaviour.", "move away from the wick"),
        _ev("A07", "A", "Strong-body bar (body >= 80% of range, range >= 1.5 ATR)", "strong_body", H6,
            "Brief A: strong-body continuation.", "continuation"),
        _ev("A08", "A", "Momentum exhaustion (12-bar move >= 3 ATR, then a small body)", "momentum_exhaustion", H6,
            "Brief A: momentum exhaustion.", "reversal"),
        _ev("A09", "A", "Sharp reversal bar after an extended move (>= 3 ATR in 12 bars)", "sharp_reversal", H6,
            "Brief A: sharp reversal after extended movement.", "continuation of the reversal"),
        _ev("A10", "A", "Consolidation after a strong move (2.5 ATR move, then 6 quiet bars)",
            "consolidation_after_move", H12, "Brief A: consolidation following a strong directional move.",
            "continuation"),
        _ev("A11", "A", "Failed reversal attempt inside a trend", "failed_reversal", H6,
            "Brief A: failed reversal attempts.", "trend continuation"),
        _ev("A12", "A", "Compression (12-bar range <= 2 ATR) then an expansion bar", "compression_expansion", H12,
            "Brief A: compression before expansion.", "continuation"),
        _ev("A13", "A", "Expansion bar (>= 2 ATR) followed by an immediate retracement", "expansion_retracement", H6,
            "Brief A: expansion followed by immediate retracement.", "unclear"),
        _ev("A14", "A", "Repeated failed attempts at new session extremes (>= 3 in 12 bars)",
            "repeated_failed_attempts", H6, "Brief A: repeated directional attempts that fail.", "reversal"),
        _rel("A15", "A", "Bullish versus bearish large-candle follow-through asymmetry", "large_candle_asymmetry",
             {"horizon": 6}, "Brief A: asymmetric bullish versus bearish behaviour.",
             "large candle is bullish (1) or bearish (0)", "6-bar return in the candle's direction (gross %)"),
        # B. volatility
        _rel("B01", "B", "Intraday volatility clustering", "vol_clustering_intraday", {"window": 12},
             "Brief B: volatility clustering.", "mean |return| of the last 12 bars / prior 20-session volatility",
             "mean |return| of the next 12 bars / prior 20-session volatility", "positive"),
        _rel("B02", "B", "Volatility persistence across sessions", "vol_persistence_sessions", {},
             "Brief B: persistence across sessions.", "previous session range / trailing 20-session mean",
             "session range / trailing 20-session mean", "positive"),
        _rel("B03", "B", "Range compression and the next 12 bars' range", "compression_future_range", {"window": 12},
             "Brief B: range compression and expansion.", "12-bar range in ATR", "next 12-bar range in ATR"),
        _ev("B04", "B", "Two consecutive large same-direction candles (>= 1.5 ATR)", "consecutive_large_candles", H6,
            "Brief B: consecutive large-candle sequences.", "continuation"),
        _rel("B05", "B", "Large-candle frequency and subsequent range", "large_candle_count_future_range", {},
             "Brief B: large-candle frequency.", "number of >= 1.5 ATR bars in the last 6", "next 6-bar range in ATR",
             "positive"),
        _rel("B06", "B", "Volatility after unusually quiet periods", "vol_after_quiet", {},
             "Brief B: volatility following quiet periods.", "log(5-session / 60-session mean range)",
             "log(session range / 60-session mean range)"),
        _rel("B07", "B", "Volatility after gap openings", "vol_after_gap", {},
             "Brief B: volatility after gap openings.", "|opening gap| / trailing mean range",
             "session range / trailing mean range", "positive"),
        _rel("B08", "B", "Opening volatility and session reversal", "opening_vol_reversal", {},
             "Brief B: volatility before session reversals.", "first-hour range / trailing mean range",
             "rest of session reverses the first-hour direction (1/0)"),
        _rel("B09", "B", "Opening 30-minute volatility and later session range", "opening_vol_rest_range", {},
             "Brief B: opening volatility and later session behaviour.", "log(normalised opening-30-minute range)",
             "log(normalised range of the rest of the session)", "positive"),
        _ev("B10", "B", "Very high-volatility bar (range >= 2.5 ATR)", "high_vol_bar", H12,
            "Brief B: does high volatility predict continuation or reversal?", "unclear"),
        _ev("B11", "B", "ATR expansion (>= 30% in 12 bars) with a directional move", "atr_expansion_direction", H12,
            "Brief B: ATR expansion.", "continuation"),
        # C. intraday
        _rel("C01", "C", "Opening 5-minute bar and the rest of the first hour", "early_to_later_return",
             {"early_bars": 1, "to_bar": B_HOUR - 1}, "Brief C: opening 5-minute behaviour.",
             "first-bar return %", "return to the end of the first hour %"),
        _rel("C02", "C", "Opening 15 minutes and the rest of the session", "early_to_later_return", {"early_bars": 3},
             "Brief C: opening 15-minute behaviour.", "first-15-minute return %", "return from 09:30 to the close %"),
        _rel("C03", "C", "Opening 30 minutes and the rest of the session", "early_to_later_return", {"early_bars": 6},
             "Brief C: opening 30-minute behaviour.", "first-30-minute return %", "return from 09:45 to the close %"),
        _rel("C04", "C", "First hour and the rest of the session", "early_to_later_return", {"early_bars": 12},
             "Brief C: first-hour directional bias.", "first-hour return %", "return from 10:15 to the close %"),
        _rel("C05", "C", "First-hour directional bias", "first_hour_bias", {}, "Brief C: first-hour bias.", "",
             "first-hour return %", mean_mu0="0"),
        _ev("C06", "C", "First close beyond the 30-minute opening range", "or_breakout", close,
            "Brief C: opening range breakouts.", "continuation"),
        _ev("C07", "C", "Opening-range breakout that closes back inside within 2 bars", "or_breakout_failure", H12,
            "Brief C: opening range failures.", "reversal"),
        _rel("C08", "C", "Morning direction and the rest of the session", "early_to_later_return",
             {"early_bars": B_1130}, "Brief C: morning continuation.", "09:15-11:30 return %",
             "11:30-close return %"),
        _rel("C09", "C", "Midday compression and afternoon expansion", "range_ratio_relation", {},
             "Brief C: midday compression / afternoon expansion.", "log(midday range / morning range)",
             "log(afternoon range / morning range)"),
        _rel("C10", "C", "Afternoon bars are wider than midday bars", "afternoon_expansion", {},
             "Brief C: afternoon expansion.", "", "log(mean afternoon bar range / mean midday bar range)",
             mean_mu0="0"),
        _rel("C11", "C", "Last-hour behaviour after the session's direction to 14:30", "early_to_later_return",
             {"early_bars": B_1430}, "Brief C: last-hour reversals.", "09:15-14:30 return %", "14:30-close return %"),
        _rel("C12", "C", "Directional persistence between consecutive session segments", "segment_persistence", {},
             "Brief C: persistence across segments.", "segment return %", "next segment return %"),
        _rel("C13", "C", "Session high or low formed in the opening 30 minutes, versus a random walk",
             "extremes_in_opening", {"bars": B_OR30}, "Brief C: intraday high and low formation times.", "",
             "session extreme in bars 1-6 (1/0)", "more often than a random walk",
             mean_mu0="volatility-matched random-walk probability"),
        _rel("C14", "C", "Session range predicted by first-hour range", "early_range_session_range", {},
             "Brief C: is session range predictable from early behaviour?", "log(normalised first-hour range)",
             "log(normalised range of the rest of the session, 10:15-15:30)", "positive"),
        _rel("C15", "C", "Fraction of the first-hour move retraced by the close", "early_move_retraced", {},
             "Brief C: is early movement commonly retraced?", "|first-hour move| / trailing mean range",
             "fraction of the first-hour move retraced by the close"),
        # D. price memory
        _ev("D01", "D", "First touch of the previous-day high/low", "prev_day_first_touch", H6,
            "Brief D: first-touch behaviour at previous-day extremes.", "unclear"),
        _ev("D02", "D", "First cross of the previous-day close", "level_cross", {"level": "PDC", **H6},
            "Brief D: previous-day close.", "unclear"),
        _ev("D03", "D", "First cross of the previous-day range midpoint", "level_cross", {"level": "PDMID", **H6},
            "Brief D: previous-day midpoint.", "unclear"),
        _ev("D04", "D", "Re-cross of the session open after 09:45", "level_cross", {"level": "OPEN", "min_bar": 6, **H6},
            "Brief D: current-day opening price.", "unclear"),
        _ev("D05", "D", "Break and retest of the 30-minute opening range", "or_retest", H12,
            "Brief D: break and retest behaviour.", "continuation"),
        _ev("D06", "D", "Close beyond the latest confirmed intraday swing high/low", "swing_break", H6,
            "Brief D: recent swing highs and lows.", "continuation"),
        _rel("D07", "D", "Prior tests of the previous-day extreme before the break", "level_tests_before_break", {},
             "Brief D: does the number of prior tests change outcomes?", "number of prior tests in the session",
             "6-bar return after the break, in the break direction"),
        _ev("D08", "D", "Close through a round 100-point level", "round_number_cross", {"step": 100, **H6},
            "Brief D: round-number price regions.", "unclear"),
        _rel("D09", "D", "Rejection at round 100-point levels versus 50-point levels", "round_number_rejection", {},
             "Brief D: rejection probability at round numbers.", "level is a multiple of 100 (1) or of 50 only (0)",
             "touch bar closes back on the original side (1/0)", "more rejection at round levels"),
        _rel("D10", "D", "Approach momentum at the previous-day extreme", "touch_approach_momentum", {},
             "Brief D: approach with increasing or decreasing momentum.",
             "6-bar approach move in ATR (in the touch direction)", "6-bar return after the touch, same direction"),
        # E. sequences
        _rel("E01", "E", "Lag-1 autocorrelation of 5-minute returns", "autocorr", {"lag": 1},
             "Brief E: lagged returns and autocorrelation.", "bar return %", "next bar return %"),
        _rel("E02", "E", "Lag-2 autocorrelation of 5-minute returns", "autocorr", {"lag": 2},
             "Brief E: autocorrelation at multiple lags.", "bar return %", "return two bars later %"),
        _rel("E03", "E", "30-minute momentum/reversal (6-bar return vs next 6 bars)", "multi_bar_memory", {"k": 6},
             "Brief E: previous five/ten/twenty-candle structure.", "last 6-bar return %", "next 6-bar return %"),
        _ev("E04", "E", "Four consecutive same-colour candles", "candle_streak", {"n": 4, **H6},
            "Brief E: consecutive bullish and bearish candles.", "reversal"),
        _ev("E05", "E", "Six consecutive same-colour candles", "candle_streak", {"n": 6, **H6},
            "Brief E: reversal after consecutive same-direction candles.", "reversal"),
        _ev("E06", "E", "Four alternating candles", "alternating_candles", {"horizon": 3},
            "Brief E: alternating directional candles.", "unclear"),
        _ev("E07", "E", "Three same-direction candles with expanding bodies", "body_expansion", H6,
            "Brief E: candle body expansion.", "continuation"),
        _rel("E08", "E", "Wick asymmetry over the last 6 bars", "wick_asymmetry", {},
             "Brief E: wick asymmetry.", "(lower - upper wicks) / total range, last 6 bars", "next 6-bar return %"),
        _ev("E09", "E", "Large candle (>= 2 ATR) followed by a small candle (<= 0.5 ATR)", "large_then_small", H6,
            "Brief E: large candle followed by small candle.", "continuation"),
        _ev("E10", "E", "Six small candles followed by a large directional candle", "quiet_then_large", H6,
            "Brief E: small candles followed by a large candle.", "continuation"),
        _rel("E11", "E", "Share of bullish candles in the last 20 bars", "up_fraction", {"k": 20},
             "Brief E: previous twenty-candle structure.", "fraction of bullish bars (last 20)", "next 12-bar return %"),
        _rel("E12", "E", "Lag-1 autocorrelation in HIGH-volatility regimes", "autocorr", {"lag": 1, "vol_regime": "HIGH"},
             "Brief E: does memory differ by volatility regime?", "bar return % (HIGH regime)", "next bar return %"),
        _rel("E13", "E", "Lag-1 autocorrelation in LOW-volatility regimes", "autocorr", {"lag": 1, "vol_regime": "LOW"},
             "Brief E: does memory differ by volatility regime?", "bar return % (LOW regime)", "next bar return %"),
        _rel("E14", "E", "Lag-1 autocorrelation in the opening segment", "autocorr", {"lag": 1, "segment": "OPENING"},
             "Brief E: does memory differ by time of day?", "bar return % (09:15-09:45)", "next bar return %"),
        _rel("E15", "E", "Lag-1 autocorrelation in the midday segment", "autocorr", {"lag": 1, "segment": "MIDDAY"},
             "Brief E: does memory differ by time of day?", "bar return % (11:30-14:30)", "next bar return %"),
        # F. regimes
        _rel("F01", "F", "Causal volatility regime persistence", "vol_regime_persistence", {},
             "Brief F: regime duration and persistence.", "rank of prior 20-session volatility",
             "rank of today's volatility in the prior 250 sessions", "positive"),
        _rel("F02", "F", "Trend regime follow-through", "trend_regime_followthrough", {},
             "Brief F: trend strength and directional persistence.", "signed 10-session efficiency ratio",
             "next session close-to-close return %"),
        _rel("F03", "F", "Transition into the HIGH volatility regime and large moves", "vol_transition_move", {},
             "Brief F: do regime transitions precede significant movement?", "session is a new HIGH-regime entry (1/0)",
             "|session return| / trailing mean |return|"),
        _rel("F04", "F", "Data-driven (k-means) regimes predict session range", "kmeans_regime_predictive",
             {"k": 4, "target": "range"}, "Brief F: alternative data-driven regime classification.",
             "regime's discovery-period mean log range", "log(normalised session range)", "positive"),
        _rel("F05", "F", "Data-driven (k-means) regimes predict session direction", "kmeans_regime_predictive",
             {"k": 4, "target": "direction"}, "Brief F: do regimes carry directional information?",
             "regime's discovery-period mean open-to-close return", "session open-to-close return %"),
        _rel("F06", "F", "Intraday memory regime persistence", "memory_regime_persistence", {},
             "Brief F: directional autocorrelation as a regime dimension.",
             "mean within-session lag-1 autocorrelation (prior 20 sessions)", "today's within-session autocorrelation"),
        # G. calendar
        _rel("G01", "G", "Monday sessions have a different range", "calendar_relation", {"kind": "monday_range"},
             "Brief G: day-of-week effects.", "session is a Monday (1/0)", "normalised session range"),
        _rel("G02", "G", "Gaps after weekends versus weekday gaps", "calendar_relation", {"kind": "weekend_gap"},
             "Brief G: gap behaviour following closures.", "previous session >= 3 calendar days earlier (1/0)",
             "|gap| / trailing mean range"),
        _rel("G03", "G", "Turn-of-month sessions (last + first 3) return", "calendar_relation", {"kind": "turn_of_month"},
             "Brief G: month-end behaviour.", "turn-of-month session (1/0)", "close-to-close return %"),
        _rel("G04", "G", "Quarter turn sessions return", "calendar_relation", {"kind": "quarter_turn"},
             "Brief G: beginning and end of quarters.", "quarter-turn session (1/0)", "close-to-close return %"),
        _rel("G05", "G", "Last session of the month (open-to-close)", "calendar_relation", {"kind": "month_last_session"},
             "Brief G: month-end behaviour.", "last session of the month (1/0)", "open-to-close return %"),
        _rel("G06", "G", "Gap size after closures longer than a weekend (data-derived)", "calendar_relation",
             {"kind": "post_closure_gap"}, "Brief G: holiday-adjacent behaviour (closure dates derived from the data; "
             "unverified before 2024).", "session follows a longer closure (1/0)", "|gap| / trailing mean range"),
        _rel("G07", "G", "Session before a longer closure (data-derived)", "calendar_relation", {"kind": "pre_closure"},
             "Brief G: holiday-adjacent behaviour (unverified before 2024).", "next session is after a longer closure",
             "open-to-close return %"),
        _rel("G08", "G", "Session after an unusually large move (top decile)", "calendar_relation",
             {"kind": "post_large_move"}, "Brief G: first session after unusually large moves.",
             "previous session return % (top-decile |moves| only)", "session close-to-close return %"),
        _untestable("G09", "G", "Expiry-related calendar effects",
                    "No verified historical NIFTY expiry dates are available (the NSE calendar file has none and "
                    "expiry weekdays changed over 2015-2026); expiry dates must not be invented.",
                    "Brief G: verified expiry-related effects only."),
        _untestable("G10", "G", "Special-session behaviour (Muhurat, budget Saturdays)",
                    "Special sessions are excluded upstream by the quality checks (5 sessions); no clean sample.",
                    "Brief G: special-session behaviour."),
        _untestable("G11", "G", "Economic-news / event-driven effects",
                    "No verified external event dataset is available; event labels must not be invented.",
                    "Brief G: event effects only with a verified external dataset."),
        # H. interactions (components listed for the combination comparison)
        _ev("H01", "H", "Opening-range breakout after a quiet previous session", "or_breakout",
            {"max_prev_range_norm": 0.8, **close}, "Brief H: volatility contraction + opening range breakout.",
            "continuation", components=("C06",)),
        _ev("H02", "H", "Rejection at the previous-day extreme after a trending previous session",
            "rejection_after_prev_trend", {"prev_ret_pct": 0.5, **H6},
            "Brief H: previous-day trend + current-day rejection.", "reversal", components=("A04",)),
        _ev("H03", "H", "Large candle (>= 2 ATR) followed by a failed continuation bar", "large_failed_continuation",
            H6, "Brief H: large directional candle + failed continuation.", "reversal", components=("A13", "E09")),
        _ev("H04", "H", "Strong-body bar in the opening segment of a HIGH-volatility regime", "strong_body",
            {"vol_regime": "HIGH", "segment": "OPENING", **H6}, "Brief H: high volatility + time of day.",
            "continuation", components=("A07",)),
        _ev("H05", "H", "Rejection at the previous-day extreme after a >= 2 ATR approach", "rejection_with_exhaustion",
            H6, "Brief H: price-level rejection + momentum exhaustion.", "reversal", components=("A04", "A08")),
        _ev("H06", "H", "Pullback-and-resume bar inside a 10-session trend regime", "trend_regime_pullback", H12,
            "Brief H: trend regime + pullback structure.", "continuation", components=("H06C",)),
        _ev("H06C", "H", "Pullback-and-resume bar without the trend-regime filter (component of H06)",
            "trend_regime_pullback", {"regime_filter": False, **H12}, "Component for the H06 comparison.",
            "continuation"),
        _ev("H07", "H", "First-hour direction carried into the afternoon after midday compression",
            "opening_direction_afternoon", {"max_mid_morning_ratio": 0.6, **close},
            "Brief H: opening direction + midday compression.", "continuation", components=("H07C",)),
        _ev("H07C", "H", "First-hour direction carried into the afternoon (component of H07)",
            "opening_direction_afternoon", close, "Component for the H07 comparison.", "continuation"),
        _ev("H08", "H", "Opening gap (>= 0.3%) after a wide previous session", "gap_fade",
            {"min_gap_pct": 0.3, "min_prev_range_norm": 1.2, **H12}, "Brief H: prior-session range + current opening.",
            "gap fade", components=("H08C",)),
        _ev("H08C", "H", "Opening gap (>= 0.3%) (component of H08)", "gap_fade", {"min_gap_pct": 0.3, **H12},
            "Component for the H08 comparison.", "gap fade"),
        _ev("H09", "H", "Repeated session-extreme tests with declining bar ranges", "repeated_rejection_session_extreme",
            {"min_tests": 2, "declining_ranges": True, **H6}, "Brief H: repeated level tests + declining momentum.",
            "reversal", components=("A05",)),
        # I. statistical
        _rel("I01", "I", "Direction of extreme 5-minute moves (> 3 sigma)", "tail_direction", {"k_sigma": 3.0},
             "Brief I: tail behaviour and up/down asymmetry.", "", "extreme bar is down (1/0)", mean_mu0="0.5"),
        _rel("I02", "I", "Signed body size x range and the next 30 minutes", "body_range_signal", {},
             "Brief I: candle range, body size and subsequent return.", "signed body fraction x range in ATR",
             "next 6-bar return %"),
        _rel("I03", "I", "Overnight (gap) return drift", "session_component_mean", {"component": "overnight"},
             "Brief I: where does the index drift accrue?", "", "overnight gap return %", mean_mu0="0"),
        _rel("I04", "I", "Intraday (open-to-close) return drift", "session_component_mean", {"component": "intraday"},
             "Brief I: where does the index drift accrue?", "", "open-to-close return %", mean_mu0="0"),
        _rel("I05", "I", "Upside versus downside excursion over 12 bars", "excursion_asymmetry", {},
             "Brief I: asymmetry between upward and downward movements.", "",
             "(max up excursion - max down excursion) / ATR over the next 12 bars", mean_mu0="0"),
        # J. setups (fixed direction, approved costs)
        _ev("J01", "J", "Momentum continuation setup (12-bar move crosses 2.5 ATR)", "momentum_continuation",
            {"move_atr": 2.5, **_brk(1.5, 3.0, 24)}, "Brief J: momentum continuation.", claim=CLAIM_ECONOMIC,
            fixed_sign=1, sensitivity=_grid(1.5, 3.0)),
        _ev("J02", "J", "Mean-reversion setup (price 2.5 ATR from its 20-bar mean, fade)", "mean_reversion_stretch",
            {"dev_atr": 2.5, **_brk(1.5, 1.5, 12)}, "Brief J: mean reversion.", claim=CLAIM_ECONOMIC, fixed_sign=-1,
            sensitivity=_grid(1.5, 1.5)),
        _ev("J03", "J", "Failed-breakout reversal setup (fade A01)", "false_breakout_prev_day",
            {"lookback": 3, **_brk(1.0, 2.0, 24)}, "Brief J: failed breakout reversal.", claim=CLAIM_ECONOMIC,
            fixed_sign=-1, sensitivity=_grid(1.0, 2.0)),
        _ev("J04", "J", "Opening-range breakout setup (stop at the range midpoint, exit at the close)", "or_breakout",
            {"stop_or_mid": True, **_brk(1.0, None, 75)}, "Brief J: range breakout.", claim=CLAIM_ECONOMIC,
            fixed_sign=1, sensitivity=({"stop_or_mid": False, "stop_atr": 1.0}, {"stop_or_mid": False, "stop_atr": 2.0})),
        _ev("J05", "J", "Breakout-and-retest setup (opening range)", "or_retest", _brk(1.0, 2.0, 36),
            "Brief J: breakout and retest.", claim=CLAIM_ECONOMIC, fixed_sign=1, sensitivity=_grid(1.0, 2.0)),
        _ev("J06", "J", "Pullback continuation setup inside an intraday trend", "intraday_trend_pullback",
            _brk(1.5, 2.5, 24), "Brief J: pullback continuation.", claim=CLAIM_ECONOMIC, fixed_sign=1,
            sensitivity=_grid(1.5, 2.5)),
        _ev("J07", "J", "Volatility-expansion setup (compression then expansion bar)", "compression_expansion",
            _brk(1.0, 2.0, 24), "Brief J: volatility expansion.", claim=CLAIM_ECONOMIC, fixed_sign=1,
            sensitivity=_grid(1.0, 2.0)),
        _ev("J08", "J", "Session-level directional setup (first hour >= 0.3%, hold to close)", "first_hour_directional",
            {"min_move_pct": 0.3, **close}, "Brief J: session-level directional setups.", claim=CLAIM_ECONOMIC,
            fixed_sign=1, sensitivity=({"min_move_pct": 0.2}, {"min_move_pct": 0.5})),
        _ev("J09", "J", "Regime-conditioned momentum (J01 only when aligned with the 10-session trend)",
            "momentum_continuation", {"move_atr": 2.5, "regime_aligned": True, **_brk(1.5, 3.0, 24)},
            "Brief J: regime-conditioned setups.", claim=CLAIM_ECONOMIC, fixed_sign=1, components=("J01",),
            sensitivity=_grid(1.5, 3.0)),
        _ev("J10", "J", "Multi-condition setup: quiet previous session + opening-range breakout", "or_breakout",
            {"max_prev_range_norm": 0.8, "stop_or_mid": True, **_brk(1.0, None, 75)},
            "Brief J: multi-condition setups.", claim=CLAIM_ECONOMIC, fixed_sign=1, components=("J04",),
            sensitivity=({"max_prev_range_norm": 0.7}, {"max_prev_range_norm": 0.9})),
        _ev("J11", "J", "Overnight hold (buy at the last bar's open, sell at the next open)", "every_session_bar",
            {"bar": 73, "exit": EXIT_NEXT_OPEN, "horizon": 1}, "Brief J/I: longer holding horizons and where the drift "
            "accrues.", claim=CLAIM_ECONOMIC, fixed_sign=1),
        _ev("J12", "J", "Intraday hold (buy at 09:20 open, sell at the close)", "every_session_bar",
            {"bar": 0, **close}, "Brief J: session-level holding.", claim=CLAIM_ECONOMIC, fixed_sign=1),
        _ev("J13", "J", "Multi-session hold in the 10-session trend direction (to the next close)",
            "trend_regime_overnight", {"exit": EXIT_NEXT_CLOSE, "horizon": 75},
            "Brief J: longer holding horizons.", claim=CLAIM_ECONOMIC),
    ]
    for i, pid in enumerate(M32_PATTERN_IDS, start=1):
        s.append(_ev(f"J2{i:02d}", "J", f"M3.2 pattern '{pid}' held to the session close (longer horizon)", "m32_pattern",
                     {"pattern_id": pid, **close}, "Brief J: longer holding horizons as one experiment family; "
                     "directly comparable to the M3.2 6/12-bar results.", claim=CLAIM_ECONOMIC,
                     sensitivity=({"exit": EXIT_TIME, "horizon": 24}, {"exit": EXIT_TIME, "horizon": 48})))
    return s


def variant_params(spec: HypothesisSpec) -> list[dict[str, Any]]:
    """Parameter-sensitivity variants: declared ones, else horizon neighbours for time exits."""
    if spec.sensitivity:
        return [{**spec.params, **v} for v in spec.sensitivity]
    if spec.kind == KIND_EVENT and spec.params.get("exit", EXIT_TIME) == EXIT_TIME and "horizon" in spec.params:
        h = int(spec.params["horizon"])
        return [{**spec.params, "horizon": v} for v in sorted({max(1, h // 2), min(36, h * 2)}) if v != h]
    return []


__all__ = ["BASE_CONDITIONS", "BUILDERS", "CONTEXT_FILTERS", "Context", "LIBRARY_VERSION", "M32_PATTERN_IDS",
           "SCAN_FEATURES", "build", "candle_code", "kmeans_regimes", "prespecified_specs", "variant_params"]
