"""Previous-session reference levels (M3.4, levels.m34.v1): PDH, PDL and the range midpoint.

Levels (known before the session opens, so causal at every bar of the session):
  PDH = high of the previous completed eligible session, PDL = its low, PD_MID = (PDH + PDL) / 2.
  PD_MID is the arithmetic midpoint of the previous range only; there is no volume in the data, so
  it is not VWAP, POC or any volume-weighted value.

Session eligibility (the frame holds complete regular 75-bar sessions only):
  NO_PREVIOUS_SESSION        first session of the frame
  SPECIAL_WEEKEND_SESSION    the session itself falls on a Saturday/Sunday (special session)
  PREVIOUS_SPECIAL_WEEKEND   the previous frame session is a weekend special session
  INTERVENING_ABNORMAL       a quality-excluded session (partial, missing intervals, short, special,
                             Muhurat) lies between the previous frame session and this one, so the
                             true "previous session" range is not a clean regular session
  LONG_DATA_GAP              more than 10 calendar days since the previous session
  NO_UNIT                    the normalisation unit is unavailable (ATR warm-up)
  ELIGIBLE                   levels used in research
Weekends and exchange holidays need no special handling: they have no rows.

Interaction definitions are written for a level approached from the opening side. Prices are
"oriented" (multiplied by -1 when the level is below the open) so that every definition reads as a
level ABOVE the price. u is the per-session normalisation unit (LevelPolicy.norm):
  TOUCH            a bar whose oriented high reaches L - tau_touch*u while armed; the session starts
                   armed and re-arms after the oriented high retreats below L - reset*u (episode count)
  REJECTION        touch bar closing back on the opening side (close < L)
  SWEEP            rejection bar whose extreme traded beyond L + tau_break*u (wick through, close back)
                   -- a price-action proxy only, not evidence of stop orders or institutional activity
  CROSS            any bar whose oriented high exceeds L + tau_touch*u
  BREAKOUT         first close beyond L + tau_break*u (the close, not a wick, decides)
  ACCEPTANCE       BREAKOUT followed by accept_bars further closes beyond L (decided at the last one)
  FAILED_BREAKOUT  after BREAKOUT, a close back below L within fail_window bars (decided at that close)
  RETEST           after ACCEPTANCE, the first bar whose oriented low comes back to L + tau_touch*u;
                   RETEST_HOLD closes beyond L, RETEST_FAIL closes at or below L
  RECLAIM          after FAILED_BREAKOUT, a later close beyond L + tau_break*u
Every decision uses the close of the deciding bar; trade-like measurement enters at the next open.

Placebo control: the same scanner runs on placebo levels placed at fixed normalised distances from
the session open (both sides). Rates measured on DISCOVERY placebo levels form baselines conditioned
on distance, side, time-of-day segment and volatility regime; a real level is "special" only if its
behaviour differs from what an arbitrary level at the same normalised distance shows.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any, Iterable

import numpy as np

from .frame import MarketFrame
from .library import Context
from .measures import EXIT_TIME, EventDef, ExitSpec, RelationDef
from .stats import SE_CLUSTER, SE_HAC

LEVELS_VERSION = "levels.m34.v1"
NORMALISATIONS = ("ATR", "PREV_RANGE", "PCT", "POINTS")
NORM_DESCRIPTIONS = {
    "ATR": "u = ATR(14) of 5-minute bars at the previous session's final close",
    "PREV_RANGE": "u = 0.1 x previous-session range (points)",
    "PCT": "u = 0.10% of the session open",
    "POINTS": "u = 15 index points (fixed; robustness check only)",
}
PLACEBO_Z = (0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 15.0, 20.0)
# Distance-bin edges (units) for conditional baselines; each bin holds at least two placebo distances.
Z_BINS = (0.75, 1.75, 3.5, 5.5, 9.0, 13.5)
SESSION_QUANTITIES = ("REACH", "CLOSE_BEYOND", "CROSS_COUNT", "TIME_BEYOND")
MIN_CELL = 30                      # minimum placebo observations per baseline cell before falling back
RANGE_CLASS_CUTS = (0.2, 0.8, 0.95)
RANGE_CLASSES = ("NARROW", "NORMAL", "WIDE", "EXTREME")
OPEN_CLASSES = ("OPEN_ABOVE_PDH", "OPEN_AT_PDH", "OPEN_BETWEEN_PDH_AND_MID", "OPEN_AT_MID",
                "OPEN_BETWEEN_MID_AND_PDL", "OPEN_AT_PDL", "OPEN_BELOW_PDL")
APPROACHES = {
    "PDH_FROM_BELOW": ("PDH", 1), "PDH_FROM_ABOVE": ("PDH", -1),
    "PDL_FROM_ABOVE": ("PDL", -1), "PDL_FROM_BELOW": ("PDL", 1),
    "MID": ("MID", 0),
}
COMBINED = {"PDX_INSIDE": ("PDH_FROM_BELOW", "PDL_FROM_ABOVE"), "PDX_OUTSIDE": ("PDH_FROM_ABOVE", "PDL_FROM_BELOW")}
EVENTS = ("FIRST_TOUCH", "REJECTION_FIRST", "SWEEP_FIRST", "BREAKOUT", "ACCEPTANCE", "FAILED_BREAKOUT",
          "RETEST_HOLD", "RETEST_FAIL", "RECLAIM", "TOUCH_2", "TOUCH_3P", "REJECTION_ANY", "SWEEP_ANY")
QUANTITIES = ("REACH", "CLOSE_BEYOND", "REJECT_FIRST", "SWEEP_FIRST", "ACCEPT", "FAIL", "RETEST_HOLD", "RECLAIM",
              "REJECT_BY_TOUCH", "CROSS_COUNT", "TIME_BEYOND")


@dataclass(frozen=True)
class LevelPolicy:
    norm: str = "ATR"
    tau_touch: float = 0.10
    tau_break: float = 0.25
    accept_bars: int = 2
    fail_window: int = 6
    reset_units: float = 1.0
    open_band: float = 0.10

    def validate(self) -> None:
        if self.norm not in NORMALISATIONS:
            raise ValueError(f"unknown normalisation {self.norm!r}")
        if not (0 <= self.tau_touch < self.tau_break) or self.accept_bars < 1 or self.fail_window < 1:
            raise ValueError("invalid level policy")

    def key(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)

    @classmethod
    def from_params(cls, p: dict[str, Any]) -> "LevelPolicy":
        names = cls.__dataclass_fields__
        pol = cls(**{k: p[k] for k in names if k in p})
        pol.validate()
        return pol


def policy_description() -> dict[str, Any]:
    return {"version": LEVELS_VERSION, "primary_policy": asdict(LevelPolicy()), "normalisations": NORM_DESCRIPTIONS,
            "placebo_distances_units": list(PLACEBO_Z), "distance_bins_units": list(Z_BINS),
            "baseline_min_cell": MIN_CELL, "baseline_min_group_sessions": MIN_GROUP_SESSIONS,
            "baseline_conditioning": {"session_quantities": "exact distance within (side, previous-range class, "
                                      "volatility regime), falling back to coarser groups",
                                      "conditional_quantities": "(side, distance bin, previous-range class, segment, "
                                      "volatility regime) cells, falling back to coarser cells"},
            "range_class_cuts": list(RANGE_CLASS_CUTS),
            "range_class_rank_window_sessions": 250, "open_classes": list(OPEN_CLASSES)}


# ---------------------------------------------------------------------- levels and eligibility


@dataclass
class LevelSet:
    pdh: np.ndarray
    pdl: np.ndarray
    mid: np.ndarray
    eligible: np.ndarray
    reason: np.ndarray
    prev_range: np.ndarray       # points
    prev_range_rank: np.ndarray  # causal rank of the previous range % among the 250 before it
    range_class: np.ndarray
    prev_dir: np.ndarray         # +1 previous session closed above its open, -1 below, 0 flat
    units: dict[str, np.ndarray] = field(default_factory=dict)

    def unit(self, norm: str) -> np.ndarray:
        return self.units[norm]

    def level(self, name: str) -> np.ndarray:
        return {"PDH": self.pdh, "PDL": self.pdl, "MID": self.mid}[name]


def eligibility(f: MarketFrame, abnormal_dates: Iterable[str]) -> tuple[np.ndarray, np.ndarray]:
    abn = sorted(date.fromisoformat(d) for d in abnormal_dates)
    ok = np.zeros(f.S, dtype=bool)
    reason = np.array(["ELIGIBLE"] * f.S, dtype=object)
    for s in range(f.S):
        d = f.dates[s]
        if s == 0:
            reason[s] = "NO_PREVIOUS_SESSION"
            continue
        dp = f.dates[s - 1]
        if d.weekday() >= 5:
            reason[s] = "SPECIAL_WEEKEND_SESSION"
        elif dp.weekday() >= 5:
            reason[s] = "PREVIOUS_SPECIAL_WEEKEND"
        elif any(dp < a < d for a in abn):
            reason[s] = "INTERVENING_ABNORMAL"
        elif (d - dp).days > 10:
            reason[s] = "LONG_DATA_GAP"
        else:
            ok[s] = True
    return ok, reason


def level_set(f: MarketFrame, ctx: Context) -> LevelSet:
    key = ("levelset", _fhash(f))
    if key in ctx.cache:
        return ctx.cache[key]
    ok, reason = eligibility(f, ctx.cache.get("abnormal_dates", ()))
    pdh, pdl = f.prev(f.s_high), f.prev(f.s_low)
    mid = (pdh + pdl) / 2
    prev_range = pdh - pdl
    pr_pct = f.prev(f.s_range_pct)
    rank = f.trailing_rank(pr_pct, 250)
    rc = np.array(["UNKNOWN"] * f.S, dtype=object)
    a, b, c = RANGE_CLASS_CUTS
    rc[rank < a] = "NARROW"
    rc[(rank >= a) & (rank < b)] = "NORMAL"
    rc[(rank >= b) & (rank < c)] = "WIDE"
    rc[rank >= c] = "EXTREME"
    po, pc = f.prev(f.s_open), f.prev(f.s_close)
    prev_dir = np.sign(np.nan_to_num(pc - po)).astype(int)
    atr_prev = np.full(f.S, np.nan)
    atr_prev[1:] = f.atr[:-1, -1]
    units = {"ATR": atr_prev, "PREV_RANGE": 0.1 * prev_range, "PCT": 0.001 * f.s_open,
             "POINTS": np.full(f.S, 15.0)}
    for norm, u in units.items():
        bad = ~np.isfinite(u) | (u <= 0)
        if norm == "ATR":
            reason[ok & bad] = "NO_UNIT"
            ok = ok & ~bad
    ls = LevelSet(pdh, pdl, mid, ok, reason, prev_range, rank, rc, prev_dir, units)
    ctx.cache[key] = ls
    return ls


def open_class(f: MarketFrame, ls: LevelSet, pol: LevelPolicy) -> np.ndarray:
    o, u = f.s_open, ls.unit(pol.norm)
    band = pol.open_band * u
    out = np.array(["UNAVAILABLE"] * f.S, dtype=object)
    for s in np.nonzero(ls.eligible)[0]:
        x, hh, mm, ll, bd = o[s], ls.pdh[s], ls.mid[s], ls.pdl[s], band[s]
        if x > hh + bd:
            out[s] = "OPEN_ABOVE_PDH"
        elif x >= hh - bd:
            out[s] = "OPEN_AT_PDH"
        elif x > mm + bd:
            out[s] = "OPEN_BETWEEN_PDH_AND_MID"
        elif x >= mm - bd:
            out[s] = "OPEN_AT_MID"
        elif x > ll + bd:
            out[s] = "OPEN_BETWEEN_MID_AND_PDL"
        elif x >= ll - bd:
            out[s] = "OPEN_AT_PDL"
        else:
            out[s] = "OPEN_BELOW_PDL"
    return out


# ---------------------------------------------------------------------- the interaction scanner


@dataclass
class LevelScan:
    """Result of scanning one level per session. Bar masks are (S, 75); per-session arrays are (S,)."""

    active: np.ndarray
    orient: np.ndarray
    level: np.ndarray
    unit: np.ndarray
    z_open: np.ndarray              # oriented distance from the open to the level, in units
    masks: dict[str, np.ndarray]
    reached: np.ndarray
    first_touch_bar: np.ndarray
    breakout_bar: np.ndarray
    accept_bar: np.ndarray
    fail_bar: np.ndarray
    retest_bar: np.ndarray
    retest_hold: np.ndarray
    reclaim_bar: np.ndarray
    first_touch_reject: np.ndarray
    first_touch_sweep: np.ndarray
    close_beyond: np.ndarray
    cross_count: np.ndarray
    time_beyond: np.ndarray
    n_touches: np.ndarray
    episodes: dict[str, np.ndarray]   # per touch episode: s, b, k, reject, sweep, breakout


def scan_level(f: MarketFrame, level: np.ndarray, orient: np.ndarray, unit: np.ndarray, active: np.ndarray,
               pol: LevelPolicy) -> LevelScan:
    S, B = f.S, f.B
    names = ("TOUCH", "FIRST_TOUCH", "REJECTION_ANY", "REJECTION_FIRST", "SWEEP_ANY", "SWEEP_FIRST", "BREAKOUT",
             "ACCEPTANCE", "FAILED_BREAKOUT", "RETEST", "RETEST_HOLD", "RETEST_FAIL", "RECLAIM", "TOUCH_2",
             "TOUCH_3P", "CROSS")
    masks = {k: np.zeros((S, B), dtype=bool) for k in names}
    ival = lambda: np.full(S, -1, dtype=int)  # noqa: E731
    reached = np.zeros(S, dtype=bool)
    ftb, bob, acb, fab, rtb, rcb = ival(), ival(), ival(), ival(), ival(), ival()
    rth = np.zeros(S, dtype=bool)
    ftr = np.zeros(S, dtype=bool)
    fts = np.zeros(S, dtype=bool)
    cb = np.zeros(S, dtype=bool)
    cc = np.zeros(S, dtype=int)
    tbf = np.full(S, np.nan)
    nt = np.zeros(S, dtype=int)
    z_open = np.full(S, np.nan)
    ep: dict[str, list] = {k: [] for k in ("s", "b", "k", "reject", "sweep", "breakout")}
    act = np.asarray(active, dtype=bool) & np.isfinite(level) & np.isfinite(unit) & (unit > 0) & (orient != 0)
    for s in np.nonzero(act)[0].tolist():
        o_ = int(orient[s])
        L = o_ * float(level[s])
        u = float(unit[s])
        if o_ > 0:
            hi, lo = f.h[s].tolist(), f.l[s].tolist()
        else:
            hi, lo = (-f.l[s]).tolist(), (-f.h[s]).tolist()
        cl = (o_ * f.c[s]).tolist()
        op = o_ * float(f.o[s, 0])
        z_open[s] = (L - op) / u
        tt, tb, rs = pol.tau_touch * u, pol.tau_break * u, pol.reset_units * u
        cb[s] = cl[-1] > L
        tbf[s] = float(np.mean(np.asarray(cl) > L))
        prev_side = op > L
        n_cross = 0
        for b in range(B):
            side = cl[b] > L
            if side != prev_side:
                n_cross += 1
            prev_side = side
        cc[s] = n_cross
        if max(hi) < L - tt:
            continue
        reached[s] = True
        armed, k = True, 0
        bo = acc = fail = rt = rc = -1
        for b in range(B):
            h_, c_ = hi[b], cl[b]
            if h_ > L + tt:
                masks["CROSS"][s, b] = True
            if armed and h_ >= L - tt:
                k += 1
                armed = False
                rej = c_ < L
                swp = rej and h_ > L + tb
                brk = c_ > L + tb
                masks["TOUCH"][s, b] = True
                if k == 1:
                    masks["FIRST_TOUCH"][s, b] = True
                    ftb[s] = b
                    ftr[s], fts[s] = rej, swp
                    masks["REJECTION_FIRST"][s, b] = rej
                    masks["SWEEP_FIRST"][s, b] = swp
                elif k == 2:
                    masks["TOUCH_2"][s, b] = True
                else:
                    masks["TOUCH_3P"][s, b] = True
                masks["REJECTION_ANY"][s, b] = rej
                masks["SWEEP_ANY"][s, b] = swp
                for key, v in (("s", s), ("b", b), ("k", k), ("reject", rej), ("sweep", swp), ("breakout", brk)):
                    ep[key].append(v)
            elif not armed and h_ < L - rs:
                armed = True
            if bo < 0 and c_ > L + tb:
                bo = b
        nt[s] = k
        if bo >= 0:
            bob[s] = bo
            masks["BREAKOUT"][s, bo] = True
            if bo + pol.accept_bars <= B - 1 and all(cl[j] > L for j in range(bo + 1, bo + pol.accept_bars + 1)):
                acc = bo + pol.accept_bars
                acb[s] = acc
                masks["ACCEPTANCE"][s, acc] = True
            for j in range(bo + 1, min(bo + pol.fail_window, B - 1) + 1):
                if cl[j] < L:
                    fail = j
                    break
            if fail >= 0:
                fab[s] = fail
                masks["FAILED_BREAKOUT"][s, fail] = True
                for j in range(fail + 1, B):
                    if cl[j] > L + tb:
                        rc = j
                        break
                if rc >= 0:
                    rcb[s] = rc
                    masks["RECLAIM"][s, rc] = True
            if acc >= 0:
                for j in range(acc + 1, B):
                    if lo[j] <= L + tt:
                        rt = j
                        break
                if rt >= 0:
                    rtb[s] = rt
                    rth[s] = cl[rt] > L
                    masks["RETEST"][s, rt] = True
                    masks["RETEST_HOLD" if rth[s] else "RETEST_FAIL"][s, rt] = True
    episodes = {k: np.asarray(v, dtype=int if k in ("s", "b", "k") else bool) for k, v in ep.items()}
    return LevelScan(act, np.asarray(orient, dtype=int), np.asarray(level, dtype=float), np.asarray(unit, dtype=float),
                     z_open, masks, reached, ftb, bob, acb, fab, rtb, rth, rcb, ftr, fts, cb, cc, tbf, nt, episodes)


def approach_arrays(f: MarketFrame, ls: LevelSet, approach: str, pol: LevelPolicy
                    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    name, o_ = APPROACHES[approach]
    level = ls.level(name)
    u = ls.unit(pol.norm)
    op = f.s_open
    if o_ == 0:
        orient = np.where(op < level, 1, -1)
    else:
        orient = np.full(f.S, o_, dtype=int)
    active = ls.eligible & (orient * op < orient * level - pol.open_band * u)
    return level, orient, u, active


def get_scan(f: MarketFrame, ctx: Context, approach: str, pol: LevelPolicy) -> LevelScan:
    key = ("scan", _fhash(f), approach, pol.key())
    if key not in ctx.cache:
        ls = level_set(f, ctx)
        ctx.cache[key] = scan_level(f, *approach_arrays(f, ls, approach, pol), pol)
    return ctx.cache[key]


# ---------------------------------------------------------------------- placebo baselines


def placebo_scans(f: MarketFrame, ctx: Context, pol: LevelPolicy) -> list[tuple[float, int, LevelScan]]:
    key = ("placebo", _fhash(f), pol.key())
    if key not in ctx.cache:
        ls = level_set(f, ctx)
        u = ls.unit(pol.norm)
        out = []
        for z in PLACEBO_Z:
            for o_ in (1, -1):
                lvl = f.s_open + o_ * z * u
                out.append((z, o_, scan_level(f, lvl, np.full(f.S, o_), u, ls.eligible, pol)))
        ctx.cache[key] = out
    return ctx.cache[key]


def zbin(z: np.ndarray) -> np.ndarray:
    return np.searchsorted(np.asarray(Z_BINS), np.asarray(z, dtype=float), side="right")


def _seg_index(f: MarketFrame, bars: np.ndarray) -> np.ndarray:
    segs = list(dict.fromkeys(f.segments().tolist()))
    lut = {n: i for i, n in enumerate(segs)}
    sb = f.segments()
    return np.array([lut[sb[int(b)]] if b >= 0 else -1 for b in bars], dtype=int)


def _vol_index(f: MarketFrame, sessions: np.ndarray) -> np.ndarray:
    lut = {"LOW": 0, "MID": 1, "HIGH": 2}
    vr = f.vol_regime
    return np.array([lut.get(vr[int(s)], 3) for s in sessions], dtype=int)


def _range_index(ls: LevelSet, sessions: np.ndarray) -> np.ndarray:
    lut = {c: i for i, c in enumerate(RANGE_CLASSES)}
    return np.array([lut.get(ls.range_class[int(s)], len(RANGE_CLASSES)) for s in sessions], dtype=int)


@dataclass
class _Cells:
    """Hierarchical cell rates: full key -> shorter prefixes -> overall (needs MIN_CELL observations)."""

    tables: list[dict[tuple, tuple[float, int]]]
    overall: float

    @classmethod
    def fit(cls, keys: np.ndarray, y: np.ndarray) -> "_Cells":
        y = np.asarray(y, dtype=float)
        keys = np.asarray(keys)
        tables = []
        width = keys.shape[1] if keys.ndim == 2 and len(keys) else 0
        for w in range(width, 0, -1):
            agg: dict[tuple, list[float]] = {}
            for kk, v in zip(map(tuple, keys[:, :w].tolist()), y.tolist()):
                a = agg.setdefault(kk, [0.0, 0])
                a[0] += v
                a[1] += 1
            tables.append({kk: (a[0] / a[1], a[1]) for kk, a in agg.items()})
        return cls(tables, float(y.mean()) if len(y) else float("nan"))

    def predict(self, keys: np.ndarray) -> np.ndarray:
        out = np.full(len(keys), self.overall)
        width = len(self.tables)
        for i, kk in enumerate(map(tuple, np.asarray(keys).tolist())):
            for t, table in enumerate(self.tables):
                w = width - t
                hit = table.get(kk[:w])
                if hit and hit[1] >= MIN_CELL:
                    out[i] = hit[0]
                    break
        return out


def quantity_samples(f: MarketFrame, ctx: Context, scan: LevelScan, quantity: str) -> dict[str, np.ndarray]:
    """Per-observation (session, bar, outcome, key) for one quantity of one scanned level.

    Conditional quantities use the key (orient, distance bin, previous-range class, segment,
    volatility regime) -- REJECT_BY_TOUCH prefixes the touch number -- identical for real and placebo
    levels; session quantities carry (orient, range class, volatility regime) in "group" and are
    compared at the exact distance. bar is the conditioning event's bar (-1 for session quantities).
    """
    ls = level_set(f, ctx)
    if quantity in SESSION_QUANTITIES:
        s = np.nonzero(scan.active)[0]
        y = {"REACH": scan.reached, "CLOSE_BEYOND": scan.close_beyond, "CROSS_COUNT": scan.cross_count,
             "TIME_BEYOND": scan.time_beyond}[quantity][s].astype(float)
        bars = np.full(len(s), -1)
        group = np.column_stack([scan.orient[s], _range_index(ls, s), _vol_index(f, s)])
        return {"s": s, "b": bars, "y": y, "keys": group, "z": scan.z_open[s]}
    if quantity == "REJECT_BY_TOUCH":
        e = scan.episodes
        s, b = e["s"], e["b"]
        keys = np.column_stack([np.minimum(e["k"], 3), scan.orient[s], zbin(scan.z_open[s]), _range_index(ls, s),
                                _seg_index(f, b), _vol_index(f, s)])
        return {"s": s, "b": b, "y": e["reject"].astype(float), "keys": keys, "z": scan.z_open[s], "k": e["k"]}
    cond, bar_arr, y_arr = {
        "REJECT_FIRST": (scan.first_touch_bar >= 0, scan.first_touch_bar, scan.first_touch_reject),
        "SWEEP_FIRST": (scan.first_touch_bar >= 0, scan.first_touch_bar, scan.first_touch_sweep),
        "ACCEPT": (scan.breakout_bar >= 0, scan.breakout_bar, scan.accept_bar >= 0),
        "FAIL": (scan.breakout_bar >= 0, scan.breakout_bar, scan.fail_bar >= 0),
        "RETEST_HOLD": (scan.retest_bar >= 0, scan.retest_bar, scan.retest_hold),
        "RECLAIM": (scan.fail_bar >= 0, scan.fail_bar, scan.reclaim_bar >= 0),
    }[quantity]
    s = np.nonzero(cond & scan.active)[0]
    b = bar_arr[s]
    keys = np.column_stack([scan.orient[s], zbin(scan.z_open[s]), _range_index(ls, s), _seg_index(f, b),
                            _vol_index(f, s)])
    return {"s": s, "b": b, "y": y_arr[s].astype(float), "keys": keys, "z": scan.z_open[s]}


def _fhash(f: MarketFrame) -> str:
    return f._get("m34_content_hash", f.content_hash)


MIN_GROUP_SESSIONS = 150


def _session_curve(f: MarketFrame, ctx: Context, pol: LevelPolicy, quantity: str) -> dict[tuple, tuple[np.ndarray, int]]:
    """Mean of a session quantity on DISCOVERY placebo levels per placebo distance, for each group
    (orient, range class, volatility regime) and its prefixes (orient, range class) and (orient,)."""
    key = ("session_curve", _fhash(f), pol.key(), quantity, ctx.discovery_end)
    if key not in ctx.cache:
        sums: dict[tuple, np.ndarray] = {}
        cnts: dict[tuple, np.ndarray] = {}
        nz = len(PLACEBO_Z)
        zi = {z: i for i, z in enumerate(PLACEBO_Z)}
        for z, _o, sc in placebo_scans(f, ctx, pol):
            q = quantity_samples(f, ctx, sc, quantity)
            keep = q["s"] < ctx.discovery_end
            for g, y in zip(map(tuple, q["keys"][keep].tolist()), q["y"][keep].tolist()):
                for w in (3, 2, 1):
                    gk = g[:w]
                    if gk not in sums:
                        sums[gk], cnts[gk] = np.zeros(nz), np.zeros(nz)
                    sums[gk][zi[z]] += y
                    cnts[gk][zi[z]] += 1
        ctx.cache[key] = {gk: (sums[gk] / np.maximum(cnts[gk], 1), int(cnts[gk].min())) for gk in sums}
    return ctx.cache[key]


def session_baseline(f: MarketFrame, ctx: Context, pol: LevelPolicy, quantity: str, groups: np.ndarray,
                     z: np.ndarray) -> np.ndarray:
    """Placebo expectation at the exact distance (linear in log distance) within the most specific
    group holding at least MIN_GROUP_SESSIONS discovery sessions at every placebo distance."""
    curves = _session_curve(f, ctx, pol, quantity)
    lz = np.log(np.asarray(PLACEBO_Z))
    lzq = np.log(np.clip(np.asarray(z, dtype=float), PLACEBO_Z[0], PLACEBO_Z[-1]))
    out = np.full(len(z), np.nan)
    for i, g in enumerate(map(tuple, np.asarray(groups).tolist())):
        for w in (3, 2, 1):
            hit = curves.get(g[:w])
            if hit is not None and (hit[1] >= MIN_GROUP_SESSIONS or w == 1):
                out[i] = np.interp(lzq[i], lz, hit[0])
                break
    return out


def reach_baseline(f: MarketFrame, ctx: Context, pol: LevelPolicy, groups: np.ndarray, z: np.ndarray) -> np.ndarray:
    return session_baseline(f, ctx, pol, "REACH", groups, z)


def baseline_model(f: MarketFrame, ctx: Context, pol: LevelPolicy, quantity: str) -> _Cells:
    key = ("baseline", _fhash(f), pol.key(), quantity, ctx.discovery_end)
    if key not in ctx.cache:
        ks, ys = [], []
        for _z, _o, sc in placebo_scans(f, ctx, pol):
            q = quantity_samples(f, ctx, sc, quantity)
            keep = q["s"] < ctx.discovery_end
            ks.append(q["keys"][keep])
            ys.append(q["y"][keep])
        keys = np.concatenate(ks) if ks else np.zeros((0, 4), int)
        ctx.cache[key] = _Cells.fit(keys, np.concatenate(ys) if ys else np.zeros(0))
    return ctx.cache[key]


def residual_samples(f: MarketFrame, ctx: Context, approach: str, quantity: str, pol: LevelPolicy
                     ) -> dict[str, np.ndarray]:
    """Real-level outcomes minus the placebo expectation for the same distance / side / time / regime."""
    approaches = COMBINED.get(approach, (approach,))
    parts = []
    for ap in approaches:
        sc = get_scan(f, ctx, ap, pol)
        q = quantity_samples(f, ctx, sc, quantity)
        if quantity in SESSION_QUANTITIES:
            keep = q["z"] >= PLACEBO_Z[0]
            q = {k: v[keep] for k, v in q.items()}
            expected = session_baseline(f, ctx, pol, quantity, q["keys"], q["z"])
        else:
            expected = baseline_model(f, ctx, pol, quantity).predict(q["keys"])
        q["expected"] = expected
        q["resid"] = q["y"] - expected
        q["approach"] = np.array([ap] * len(q["s"]), dtype=object)
        parts.append(q)
    out = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    order = np.lexsort((out["b"], out["s"]))
    return {k: v[order] for k, v in out.items()}


# ---------------------------------------------------------------------- builders


def _policy(p: dict[str, Any]) -> LevelPolicy:
    return LevelPolicy.from_params(p)


def _exit(p: dict[str, Any]) -> ExitSpec:
    return ExitSpec(p.get("exit", EXIT_TIME), int(p.get("horizon", 12)), p.get("stop_atr"), p.get("target_atr"))


def level_event_masks(f: MarketFrame, ctx: Context, approach: str, event: str, pol: LevelPolicy
                      ) -> tuple[np.ndarray, np.ndarray]:
    mask = np.zeros((f.S, f.B), dtype=bool)
    direction = np.zeros((f.S, f.B), dtype=int)
    for ap in COMBINED.get(approach, (approach,)):
        sc = get_scan(f, ctx, ap, pol)
        m = sc.masks[event]
        mask |= m
        direction = np.where(m, sc.orient[:, None], direction)
    return mask, direction


def build_level_event(f: MarketFrame, ctx: Context, p: dict[str, Any]) -> EventDef:
    pol = _policy(p)
    mask, direction = level_event_masks(f, ctx, p["approach"], p["event"], pol)
    return EventDef(mask, direction, _exit(p), note=f"{p['approach']} {p['event']}")


def build_level_vs_placebo(f: MarketFrame, ctx: Context, p: dict[str, Any]) -> RelationDef:
    pol = _policy(p)
    q = residual_samples(f, ctx, p["approach"], p["quantity"], pol)
    sel = np.ones(len(q["s"]), dtype=bool)
    if p.get("open_class"):
        oc = open_class(f, level_set(f, ctx), pol)
        sel &= np.array([oc[s] == p["open_class"] for s in q["s"]], dtype=bool)
    per_session = p["quantity"] != "REJECT_BY_TOUCH" and p["approach"] not in COMBINED
    if p.get("x") == "TOUCH_NUMBER":
        x = np.minimum(q["k"], 3).astype(float)
    elif p.get("x") == "PREV_RANGE_RANK":
        x = level_set(f, ctx).prev_range_rank[q["s"]]
    else:
        x = None
    if x is not None:
        sel &= np.isfinite(x)
    return RelationDef(y=q["resid"][sel], x=None if x is None else x[sel], session=q["s"][sel],
                       se=SE_HAC if per_session and x is None else SE_CLUSTER,
                       unit="session" if per_session else "event", mu0=0.0,
                       extra={"mean_observed": float(q["y"][sel].mean()) if sel.any() else None,
                              "mean_placebo_expected": float(q["expected"][sel].mean()) if sel.any() else None})


def build_level_symmetry(f: MarketFrame, ctx: Context, p: dict[str, Any]) -> RelationDef:
    """Placebo-adjusted outcome at PDH (x=1) versus PDL (x=0); slope = PDH minus PDL difference."""
    pol = _policy(p)
    a = residual_samples(f, ctx, p["pdh_approach"], p["quantity"], pol)
    b = residual_samples(f, ctx, p["pdl_approach"], p["quantity"], pol)
    y = np.concatenate([a["resid"], b["resid"]])
    x = np.concatenate([np.ones(len(a["s"])), np.zeros(len(b["s"]))])
    s = np.concatenate([a["s"], b["s"]])
    order = np.argsort(s, kind="stable")
    return RelationDef(y=y[order], x=x[order], session=s[order], se=SE_CLUSTER, unit="event")


__all__ = ["APPROACHES", "COMBINED", "EVENTS", "LEVELS_VERSION", "LevelPolicy", "LevelScan", "LevelSet",
           "NORMALISATIONS", "OPEN_CLASSES", "PLACEBO_Z", "QUANTITIES", "RANGE_CLASSES", "approach_arrays",
           "baseline_model", "build_level_event", "build_level_symmetry", "build_level_vs_placebo", "eligibility",
           "get_scan", "level_event_masks", "level_set", "open_class", "placebo_scans", "policy_description",
           "quantity_samples", "reach_baseline", "residual_samples", "scan_level", "zbin"]
