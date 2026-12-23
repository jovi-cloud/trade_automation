"""M3.4 research program: previous-session levels, level context and volatility intelligence.

Runs through the M3.3 engine (same split, measurement, statistics, Bonferroni family, robustness
checks and append-only store) as a separate, versioned program published to its own store file.
Hypothesis families (all registered before any confirmation / holdout use):
  L  level events (trade-like, costs applied), level-versus-placebo tests, PDH/PDL symmetry and
     repeated-touch (level memory) tests
  M  opening classes, previous-range classes, level-visit sequences, pre-specified interactions
     and autonomous interaction candidates (scanner S8, discovery data only, full screening log)
  V  volatility forecast comparisons against baselines and expansion / contraction conditions
Descriptive analyses (no hypothesis status) cover every behaviour table in the M3.4 brief.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Any, Callable

import numpy as np

from . import levels as LV
from . import volatility as V
from .evaluation import Periods
from .frame import MarketFrame
from .hypotheses import (
    ORIGIN_AUTONOMOUS,
    HypothesisSpec,
)
from .library import B_1130, B_1330, Context, _ev, _fwd, _rel, builder
from .measures import EventDef, ExitSpec, RelationDef
from .stats import SE_HAC, mean_test

M34_PROGRAM_VERSION = "program.m34.v1"
M34_LIMITATIONS = (
    "M3.4 reuses the M3.3 chronological split; the holdout period has now been examined by M3.2, M3.3 and M3.4 "
    "families. No parameter was tuned on it, but only genuinely new (forward) data is an independent test.",
    "PDH/PDL/midpoint come from the previous complete regular session; sessions after an abnormal (partial, "
    "missing-interval, short, special or weekend) session are excluded from level research.",
    "Sweeps / liquidity-trap labels are price-action proxies only: no order-book, stop-order or participant data.",
    "The midpoint is the arithmetic midpoint of the previous range; no volume exists, so it is not VWAP or POC.",
    "Volatility forecasts are research diagnostics; no live risk, stop, sizing or qualification setting uses them.",
)
SEQ_LEVELS = ("PDH", "MID", "PDL")


# ---------------------------------------------------------------------- shared session helpers


def _pol(p: dict[str, Any]) -> LV.LevelPolicy:
    return LV.LevelPolicy.from_params(p)


def visits(f: MarketFrame, ctx: Context, pol: LV.LevelPolicy) -> dict[str, np.ndarray]:
    """First bar each level is visited (bar range within tau_touch of the level), -1 if never."""
    key = ("visits", f._get("m34_content_hash", f.content_hash), pol.key())
    if key in ctx.cache:
        return ctx.cache[key]
    ls = LV.level_set(f, ctx)
    tt = pol.tau_touch * ls.unit(pol.norm)
    out = {}
    for name in SEQ_LEVELS:
        L = ls.level(name)
        hit = (f.l <= (L + tt)[:, None]) & (f.h >= (L - tt)[:, None]) & ls.eligible[:, None]
        first = np.where(hit.any(axis=1), hit.argmax(axis=1), -1)
        out[name] = first
        out[name + "_hit"] = hit
    ctx.cache[key] = out
    return out


def sequence_labels(f: MarketFrame, ctx: Context, pol: LV.LevelPolicy) -> np.ndarray:
    v = visits(f, ctx, pol)
    ls = LV.level_set(f, ctx)
    lab = np.array(["UNAVAILABLE"] * f.S, dtype=object)
    for s in np.nonzero(ls.eligible)[0]:
        seen = sorted((v[n][s], i, n) for i, n in enumerate(SEQ_LEVELS) if v[n][s] >= 0)
        if not seen:
            lab[s] = "NONE"
            continue
        parts, last_bar = [], None
        for b, _i, n in seen:
            parts.append(("=" if b == last_bar else ">") + n)
            last_bar = b
        lab[s] = "".join(parts)[1:]
    return lab


def _reach_from_bar_table(f: MarketFrame, ctx: Context, pol: LV.LevelPolicy) -> dict[str, Any]:
    """DISCOVERY probability that price travels z units (minus the touch tolerance) within the rest
    of the session from the close of a bar, by side and remaining-bars bin."""
    key = ("reach_from_bar", f._get("m34_content_hash", f.content_hash), pol.key(), ctx.discovery_end)
    if key in ctx.cache:
        return ctx.cache[key]
    ls = LV.level_set(f, ctx)
    u = ls.unit(pol.norm)
    d = ctx.discovery_end
    sel = np.nonzero(ls.eligible[:d])[0]
    fut_hi = np.maximum.accumulate(f.h[:, ::-1], axis=1)[:, ::-1]
    fut_lo = np.minimum.accumulate(f.l[:, ::-1], axis=1)[:, ::-1]
    edges = np.array([10, 25, 45])
    table = {1: np.zeros((4, len(LV.PLACEBO_Z))), -1: np.zeros((4, len(LV.PLACEBO_Z)))}
    counts = np.zeros(4)
    bars = np.arange(1, f.B - 2, 2)
    for b in bars:
        rb = int(np.searchsorted(edges, f.B - 1 - b, side="right"))
        up = (fut_hi[sel, b + 1] - f.c[sel, b]) / u[sel]
        dn = (f.c[sel, b] - fut_lo[sel, b + 1]) / u[sel]
        for j, z in enumerate(LV.PLACEBO_Z):
            table[1][rb, j] += np.sum(up >= z - pol.tau_touch)
            table[-1][rb, j] += np.sum(dn >= z - pol.tau_touch)
        counts[rb] += len(sel)
    res = {"edges": edges, "p": {k: v / np.maximum(counts, 1)[:, None] for k, v in table.items()}}
    ctx.cache[key] = res
    return res


def reach_from_bar_baseline(f, ctx, pol, s: np.ndarray, b: np.ndarray, target: np.ndarray, orient: np.ndarray
                            ) -> np.ndarray:
    tab = _reach_from_bar_table(f, ctx, pol)
    u = LV.level_set(f, ctx).unit(pol.norm)
    z = orient * (target - f.c[s, b]) / u[s]
    rb = np.searchsorted(tab["edges"], f.B - 1 - b, side="right")
    lz = np.log(np.asarray(LV.PLACEBO_Z))
    out = np.empty(len(s))
    for i in range(len(s)):
        if z[i] <= 0:
            out[i] = 1.0
            continue
        curve = tab["p"][int(orient[i])][int(rb[i])]
        out[i] = float(np.interp(np.log(np.clip(z[i], LV.PLACEBO_Z[0], LV.PLACEBO_Z[-1])), lz, curve))
    return out


SEQUENCES = {
    # name: (first, second, target-after, natural direction at the second visit)
    "PDH_THEN_MID": ("PDH", "MID", "PDL", -1),
    "PDL_THEN_MID": ("PDL", "MID", "PDH", 1),
    "MID_THEN_PDH": ("MID", "PDH", "MID", 1),
    "MID_THEN_PDL": ("MID", "PDL", "MID", -1),
}


def sequence_instances(f: MarketFrame, ctx: Context, pol: LV.LevelPolicy, name: str) -> dict[str, np.ndarray]:
    a, b_, tgt, nat = SEQUENCES[name]
    v = visits(f, ctx, pol)
    ls = LV.level_set(f, ctx)
    other = ({"PDH", "PDL"} - {a, b_}).pop() if "MID" in (a, b_) and {a, b_} != {"PDH", "PDL"} else None
    ss, bb, yy, tl = [], [], [], []
    for s in np.nonzero(ls.eligible)[0]:
        va, vb = v[a][s], v[b_][s]
        if va < 0 or vb <= va or vb >= f.B - 2:
            continue
        if other is not None and 0 <= v[other][s] <= vb:
            continue
        hit = v[tgt + "_hit"][s]
        if tgt == b_ or tgt == a:
            later = hit[vb + 1:]
            # a revisit must leave the level first: require a bar after vb that is not touching it
            away = np.nonzero(~hit[vb + 1:])[0]
            reached = bool(len(away) and later[away[0]:].any())
        else:
            reached = bool(hit[vb + 1:].any())
        ss.append(s)
        bb.append(vb)
        yy.append(reached)
        tl.append(ls.level(tgt)[s])
    s, b = np.asarray(ss, dtype=int), np.asarray(bb, dtype=int)
    return {"s": s, "b": b, "y": np.asarray(yy, dtype=float), "target": np.asarray(tl, dtype=float),
            "orient_to_target": np.full(len(s), -nat if tgt == "MID" else nat, dtype=int), "nat": nat}


# ---------------------------------------------------------------------- level contexts (interactions)


def _bshift_rows(a: np.ndarray, k: int) -> np.ndarray:
    out = np.full(a.shape, np.nan)
    out[:, k:] = a[:, :-k]
    return out


LEVEL_CONTEXTS: dict[str, Callable[[MarketFrame, Context, np.ndarray, LV.LevelPolicy], np.ndarray]] = {
    "gap_outside_prev_range": lambda f, ctx, d, pol: f.bar_level(np.isin(LV.open_class(f, LV.level_set(f, ctx), pol),
                                                                         ["OPEN_ABOVE_PDH", "OPEN_BELOW_PDL"])),
    "open_inside_prev_range": lambda f, ctx, d, pol: f.bar_level(np.isin(
        LV.open_class(f, LV.level_set(f, ctx), pol), ["OPEN_BETWEEN_PDH_AND_MID", "OPEN_AT_MID",
                                                     "OPEN_BETWEEN_MID_AND_PDL"])),
    "prev_range_NARROW": lambda f, ctx, d, pol: f.bar_level(LV.level_set(f, ctx).range_class == "NARROW"),
    "prev_range_WIDE_OR_EXTREME": lambda f, ctx, d, pol: f.bar_level(np.isin(LV.level_set(f, ctx).range_class,
                                                                             ["WIDE", "EXTREME"])),
    "prev_session_aligned": lambda f, ctx, d, pol: f.bar_level(LV.level_set(f, ctx).prev_dir) == d,
    "prev_session_opposed": lambda f, ctx, d, pol: f.bar_level(LV.level_set(f, ctx).prev_dir) == -d,
    "or30_broken_same_dir": lambda f, ctx, d, pol: _or30_broken(f, d),
    "before_1130": lambda f, ctx, d, pol: np.broadcast_to(np.arange(f.B)[None, :] < B_1130, d.shape),
    "after_1330": lambda f, ctx, d, pol: np.broadcast_to(np.arange(f.B)[None, :] >= B_1330, d.shape),
    "vol_regime_LOW": lambda f, ctx, d, pol: f.bar_level(f.vol_regime == "LOW"),
    "vol_regime_HIGH": lambda f, ctx, d, pol: f.bar_level(f.vol_regime == "HIGH"),
    "intraday_vol_expanding": lambda f, ctx, d, pol: np.nan_to_num(f.atr / _bshift_rows(f.atr, 12)) >= 1.2,
    "fast_approach": lambda f, ctx, d, pol: np.nan_to_num(f.move_atr(6) * d) >= 2.0,
    "slow_approach": lambda f, ctx, d, pol: (np.nan_to_num(f.move_atr(6) * d, nan=9.0) <= 0.5),
    "after_opposite_level_visit": lambda f, ctx, d, pol: _opposite_visited(f, ctx, d, pol),
}


def _or30_broken(f: MarketFrame, d: np.ndarray) -> np.ndarray:
    orh, orl = f.opening_range(6)
    b = np.arange(f.B)[None, :]
    up = (f.session_high_incl > orh[:, None]) & (b >= 6)
    dn = (f.session_low_incl < orl[:, None]) & (b >= 6)
    return np.where(d > 0, up, np.where(d < 0, dn, False))


def _opposite_visited(f, ctx, d, pol) -> np.ndarray:
    v = visits(f, ctx, pol)
    b = np.arange(f.B)[None, :]
    pdl_before = (v["PDL"][:, None] >= 0) & (v["PDL"][:, None] < b)
    pdh_before = (v["PDH"][:, None] >= 0) & (v["PDH"][:, None] < b)
    return np.where(d > 0, pdl_before, np.where(d < 0, pdh_before, False))


# ---------------------------------------------------------------------- builders


@builder("m34_level_event")
def b_level_event(f, ctx, p):
    return LV.build_level_event(f, ctx, p)


@builder("m34_level_event_in_context")
def b_level_event_ctx(f, ctx, p):
    pol = _pol(p)
    ev = LV.build_level_event(f, ctx, p)
    d = np.asarray(ev.direction)
    m = ev.mask & LEVEL_CONTEXTS[p["context"]](f, ctx, d, pol)
    return EventDef(m, d, ev.exit, note=f"{ev.note} | {p['context']}")


@builder("m34_level_vs_placebo")
def b_level_vs_placebo(f, ctx, p):
    return LV.build_level_vs_placebo(f, ctx, p)


@builder("m34_level_symmetry")
def b_level_symmetry(f, ctx, p):
    return LV.build_level_symmetry(f, ctx, p)


@builder("m34_opening_drift")
def b_opening_drift(f, ctx, p):
    pol = _pol(p)
    oc = LV.open_class(f, LV.level_set(f, ctx), pol)
    keep = oc == p["open_class"]
    y = f.s_ret_oc
    s = np.nonzero(keep & np.isfinite(y))[0]
    return RelationDef(y=y[s], session=s, se=SE_HAC, unit="session", mu0=0.0)


@builder("m34_range_today")
def b_range_today(f, ctx, p):
    ls = LV.level_set(f, ctx)
    y = np.log(f.s_range_pct / f.trailing_mean(f.s_range_pct, 20))
    x = ls.prev_range_rank
    s = np.nonzero(ls.eligible & np.isfinite(x) & np.isfinite(y))[0]
    return RelationDef(y=y[s], x=x[s], session=s, se=SE_HAC, unit="session")


@builder("m34_sequence_event")
def b_sequence_event(f, ctx, p):
    pol = _pol(p)
    inst = sequence_instances(f, ctx, pol, p["sequence"])
    mask = np.zeros((f.S, f.B), dtype=bool)
    mask[inst["s"], inst["b"]] = True
    return EventDef(mask, np.full((f.S, f.B), inst["nat"]), ExitSpec("TIME", int(p.get("horizon", 12))))


@builder("m34_sequence_next")
def b_sequence_next(f, ctx, p):
    pol = _pol(p)
    inst = sequence_instances(f, ctx, pol, p["sequence"])
    exp = reach_from_bar_baseline(f, ctx, pol, inst["s"], inst["b"], inst["target"], inst["orient_to_target"])
    return RelationDef(y=inst["y"] - exp, session=inst["s"], se=SE_HAC, unit="session", mu0=0.0,
                       extra={"mean_observed": float(inst["y"].mean()) if len(inst["y"]) else None,
                              "mean_expected": float(exp.mean()) if len(exp) else None})


@builder("m34_vol_forecast_gain")
def b_vol_gain(f, ctx, p):
    return V.forecast_gain_relation(f, ctx, p)


def vol_condition_mask(f: MarketFrame, ctx: Context, cond: str) -> np.ndarray:
    pol = LV.LevelPolicy()
    b = np.arange(f.B)[None, :]
    full = np.broadcast_to(b <= f.B - 1 - 12, (f.S, f.B))
    if cond == "COMPRESSION":
        tr = V.trailing(f, 12)
        d = ctx.discovery_end
        prof = np.nanmean(tr[:d], axis=0)
        rel = tr - prof[None, :]
        sl = V.slots(f, 12)
        cut = np.nanquantile(rel[:d][:, sl], 0.10)
        grid = np.zeros((f.S, f.B), dtype=bool)
        grid[:, sl] = True
        m = (rel <= cut) & grid
    elif cond == "LARGE_CANDLE":
        m = f.rng >= 2.5 * f.atr
    elif cond == "FAILED_BREAKOUT":
        m = LV.level_event_masks(f, ctx, "PDX_INSIDE", "FAILED_BREAKOUT", pol)[0]
    elif cond == "LEVEL_FIRST_TOUCH":
        m = LV.level_event_masks(f, ctx, "PDX_INSIDE", "FIRST_TOUCH", pol)[0]
    elif cond == "MID_CROSS":
        m = LV.level_event_masks(f, ctx, "MID", "BREAKOUT", pol)[0]
    elif cond == "OR30_BREAK":
        orh, orl = f.opening_range(6)
        brk = ((f.c > orh[:, None]) | (f.c < orl[:, None])) & (b >= 6)
        m = brk & (np.cumsum(brk, axis=1) == 1)
    elif cond in ("AFTER_EXTREME_SESSION", "AFTER_NARROW_SESSION"):
        ls = LV.level_set(f, ctx)
        cls = "EXTREME" if cond == "AFTER_EXTREME_SESSION" else "NARROW"
        grid = np.zeros((f.S, f.B), dtype=bool)
        grid[:, V.slots(f, 12)] = True
        m = grid & f.bar_level(ls.range_class == cls)
    else:
        raise KeyError(cond)
    return np.asarray(m, dtype=bool) & full


@builder("m34_vol_condition")
def b_vol_condition(f, ctx, p):
    return V.condition_residual_relation(f, ctx, vol_condition_mask(f, ctx, p["condition"]),
                                         model=p.get("model", "HAR"), window=p.get("window", "60m"))


# ---------------------------------------------------------------------- hypothesis library


EV_SENS = ({"horizon": 6}, {"horizon": 24}, {"tau_break": 0.15}, {"tau_break": 0.50}, {"norm": "PREV_RANGE"})
COND_SENS = ({"tau_break": 0.15}, {"tau_break": 0.50}, {"norm": "PREV_RANGE"})
SESS_SENS = ({"tau_touch": 0.05}, {"tau_touch": 0.20}, {"norm": "PREV_RANGE"})
_EVENT_TEXT = {
    "FIRST_TOUCH": "first touch", "REJECTION_FIRST": "rejection on the first touch (close back on the opening side)",
    "SWEEP_FIRST": "sweep on the first touch (wick beyond by >= 0.25u, close back)", "BREAKOUT": "first breakout close "
    "(close beyond by >= 0.25u)", "ACCEPTANCE": "acceptance (breakout + 2 more closes beyond)", "FAILED_BREAKOUT":
    "failed breakout (close back within 6 bars)", "RETEST_HOLD": "retest after acceptance that holds",
    "RETEST_FAIL": "retest after acceptance that fails", "RECLAIM": "reclaim after a failed breakout",
    "TOUCH_2": "second touch episode", "TOUCH_3P": "third or later touch episode",
}
_APPROACH_TEXT = {"PDH_FROM_BELOW": "PDH approached from below", "PDH_FROM_ABOVE": "PDH approached from above (open "
                  "above PDH)", "PDL_FROM_ABOVE": "PDL approached from above", "PDL_FROM_BELOW": "PDL approached from "
                  "below (open below PDL)", "MID": "previous-range midpoint (either side)",
                  "PDX_INSIDE": "PDH from below or PDL from above", "PDX_OUTSIDE": "PDH from above or PDL from below"}
_Q_TEXT = {"REACH": "probability the level is reached", "CLOSE_BEYOND": "probability the session closes beyond the "
           "level", "REJECT_FIRST": "rejection rate on the first touch", "SWEEP_FIRST": "sweep rate on the first touch",
           "ACCEPT": "acceptance rate after a breakout", "FAIL": "failure rate after a breakout", "RETEST_HOLD":
           "hold rate of retests after acceptance", "RECLAIM": "reclaim rate after a failed breakout",
           "REJECT_BY_TOUCH": "rejection rate by touch number", "CROSS_COUNT": "number of close-crossings",
           "TIME_BEYOND": "fraction of bars closing beyond the level"}
_PLACEBO_NULL_NOTE = (" minus the rate shown by placebo levels at the same normalised distance from the open (same "
                      "side, time-of-day segment and volatility regime), fitted on discovery placebo levels")


def _level_event_spec(hid, approach, event, prior):
    title = f"{_APPROACH_TEXT[approach]}: {_EVENT_TEXT[event]}"
    return _ev(hid, "L", title, "m34_level_event", {"approach": approach, "event": event, "horizon": 12},
               "M3.4 Workstream C: previous-session level behaviour (trade-like, approved costs reported).", prior,
               sensitivity=EV_SENS, variables=("level event at bar close", "12-bar forward return"))


def _placebo_spec(hid, approach, quantity, domain="L", open_class=None, x=None, title=None, prior=""):
    params: dict[str, Any] = {"approach": approach, "quantity": quantity}
    if open_class:
        params["open_class"] = open_class
    if x:
        params["x"] = x
    sens = SESS_SENS if quantity in LV.SESSION_QUANTITIES else COND_SENS
    t = title or f"{_APPROACH_TEXT[approach]}: {_Q_TEXT[quantity]} versus placebo levels"
    if x:
        return _rel(hid, domain, t, "m34_level_vs_placebo", params, "M3.4: does the level matter beyond geometry?",
                    {"TOUCH_NUMBER": "touch number (1, 2, 3+)", "PREV_RANGE_RANK": "previous-range rank"}[x],
                    _Q_TEXT[quantity] + _PLACEBO_NULL_NOTE, prior, sensitivity=sens)
    return _rel(hid, domain, t, "m34_level_vs_placebo", params, "M3.4: does the level matter beyond geometry?", "",
                _Q_TEXT[quantity] + _PLACEBO_NULL_NOTE, prior, mean_mu0="0", sensitivity=sens)


def prespecified_m34() -> list[HypothesisSpec]:
    s: list[HypothesisSpec] = []
    n = 0

    def nid(prefix):
        nonlocal n
        n += 1
        return f"{prefix}{n:02d}"

    # L: level events (trade-like)
    for ap, evs in (("PDH_FROM_BELOW", ("FIRST_TOUCH", "REJECTION_FIRST", "SWEEP_FIRST", "BREAKOUT", "ACCEPTANCE",
                                         "FAILED_BREAKOUT", "RETEST_HOLD", "RETEST_FAIL", "RECLAIM", "TOUCH_2",
                                         "TOUCH_3P")),
                    ("PDL_FROM_ABOVE", ("FIRST_TOUCH", "REJECTION_FIRST", "SWEEP_FIRST", "BREAKOUT", "ACCEPTANCE",
                                         "FAILED_BREAKOUT", "RETEST_HOLD", "RETEST_FAIL", "RECLAIM", "TOUCH_2",
                                         "TOUCH_3P")),
                    ("PDH_FROM_ABOVE", ("FIRST_TOUCH", "REJECTION_FIRST", "SWEEP_FIRST", "BREAKOUT", "FAILED_BREAKOUT")),
                    ("PDL_FROM_BELOW", ("FIRST_TOUCH", "REJECTION_FIRST", "SWEEP_FIRST", "BREAKOUT", "FAILED_BREAKOUT")),
                    ("MID", ("FIRST_TOUCH", "REJECTION_FIRST", "BREAKOUT", "ACCEPTANCE", "FAILED_BREAKOUT", "TOUCH_2"))):
        for ev in evs:
            s.append(_level_event_spec(nid("LE"), ap, ev, "reversal" if "REJECT" in ev or "SWEEP" in ev
                                       or ev == "FAILED_BREAKOUT" else "continuation"))
    n = 0
    # L: level versus placebo
    for ap, qs in (("PDH_FROM_BELOW", ("REACH", "CLOSE_BEYOND", "REJECT_FIRST", "SWEEP_FIRST", "ACCEPT", "FAIL",
                                       "RETEST_HOLD", "RECLAIM")),
                   ("PDL_FROM_ABOVE", ("REACH", "CLOSE_BEYOND", "REJECT_FIRST", "SWEEP_FIRST", "ACCEPT", "FAIL",
                                       "RETEST_HOLD", "RECLAIM")),
                   ("MID", ("REACH", "REJECT_FIRST", "ACCEPT", "FAIL", "CROSS_COUNT", "TIME_BEYOND")),
                   ("PDH_FROM_ABOVE", ("REACH", "REJECT_FIRST", "FAIL")),
                   ("PDL_FROM_BELOW", ("REACH", "REJECT_FIRST", "FAIL"))):
        for q in qs:
            s.append(_placebo_spec(nid("LP"), ap, q))
    n = 0
    # L: symmetry and level memory
    for q in ("REACH", "REJECT_FIRST", "SWEEP_FIRST", "ACCEPT", "FAIL"):
        s.append(_rel(nid("LS"), "L", f"PDH versus PDL symmetry: placebo-adjusted {_Q_TEXT[q]}", "m34_level_symmetry",
                      {"pdh_approach": "PDH_FROM_BELOW", "pdl_approach": "PDL_FROM_ABOVE", "quantity": q},
                      "M3.4: does PDL behave differently from PDH?", "level is PDH (1) or PDL (0)",
                      "placebo-adjusted " + _Q_TEXT[q], sensitivity=COND_SENS))
    n = 0
    for ap in ("PDH_FROM_BELOW", "PDL_FROM_ABOVE", "MID"):
        s.append(_placebo_spec(nid("LT"), ap, "REJECT_BY_TOUCH", x="TOUCH_NUMBER",
                               title=f"{_APPROACH_TEXT[ap]}: does rejection change with repeated touches beyond "
                                     "placebo levels' own touch-number pattern?"))
    n = 0
    # M: opening classes
    # (Revisiting PDH after an open above it is the same sample as LP "PDH approached from above: reach";
    # likewise for PDL, so those two are not duplicated here.)
    oc_tests = (("OPEN_ABOVE_PDH", (("PDH_FROM_ABOVE", "CLOSE_BEYOND"), ("MID", "REACH"))),
                ("OPEN_BELOW_PDL", (("PDL_FROM_BELOW", "CLOSE_BEYOND"), ("MID", "REACH"))),
                ("OPEN_BETWEEN_PDH_AND_MID", (("PDH_FROM_BELOW", "REACH"), ("MID", "REACH"),
                                              ("PDL_FROM_ABOVE", "REACH"))),
                ("OPEN_BETWEEN_MID_AND_PDL", (("PDL_FROM_ABOVE", "REACH"), ("MID", "REACH"),
                                              ("PDH_FROM_BELOW", "REACH"))))
    for oc, tests in oc_tests:
        for ap, q in tests:
            lvl = LV.APPROACHES[ap][0]
            s.append(_placebo_spec(nid("MO"), ap, q, domain="M", open_class=oc,
                                   title=f"{oc}: {_Q_TEXT[q]} for {lvl} versus placebo levels"))
    for oc in ("OPEN_ABOVE_PDH", "OPEN_BETWEEN_PDH_AND_MID", "OPEN_BETWEEN_MID_AND_PDL", "OPEN_BELOW_PDL"):
        s.append(_rel(nid("MO"), "M", f"{oc}: session open-to-close return", "m34_opening_drift",
                      {"open_class": oc}, "M3.4: does the opening position change the day?", "",
                      "session open-to-close return %", mean_mu0="0"))
    n = 0
    # M: previous range class
    s.append(_rel(nid("MR"), "M", "Previous-range rank predicts today's range relative to the 20-session mean",
                  "m34_range_today", {}, "M3.4: range-conditioned behaviour.", "previous-range rank (causal)",
                  "log(today's range / 20-session mean range)"))
    for ap, q in (("PDX_INSIDE", "REACH"), ("PDX_INSIDE", "REJECT_FIRST"), ("MID", "REACH"), ("PDX_INSIDE", "ACCEPT")):
        s.append(_placebo_spec(nid("MR"), ap, q, domain="M", x="PREV_RANGE_RANK",
                               title=f"Previous-range rank changes the placebo-adjusted {_Q_TEXT[q]} at "
                                     f"{_APPROACH_TEXT[ap]}"))
    n = 0
    # M: sequences
    for name, (a, b_, tgt, nat) in SEQUENCES.items():
        s.append(_ev(nid("MS"), "M", f"Level sequence {a} then {b_}: forward return at the {b_} visit",
                     "m34_sequence_event", {"sequence": name, "horizon": 12}, "M3.4: level-visit sequences.",
                     "continuation toward " + tgt, sensitivity=({"horizon": 6}, {"horizon": 24}, {"norm": "PREV_RANGE"})))
        s.append(_rel(nid("MS"), "M", f"Level sequence {a} then {b_}: probability of then reaching {tgt} versus a "
                      "distance- and time-matched baseline", "m34_sequence_next", {"sequence": name},
                      "M3.4: do sequences carry information about the next level?", "",
                      f"reached {tgt} later (1/0) minus the discovery probability of travelling the same normalised "
                      "distance in the remaining bars", mean_mu0="0",
                      sensitivity=({"tau_touch": 0.05}, {"tau_touch": 0.20}, {"norm": "PREV_RANGE"})))
    n = 0
    # M: pre-specified interactions
    for ap, ev, cx in (("PDX_INSIDE", "REJECTION_FIRST", "prev_range_NARROW"),
                       ("PDX_INSIDE", "BREAKOUT", "or30_broken_same_dir"),
                       ("PDX_INSIDE", "FAILED_BREAKOUT", "vol_regime_HIGH"),
                       ("PDX_INSIDE", "SWEEP_FIRST", "after_opposite_level_visit"),
                       ("MID", "BREAKOUT", "after_1330"),
                       ("PDX_INSIDE", "ACCEPTANCE", "fast_approach")):
        s.append(_ev(nid("MI"), "M", f"{_APPROACH_TEXT[ap]}: {_EVENT_TEXT[ev]} within context '{cx}'",
                     "m34_level_event_in_context", {"approach": ap, "event": ev, "context": cx, "horizon": 12},
                     "M3.4 brief: interactions of levels with context (pre-specified before data use).",
                     sensitivity=EV_SENS))
    n = 0
    # V: volatility forecasts versus baselines
    for wname in V.WINDOWS:
        for model, base in (("HAR", "SEASONAL"), ("HAR", "PERSIST"), ("ATR", "SEASONAL"), ("ATR", "PERSIST"),
                            ("EWMA", "PERSIST"), ("PARKINSON", "PERSIST"), ("HAR", "ATR")):
            s.append(_rel(nid("VF"), "V", f"{model} forecast beats the {base} baseline for the next {wname} range",
                          "m34_vol_forecast_gain", {"window": wname, "model": model, "baseline": base},
                          "M3.4 Workstream B: can volatility be forecast better than a baseline?", "",
                          f"squared log-error of {base} minus squared log-error of {model}", mean_mu0="0"))
    n = 0
    for cond, text in (("COMPRESSION", "range compression (trailing 12-bar range in the discovery bottom decile for "
                        "its time of day)"), ("LARGE_CANDLE", "a large candle (range >= 2.5 ATR)"),
                       ("FAILED_BREAKOUT", "a failed PDH/PDL breakout"), ("LEVEL_FIRST_TOUCH",
                                                                            "the first PDH/PDL touch"),
                       ("MID_CROSS", "the first midpoint breakout"), ("OR30_BREAK", "the first 30-minute opening-range "
                                                                    "break"),
                       ("AFTER_EXTREME_SESSION", "an EXTREME previous-session range"),
                       ("AFTER_NARROW_SESSION", "a NARROW previous-session range")):
        s.append(_rel(nid("VC"), "V", f"Volatility after {text} versus the HAR forecast", "m34_vol_condition",
                      {"condition": cond}, "M3.4 Workstream B: expansion / contraction beyond the forecast.", "",
                      "realised minus HAR-forecast log range of the next 60 minutes", mean_mu0="0"))
    return s


# ---------------------------------------------------------------------- autonomous interaction scanner (S8)


@dataclass(frozen=True)
class InteractionScanConfig:
    min_z: float = 3.0
    min_n: int = 60
    combo_lift: float = 1.5
    top_k: int = 8
    horizon: int = 12


S8_BASES = (("PDX_INSIDE", "REJECTION_FIRST"), ("PDX_INSIDE", "BREAKOUT"), ("PDX_INSIDE", "ACCEPTANCE"),
            ("PDX_INSIDE", "FAILED_BREAKOUT"), ("PDX_INSIDE", "SWEEP_FIRST"), ("MID", "BREAKOUT"),
            ("MID", "REJECTION_FIRST"), ("PDX_OUTSIDE", "REJECTION_FIRST"), ("PDX_OUTSIDE", "BREAKOUT"))


def scan_interactions(f: MarketFrame, abnormal: tuple[str, ...], cfg: InteractionScanConfig
                      ) -> tuple[list[HypothesisSpec], list[dict[str, Any]]]:
    """S8: every base level event x context cell on DISCOVERY data only; promote the strongest few."""
    ctx = Context(discovery_end=f.S)
    ctx.cache["abnormal_dates"] = tuple(abnormal)
    pol = LV.LevelPolicy()
    sess = np.repeat(np.arange(f.S)[:, None], f.B, axis=1)
    y_fwd = _fwd(f, cfg.horizon)
    cands = []
    for ap, ev in S8_BASES:
        mask, d = LV.level_event_masks(f, ctx, ap, ev, pol)
        y = y_fwd * d
        def st_of(m):
            mm = m & np.isfinite(y)
            return mean_test(y[mm], clusters=sess[mm])
        base = st_of(mask)
        for cname, cf in LEVEL_CONTEXTS.items():
            st = st_of(mask & cf(f, ctx, d, pol))
            lift = (abs(st["mean"]) / abs(base["mean"]) if st.get("mean") is not None
                    and base.get("mean") not in (None, 0) else None)
            cands.append({"scanner": "S8", "key": f"{ap}:{ev}|{cname}|H{cfg.horizon}", "n": st.get("n", 0),
                          "mean": st.get("mean"), "z": st.get("z"),
                          "extra": {"base_n": base.get("n"), "base_mean": base.get("mean"), "base_z": base.get("z"),
                                    "lift": lift},
                          "_p": {"approach": ap, "event": ev, "context": cname, "horizon": cfg.horizon}})

    def eligible(c):
        lift = c["extra"]["lift"]
        return (c["z"] is not None and c["n"] >= cfg.min_n and abs(c["z"]) >= cfg.min_z and lift is not None
                and lift >= cfg.combo_lift)

    ranked = sorted((c for c in cands if eligible(c)), key=lambda c: (-abs(c["z"]), c["key"]))[:cfg.top_k]
    promoted = {c["key"] for c in ranked}
    specs = []
    for i, c in enumerate(ranked, start=1):
        p = c["_p"]
        title = f"{_APPROACH_TEXT[p['approach']]}: {_EVENT_TEXT[p['event']]} within context '{p['context']}'"
        sp = _ev(f"AUTO-S8-{i:02d}", "M", title, "m34_level_event_in_context", p,
                 f"S8 interaction scan ({len(cands)} level-event x context cells, discovery only): oriented mean "
                 f"{c['mean']:+.4f}% (z={c['z']:.2f}, n={c['n']}) versus the event alone "
                 f"{c['extra']['base_mean']:+.4f}% (n={c['extra']['base_n']}).", "none (data-generated)",
                 sensitivity=EV_SENS)
        specs.append(replace(sp, origin=ORIGIN_AUTONOMOUS))
    log = []
    for c in cands:
        reason = ("promoted" if c["key"] in promoted else "below |z| / n / lift screen" if not eligible(c)
                  else "eligible but outside top-k")
        log.append({k: v for k, v in c.items() if k != "_p"} | {"promoted": c["key"] in promoted, "reason": reason})
    return specs, log


# ---------------------------------------------------------------------- descriptive analyses


def _rate(x) -> float | None:
    x = np.asarray(x, dtype=float)
    return float(x.mean()) if len(x) else None


def _wilson(k: float, n: int) -> list[float] | None:
    if n == 0:
        return None
    p, zz = k / n, 1.96
    den = 1 + zz * zz / n
    c = (p + zz * zz / (2 * n)) / den
    h = zz * np.sqrt(p * (1 - p) / n + zz * zz / (4 * n * n)) / den
    return [float(c - h), float(c + h)]


def _period_sel(periods: Periods, s: np.ndarray) -> dict[str, np.ndarray]:
    pc = periods.code(s)
    return {"ALL": np.ones(len(s), dtype=bool), "DISCOVERY": pc == 0, "CONFIRMATION": pc == 1, "HOLDOUT": pc == 2}


def _excursions(f: MarketFrame, sc: LV.LevelScan, s: np.ndarray, b: np.ndarray, k: int = 12) -> dict[str, Any]:
    """Oriented MFE/MAE (units) and forward return (%) over k bars after the decision bar."""
    mfe, mae, fwd = [], [], []
    for si, bi in zip(s.tolist(), b.tolist()):
        e = min(bi + k, f.B - 1)
        if e <= bi:
            continue
        o_, u = sc.orient[si], sc.unit[si]
        hi = (f.h[si, bi + 1:e + 1] if o_ > 0 else -f.l[si, bi + 1:e + 1])
        lo = (f.l[si, bi + 1:e + 1] if o_ > 0 else -f.h[si, bi + 1:e + 1])
        c0 = o_ * f.c[si, bi]
        mfe.append((hi.max() - c0) / u)
        mae.append((c0 - lo.min()) / u)
        fwd.append(o_ * (f.c[si, e] / f.c[si, bi] - 1) * 100)
    if not mfe:
        return {"n": 0}
    return {"n": len(mfe), "mfe_median_units": float(np.median(mfe)), "mae_median_units": float(np.median(mae)),
            "fwd_return_mean_pct_continuation": float(np.mean(fwd)), "fwd_positive_rate": float(np.mean(np.array(fwd) > 0))}


def _resolution_bars(f: MarketFrame, sc: LV.LevelScan, pol: LV.LevelPolicy, s: np.ndarray) -> list[int]:
    out = []
    for si in s.tolist():
        b0 = sc.first_touch_bar[si]
        o_, u, L = sc.orient[si], sc.unit[si], sc.orient[si] * sc.level[si]
        cl = o_ * f.c[si]
        hi = f.h[si] if o_ > 0 else -f.l[si]
        for j in range(b0, f.B):
            if cl[j] > L + pol.tau_break * u or hi[j] < L - pol.reset_units * u:
                out.append(j - b0)
                break
    return out


def level_tables(f: MarketFrame, ctx: Context, periods: Periods, pol: LV.LevelPolicy) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for ap in LV.APPROACHES:
        sc = LV.get_scan(f, ctx, ap, pol)
        act = np.nonzero(sc.active)[0]
        tbl: dict[str, Any] = {}
        for pname, sel in _period_sel(periods, act).items():
            s = act[sel]
            touched = s[sc.first_touch_bar[s] >= 0]
            bo = s[sc.breakout_bar[s] >= 0]
            acc = s[sc.accept_bar[s] >= 0]
            fl = s[sc.fail_bar[s] >= 0]
            rt = s[sc.retest_bar[s] >= 0]
            row = {"sessions": int(len(s)), "reached": _rate(sc.reached[s]), "reached_ci": _wilson(sc.reached[s].sum(),
                                                                                                    len(s)),
                   "first_touch_bar_median": float(np.median(sc.first_touch_bar[touched])) if len(touched) else None,
                   "reject_first_given_touch": _rate(sc.first_touch_reject[touched]),
                   "reject_ci": _wilson(sc.first_touch_reject[touched].sum(), len(touched)),
                   "sweep_first_given_touch": _rate(sc.first_touch_sweep[touched]),
                   "breakout_rate": _rate(sc.breakout_bar[s] >= 0), "accept_given_breakout": _rate(sc.accept_bar[bo] >= 0),
                   "fail_given_breakout": _rate(sc.fail_bar[bo] >= 0),
                   "retest_hold_given_retest": _rate(sc.retest_hold[rt]),
                   "reclaim_given_fail": _rate(sc.reclaim_bar[fl] >= 0), "close_beyond": _rate(sc.close_beyond[s]),
                   "touches_mean": _rate(sc.n_touches[s]), "acceptances": int(len(acc)),
                   "resolution_bars_median": (float(np.median(r)) if (r := _resolution_bars(f, sc, pol, touched))
                                              else None)}
            tbl[pname] = row
        # placebo-adjusted comparison (all periods) for the main quantities
        adj = {}
        for q in ("REACH", "CLOSE_BEYOND", "REJECT_FIRST", "SWEEP_FIRST", "ACCEPT", "FAIL", "RETEST_HOLD", "RECLAIM"):
            r = LV.residual_samples(f, ctx, ap, q, pol)
            adj[q] = {pn: {"n": int(m.sum()), "observed": _rate(r["y"][m]), "placebo_expected": _rate(r["expected"][m]),
                           "difference": _rate(r["resid"][m])} for pn, m in _period_sel(periods, r["s"]).items()}
        # excursions after events (all periods / holdout)
        exc = {}
        for ev in ("FIRST_TOUCH", "REJECTION_FIRST", "SWEEP_FIRST", "BREAKOUT", "ACCEPTANCE", "FAILED_BREAKOUT",
                   "RETEST_HOLD", "RETEST_FAIL", "RECLAIM"):
            ss, bb = np.nonzero(sc.masks[ev])
            sels = _period_sel(periods, ss)
            exc[ev] = {pn: _excursions(f, sc, ss[m], bb[m]) for pn, m in sels.items() if pn in ("ALL", "HOLDOUT")}
        # repeated touches: real versus placebo expectation by touch number
        rt_ = LV.residual_samples(f, ctx, ap, "REJECT_BY_TOUCH", pol)
        by_k = {}
        for kk in (1, 2, 3):
            m = np.minimum(rt_["k"], 3) == kk
            by_k[str(kk) if kk < 3 else "3+"] = {"n": int(m.sum()), "reject_rate": _rate(rt_["y"][m]),
                                                 "placebo_expected": _rate(rt_["expected"][m]),
                                                 "reject_ci": _wilson(rt_["y"][m].sum(), int(m.sum()))}
        # approach speed / pre-test volatility terciles (cut-offs from discovery touches)
        touched_all = np.nonzero(sc.first_touch_bar >= 0)[0]
        tb_ = sc.first_touch_bar[touched_all]
        speed = sc.orient[touched_all] * f.move_atr(6)[touched_all, tb_]
        prevol = f.window_range_atr(12)[touched_all, tb_]
        rej = sc.first_touch_reject[touched_all]
        cond = {}
        for name, x in (("approach_speed_6bar_atr", speed), ("pre_test_12bar_range_atr", prevol)):
            disc = np.isfinite(x) & (touched_all < ctx.discovery_end)
            if disc.sum() < 30:
                continue
            c1, c2 = np.quantile(x[disc], [1 / 3, 2 / 3])
            grp = np.where(~np.isfinite(x), -1, np.searchsorted([c1, c2], x))
            cond[name] = {"cutoffs_discovery": [float(c1), float(c2)],
                          "reject_rate_by_tercile_all": {t: _rate(rej[grp == j]) for j, t in enumerate(("LOW", "MID",
                                                                                                         "HIGH"))},
                          "n_by_tercile": {t: int((grp == j).sum()) for j, t in enumerate(("LOW", "MID", "HIGH"))}}
        # wick versus close-through on the first touch
        wick = {"first_touch_total": int(len(touched_all)),
                "close_beyond_on_touch_bar": int((sc.breakout_bar[touched_all] == sc.first_touch_bar[touched_all]).sum()),
                "wick_beyond_close_back_sweep": int(sc.first_touch_sweep[touched_all].sum()),
                "touch_without_trading_beyond": int((~sc.masks["CROSS"][touched_all, tb_]).sum())}
        out[ap] = {"periods": tbl, "placebo_adjusted": adj, "excursions_12_bars": exc, "touch_number": by_k,
                   "touch_conditions": cond, "wick_vs_close": wick}
    return out


def normalisation_robustness(f: MarketFrame, ctx: Context, periods: Periods) -> dict[str, Any]:
    out = {}
    for norm in LV.NORMALISATIONS:
        pol = LV.LevelPolicy(norm=norm)
        row = {}
        for ap in ("PDH_FROM_BELOW", "PDL_FROM_ABOVE", "MID"):
            cell = {}
            for q in ("REACH", "REJECT_FIRST", "ACCEPT", "FAIL"):
                r = LV.residual_samples(f, ctx, ap, q, pol)
                sel = _period_sel(periods, r["s"])
                cell[q] = {pn: {"n": int(m.sum()), "observed": _rate(r["y"][m]), "difference_vs_placebo":
                                _rate(r["resid"][m])} for pn, m in sel.items() if pn in ("DISCOVERY", "HOLDOUT")}
            row[ap] = cell
        out[norm] = row
    return {"description": LV.NORM_DESCRIPTIONS, "results": out}


def opening_class_tables(f: MarketFrame, ctx: Context, periods: Periods, pol: LV.LevelPolicy) -> dict[str, Any]:
    ls = LV.level_set(f, ctx)
    oc = LV.open_class(f, ls, pol)
    v = visits(f, ctx, pol)
    u = ls.unit(pol.norm)
    gap = f.gap_pct
    fh = (f.c[:, 11] / f.s_open - 1) * 100
    up_exc = (f.s_high - f.s_open) / u
    dn_exc = (f.s_open - f.s_low) / u
    close_loc = np.where(f.s_close > ls.pdh, "ABOVE_PDH", np.where(f.s_close > ls.mid, "PDH_TO_MID",
                         np.where(f.s_close > ls.pdl, "MID_TO_PDL", "BELOW_PDL")))
    out = {}
    s_all = np.arange(f.S)
    for cls in LV.OPEN_CLASSES:
        rows = {}
        for pname, sel in _period_sel(periods, s_all).items():
            s = s_all[sel & (oc == cls)]
            if not len(s):
                rows[pname] = {"sessions": 0}
                continue
            row = {"sessions": int(len(s)), "gap_abs_median_pct": float(np.median(np.abs(gap[s]))),
                   "range_pct_median": float(np.median(f.s_range_pct[s])),
                   "oc_return_mean_pct": float(np.mean(f.s_ret_oc[s])), "first_hour_return_mean_pct": float(np.mean(fh[s])),
                   "max_up_from_open_median_units": float(np.median(up_exc[s])),
                   "max_down_from_open_median_units": float(np.median(dn_exc[s]))}
            for lv in SEQ_LEVELS:
                hit = v[lv][s] >= 0
                row[f"reach_{lv}"] = float(hit.mean())
                row[f"reach_{lv}_ci"] = _wilson(hit.sum(), len(s))
                row[f"bars_to_{lv}_median"] = float(np.median(v[lv][s][hit])) if hit.any() else None
            row["close_location"] = {k: float(np.mean(close_loc[s] == k)) for k in ("ABOVE_PDH", "PDH_TO_MID",
                                                                                    "MID_TO_PDL", "BELOW_PDL")}
            rows[pname] = row
        out[cls] = rows
    return {"tolerance_band": f"{pol.open_band} x u ({pol.norm})", "classes": out}


def sequence_tables(f: MarketFrame, ctx: Context, periods: Periods, pol: LV.LevelPolicy) -> dict[str, Any]:
    ls = LV.level_set(f, ctx)
    lab = sequence_labels(f, ctx, pol)
    oc = LV.open_class(f, ls, pol)
    v = visits(f, ctx, pol)
    s_all = np.nonzero(ls.eligible)[0]
    close_loc = np.where(f.s_close > ls.pdh, "ABOVE_PDH", np.where(f.s_close > ls.mid, "PDH_TO_MID",
                         np.where(f.s_close > ls.pdl, "MID_TO_PDL", "BELOW_PDL")))
    rr = f.s_range_pct / f.trailing_mean(f.s_range_pct, 20)
    freq = {}
    for pname, sel in _period_sel(periods, s_all).items():
        s = s_all[sel]
        labs, cnt = np.unique(lab[s].astype(str), return_counts=True)
        freq[pname] = {str(k): int(c) for k, c in sorted(zip(labs, cnt), key=lambda kv: -kv[1])}
    detail = {}
    labs_all = [k for k, c in sorted(freq["ALL"].items(), key=lambda kv: -kv[1]) if c >= 20]
    for L_ in labs_all:
        s = s_all[lab[s_all] == L_]
        last = np.array([max(v[n][x] for n in SEQ_LEVELS if v[n][x] >= 0) if L_ != "NONE" else -1 for x in s])
        detail[L_] = {"sessions": int(len(s)), "oc_return_mean_pct": float(np.mean(f.s_ret_oc[s])),
                      "range_ratio_median": float(np.nanmedian(rr[s])),
                      "completion_bar_median": float(np.median(last)) if L_ != "NONE" else None,
                      "close_location": {k: float(np.mean(close_loc[s] == k)) for k in ("ABOVE_PDH", "PDH_TO_MID",
                                                                                        "MID_TO_PDL", "BELOW_PDL")},
                      "by_open_class": {str(k): int(c) for k, c in zip(*np.unique(oc[s].astype(str), return_counts=True))}}
    nxt = {}
    for name in SEQUENCES:
        inst = sequence_instances(f, ctx, pol, name)
        exp = reach_from_bar_baseline(f, ctx, pol, inst["s"], inst["b"], inst["target"], inst["orient_to_target"])
        nxt[name] = {pn: {"n": int(m.sum()), "observed": _rate(inst["y"][m]), "baseline": _rate(exp[m])}
                     for pn, m in _period_sel(periods, inst["s"]).items()}
    return {"frequency": freq, "sequences": detail, "next_level": nxt,
            "note": "Visit = a bar trading within tau_touch x u of the level; '=' joins levels first visited in the same bar."}


def range_class_tables(f: MarketFrame, ctx: Context, periods: Periods, pol: LV.LevelPolicy) -> dict[str, Any]:
    ls = LV.level_set(f, ctx)
    rr = np.log(f.s_range_pct / f.trailing_mean(f.s_range_pct, 20))
    out = {}
    for cls in LV.RANGE_CLASSES:
        row = {}
        for pname, sel in _period_sel(periods, np.arange(f.S)).items():
            s = np.nonzero(sel & ls.eligible & (ls.range_class == cls))[0]
            r: dict[str, Any] = {"sessions": int(len(s)),
                                 "log_range_ratio_mean": float(np.nanmean(rr[s])) if len(s) else None}
            for ap in ("PDH_FROM_BELOW", "PDL_FROM_ABOVE", "MID"):
                sc = LV.get_scan(f, ctx, ap, pol)
                a = s[sc.active[s]]
                t = a[sc.first_touch_bar[a] >= 0]
                bo = a[sc.breakout_bar[a] >= 0]
                r[ap] = {"active": int(len(a)), "reach": _rate(sc.reached[a]),
                         "reject_first_given_touch": _rate(sc.first_touch_reject[t]),
                         "accept_given_breakout": _rate(sc.accept_bar[bo] >= 0)}
            row[pname] = r
        out[cls] = row
    return {"cuts": list(LV.RANGE_CLASS_CUTS), "rank_window_sessions": 250, "classes": out}


def vol_condition_tables(f: MarketFrame, ctx: Context, periods: Periods) -> dict[str, Any]:
    vm = V.fit_models(f, ctx, V.WINDOWS["60m"])
    out = {}
    for cond in ("COMPRESSION", "LARGE_CANDLE", "FAILED_BREAKOUT", "LEVEL_FIRST_TOUCH", "MID_CROSS", "OR30_BREAK",
                 "AFTER_EXTREME_SESSION", "AFTER_NARROW_SESSION"):
        m = vol_condition_mask(f, ctx, cond) & np.isfinite(vm.y)
        s, b = np.nonzero(m)
        row = {}
        rh, rs = vm.resid("HAR"), vm.resid("SEASONAL")
        for pn, sel in _period_sel(periods, s).items():
            ss, bb = s[sel], b[sel]
            h, q = rh[ss, bb], rs[ss, bb]
            row[pn] = {"n": int(np.isfinite(h).sum()), "resid_vs_har_mean": _rate(h[np.isfinite(h)]),
                       "resid_vs_seasonal_mean": _rate(q[np.isfinite(q)])}
        out[cond] = row
    prof = {}
    for r in ("LOW", "MID", "HIGH"):
        sel = f.vol_regime == r
        prof[r] = [float(np.nanmean(vm.y[sel, b])) if np.isfinite(vm.y[sel, b]).any() else None for b in range(f.B)]
    return {"conditions": out, "time_of_day_log_range_60m_by_regime": prof,
            "note": "Residual = realised minus forecast log range of the next 60 minutes (positive = expansion)."}


@dataclass
class M34Program:
    abnormal_dates: tuple[str, ...]
    scan: InteractionScanConfig = InteractionScanConfig()
    cost_round_trip_pct: float = 0.60
    include_autonomous: bool = True
    only_ids: tuple[str, ...] = ()
    limitations: tuple[str, ...] = M34_LIMITATIONS

    def describe(self) -> dict[str, Any]:
        return {"program": "M3.4", "version": M34_PROGRAM_VERSION, "levels": LV.policy_description(),
                "volatility": V.describe(), "abnormal_dates": sorted(self.abnormal_dates),
                "interaction_scan": asdict(self.scan), "include_autonomous": self.include_autonomous,
                "only_ids": list(self.only_ids), "contexts": sorted(LEVEL_CONTEXTS), "sequences": SEQUENCES}

    def prepare(self, frame: MarketFrame, ctx: Context, periods: Periods) -> None:
        ctx.cache["abnormal_dates"] = tuple(self.abnormal_dates)

    def build_specs(self, frame, periods, ctx, config) -> tuple[list[HypothesisSpec], list[dict[str, Any]]]:
        specs = prespecified_m34()
        screening: list[dict[str, Any]] = []
        if self.include_autonomous:
            auto, screening = scan_interactions(frame.head(periods.discovery_end), self.abnormal_dates, self.scan)
            specs += auto
        if self.only_ids:
            specs = [s for s in specs if s.hypothesis_id in self.only_ids]
        for s in specs:
            s.validate()
        return specs, screening

    def descriptive(self, frame, periods, ctx) -> dict[str, Any]:
        pol = LV.LevelPolicy()
        ls = LV.level_set(frame, ctx)
        uniq = lambda a: {str(k): int(c) for k, c in zip(*np.unique(a.astype(str), return_counts=True))}  # noqa: E731
        return {
            "level_methodology": {**LV.policy_description(), "eligibility": uniq(ls.reason),
                                  "open_classes": uniq(LV.open_class(frame, ls, pol)),
                                  "range_classes": uniq(ls.range_class[ls.eligible]),
                                  "abnormal_dates": sorted(self.abnormal_dates)},
            "levels": level_tables(frame, ctx, periods, pol),
            "normalisation_robustness": normalisation_robustness(frame, ctx, periods),
            "opening_classes": opening_class_tables(frame, ctx, periods, pol),
            "sequences": sequence_tables(frame, ctx, periods, pol),
            "range_classes": range_class_tables(frame, ctx, periods, pol),
            "volatility_forecasts": V.evaluate_forecasts(frame, ctx, periods),
            "volatility_measures": V.measure_comparison(frame, ctx, periods),
            "volatility_applications": V.intervals_and_applications(frame, ctx, periods, self.cost_round_trip_pct),
            "volatility_conditions": vol_condition_tables(frame, ctx, periods),
        }


__all__ = ["InteractionScanConfig", "LEVEL_CONTEXTS", "M34Program", "M34_LIMITATIONS", "M34_PROGRAM_VERSION",
           "SEQUENCES", "prespecified_m34", "scan_interactions", "sequence_instances", "sequence_labels", "visits",
           "vol_condition_mask"]
