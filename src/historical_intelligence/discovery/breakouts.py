"""M3.5 research: what NIFTY does after crossing the previous session's high / low (breakouts.m35.v1).

Event definitions, path outcomes and event conditions come from src.live_intelligence.core (one
implementation shared with live QORVEX analysis); this module adds the research layer:
  * real event tables over eligible sessions (levels.m34.v1 eligibility, u = previous-session ATR)
  * frozen cut-offs for the conditions, fitted on DISCOVERY sessions only
  * placebo events: the same scanner on placebo levels at fixed normalised distances from the open,
    DISCOVERY sessions only; baselines are hierarchical cells over (side, distance bin, time-of-day
    segment, volatility regime, approach speed, first/repeated crossing, previous-range class)
  * builders for the engine: placebo-adjusted outcomes, PDH-versus-PDL symmetry, trade-like events
    (approved costs) and conditional scenarios
  * the scenario screen (S9, DISCOVERY only, full screening log) and every descriptive table
Failed breakouts / breakdowns are a separate family measured from the bar where the failure is known.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from itertools import combinations
from typing import Any

import numpy as np

from src.live_intelligence import core as K

from . import levels as LV
from . import volatility as V
from .evaluation import Periods
from .frame import MarketFrame
from .hypotheses import ORIGIN_AUTONOMOUS, HypothesisSpec
from .library import Context, _ev, _rel, builder
from .measures import EventDef, ExitSpec, RelationDef
from .stats import SE_CLUSTER, mean_test

BREAKOUTS_VERSION = "breakouts.m35.v1"
OUT_NUM = ("net_points", "net_pct", "net_units", "mfe_points", "mae_points", "mfe_pct", "mae_pct", "mfe_units",
           "mae_units", "max_up_points", "max_down_points", "max_up_pct", "max_down_pct", "t_mfe_bars", "t_mae_bars",
           "t_retest_bars", "t_crossed_back_bars")
OUT_BOOL = ("retest", "retest_hold", "crossed_back", "end_beyond_level", "reached_mid", "reached_opposite",
            "reached_ext25", "reached_ext50")
METRICS = ("CONTINUATION", "REVERSAL", "RETEST", "NET_UNITS", "EXCURSION_UNITS")
METRIC_TEXT = {"CONTINUATION": "continuation frequency (net favourable move >= 0.5u without closing back across "
               "the level at the horizon)", "REVERSAL": "reversal frequency (horizon close back across the level)",
               "RETEST": "retest frequency (price returns within 0.10u of the level)",
               "NET_UNITS": "favourable net move at the horizon (units u)",
               "EXCURSION_UNITS": "MFE minus MAE over the horizon (units u)"}
BASELINE_KEYS = ("SEGMENT", "VOL_REGIME", "APPROACH", "CROSSING_NUMBER", "PREV_RANGE")
FAMILY_TEXT = {
    "PDH_UPWARD_CROSS": "PDH upward cross", "PDH_CLOSE_BREAKOUT": "PDH close-confirmed breakout",
    "PDH_FAILED_BREAKOUT": "PDH failed breakout", "PDL_DOWNWARD_CROSS": "PDL downward cross",
    "PDL_CLOSE_BREAKDOWN": "PDL close-confirmed breakdown", "PDL_FAILED_BREAKDOWN": "PDL failed breakdown"}


def describe() -> dict[str, Any]:
    return {"version": BREAKOUTS_VERSION, "core": K.policy_description(), "metrics": METRIC_TEXT,
            "placebo_distances_units": list(LV.PLACEBO_Z), "distance_bins_units": list(LV.Z_BINS),
            "baseline_keys": ["side", "distance bin", *BASELINE_KEYS], "baseline_min_cell": LV.MIN_CELL,
            "conditions": K.condition_description(),
            "sample_requirements": "engine frozen minimums (DiscoveryValidationConfig)",
            "placebo_sessions": "DISCOVERY sessions only (baselines are frozen before confirmation / holdout use)"}


# ---------------------------------------------------------------------- frozen cut-offs (DISCOVERY only)


def _fh(f: MarketFrame) -> str:
    return f._get("m34_content_hash", f.content_hash)


def compute_cuts(f: MarketFrame, ctx: Context) -> dict[str, Any]:
    key = ("m35_cuts", _fh(f), ctx.discovery_end)
    if key in ctx.cache:
        return ctx.cache[key]
    d = ctx.discovery_end
    ls = LV.level_set(f, ctx)
    u = ls.unit("ATR")
    disc = np.nonzero(ls.eligible[:d])[0]
    pr = (ls.prev_range / u)[disc]
    pr = pr[np.isfinite(pr)]
    orr = ((f.h[:, :6].max(axis=1) - f.l[:, :6].min(axis=1)) / u)[disc]
    orr = orr[np.isfinite(orr)]
    with np.errstate(divide="ignore", invalid="ignore"):
        la = np.log(f.atr_pct[:d])
    vol = []
    for b in range(f.B):
        col = la[:, b]
        col = col[np.isfinite(col)]
        vol.append([float(x) for x in np.quantile(col, [1 / 3, 2 / 3])] if len(col) else [np.nan, np.nan])
    tr = V.trailing(f, 12)
    prof = np.nanmean(tr[:d], axis=0)
    rel = tr - prof[None, :]
    cut = float(np.nanquantile(rel[:d][:, V.slots(f, 12)], 0.10))
    cuts = {"prev_range_terciles": [float(x) for x in np.quantile(pr, [1 / 3, 2 / 3])],
            "early_range_terciles": [float(x) for x in np.quantile(orr, [1 / 3, 2 / 3])],
            "vol_regime_slot_terciles": vol, "compression_profile": [float(x) for x in prof],
            "compression_cut": cut}
    speeds = []
    pol = K.BreakoutPolicy()
    for s in disc.tolist():
        for L, o in ((ls.pdh[s], 1), (ls.pdl[s], -1)):
            for ev in K.scan_crossings(f.o[s], f.h[s], f.l[s], f.c[s], L, o, u[s], pol):
                if ev.kind == K.KIND_CROSS:
                    b = ev.bar
                    ref = f.c[s, b - 6] if b >= 6 else f.o[s, 0]
                    speeds.append(o * (f.c[s, b] - ref) / u[s])
    cuts["approach_terciles"] = [float(x) for x in np.quantile(speeds, [1 / 3, 2 / 3])] if speeds else []
    cuts["fitted_on"] = f"DISCOVERY sessions 0..{d - 1}"
    ctx.cache[key] = cuts
    return cuts


# ---------------------------------------------------------------------- event tables


@dataclass
class EventTable:
    s: np.ndarray
    b: np.ndarray
    family: np.ndarray
    kind: np.ndarray
    orient: np.ndarray
    k: np.ndarray
    confirm: np.ndarray
    level: np.ndarray
    unit: np.ndarray
    prev_range: np.ndarray
    close: np.ndarray
    z: np.ndarray
    cond: dict[str, np.ndarray]
    out: dict[int, dict[str, np.ndarray]] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.s)

    def select(self, m: np.ndarray) -> "EventTable":
        return EventTable(self.s[m], self.b[m], self.family[m], self.kind[m], self.orient[m], self.k[m],
                          self.confirm[m], self.level[m], self.unit[m], self.prev_range[m], self.close[m], self.z[m],
                          {n: a[m] for n, a in self.cond.items()},
                          {h: {n: a[m] for n, a in d.items()} for h, d in self.out.items()})

    def metric(self, name: str, h: int) -> np.ndarray:
        o = self.out[h]
        cls = o["outcome"]
        if name in ("CONTINUATION", "REVERSAL", "CONSOLIDATION"):
            return np.where(o["complete"], (cls == name).astype(float), np.nan)
        if name == "RETEST":
            return np.where(o["complete"], o["retest"].astype(float), np.nan)
        if name == "NET_UNITS":
            return o["net_units"]
        if name == "EXCURSION_UNITS":
            return o["mfe_units"] - o["mae_units"]
        raise KeyError(name)


def _scan(f: MarketFrame, atr_flat: np.ndarray, items: list[tuple], pol: K.BreakoutPolicy, cuts: dict[str, Any]
          ) -> EventTable:
    """items: (s, level_name, level, orient, z, opposite_level, unit, prev_range, prev_close, prev_dir)."""
    rows: list[tuple] = []
    conds: list[dict[str, str]] = []
    outs: dict[int, list[dict[str, Any]]] = {h: [] for h in K.HORIZON_BARS}
    B = f.B
    for s, lname, L, o, z, opp, u, R, pclose, pdir in items:
        if not (u > 0) or not np.isfinite(L):
            continue
        oo, hh, ll, cc = f.o[s], f.h[s], f.l[s], f.c[s]
        events = K.scan_crossings(oo, hh, ll, cc, L, o, u, pol)
        if not events:
            continue
        atr_s = atr_flat[s * B:(s + 1) * B]
        for ev in events:
            b = ev.bar
            lag_i = s * B + b - K.VOL_TREND_LAG
            atr_lag = float(atr_flat[lag_i]) if lag_i >= 0 else None
            fam = K.family_of(lname, ev.kind)
            rows.append((s, b, fam, ev.kind, o, ev.k, ev.confirm, L, u, R, ev.close, z))
            conds.append(K.event_conditions(o=oo, h=hh, l=ll, c=cc, b=b, orient=o, kind=ev.kind, k=ev.k,
                                            confirm=ev.confirm, level=L, opposite_level=opp, unit=u,
                                            prev_close=pclose, prev_dir=pdir, prev_range=R, atr=atr_s,
                                            atr_lag=atr_lag, cuts=cuts))
            for h in K.HORIZON_BARS:
                outs[h].append(K.measure_path(hh, ll, cc, b, h, L, o, ev.kind, u, R, B, pol))
    n = len(rows)
    cols = list(zip(*rows)) if rows else [()] * 12
    arr = lambda i, dt: np.asarray(cols[i], dtype=dt) if n else np.zeros(0, dtype=dt)  # noqa: E731
    cond = {name: np.asarray([c[name] for c in conds], dtype=object) for name in K.CONDITION_NAMES}
    et = EventTable(arr(0, int), arr(1, int), arr(2, object), arr(3, object), arr(4, int), arr(5, int), arr(6, object),
                    arr(7, float), arr(8, float), arr(9, float), arr(10, float), arr(11, float), cond)
    for h in K.HORIZON_BARS:
        lst = outs[h]
        d: dict[str, np.ndarray] = {"complete": np.asarray([r["complete"] for r in lst], dtype=bool),
                                    "reason": np.asarray([r["reason"] for r in lst], dtype=object),
                                    "outcome": np.asarray([r.get("outcome", "INCOMPLETE") for r in lst], dtype=object)}
        for name in OUT_NUM:
            d[name] = np.asarray([np.nan if r.get(name) is None else r[name] for r in lst], dtype=float)
        for name in OUT_BOOL:
            d[name] = np.asarray([bool(r.get(name, False)) for r in lst], dtype=bool)
        et.out[h] = d
    order = np.lexsort((et.b, et.s))
    return et.select(order)


def _pol(p: dict[str, Any] | None = None) -> K.BreakoutPolicy:
    return K.BreakoutPolicy.from_params(p or {})


def real_events(f: MarketFrame, ctx: Context, pol: K.BreakoutPolicy | None = None) -> EventTable:
    pol = pol or K.BreakoutPolicy()
    key = ("m35_real", _fh(f), pol.key(), ctx.discovery_end)
    if key in ctx.cache:
        return ctx.cache[key]
    ls = LV.level_set(f, ctx)
    u = ls.unit("ATR")
    pclose = f.prev(f.s_close)
    items = []
    for s in np.nonzero(ls.eligible)[0].tolist():
        op = f.o[s, 0]
        items.append((s, "PDH", ls.pdh[s], 1, (ls.pdh[s] - op) / u[s], ls.pdl[s], u[s], ls.prev_range[s], pclose[s],
                      int(ls.prev_dir[s])))
        items.append((s, "PDL", ls.pdl[s], -1, (op - ls.pdl[s]) / u[s], ls.pdh[s], u[s], ls.prev_range[s], pclose[s],
                      int(ls.prev_dir[s])))
    et = _scan(f, f.atr.ravel(), items, pol, compute_cuts(f, ctx))
    ctx.cache[key] = et
    return et


def placebo_events(f: MarketFrame, ctx: Context, pol: K.BreakoutPolicy | None = None) -> EventTable:
    """Placebo levels at open +/- z*u (z in PLACEBO_Z) on DISCOVERY eligible sessions only."""
    pol = pol or K.BreakoutPolicy()
    key = ("m35_placebo", _fh(f), pol.key(), ctx.discovery_end)
    if key in ctx.cache:
        return ctx.cache[key]
    ls = LV.level_set(f, ctx)
    u = ls.unit("ATR")
    pclose = f.prev(f.s_close)
    items = []
    for s in np.nonzero(ls.eligible[:ctx.discovery_end])[0].tolist():
        op = f.o[s, 0]
        R = ls.prev_range[s]
        for z in LV.PLACEBO_Z:
            for o, name in ((1, "PDH"), (-1, "PDL")):
                L = op + o * z * u[s]
                items.append((s, name, L, o, z, L - o * R, u[s], R, pclose[s], int(ls.prev_dir[s])))
    et = _scan(f, f.atr.ravel(), items, pol, compute_cuts(f, ctx))
    ctx.cache[key] = et
    return et


_LUT: dict[str, dict[str, int]] = {}


def _encode(name: str, values: np.ndarray) -> np.ndarray:
    lut = _LUT.setdefault(name, {})
    return np.asarray([lut.setdefault(str(v), len(lut)) for v in values.tolist()], dtype=int)


def baseline_keys(et: EventTable) -> np.ndarray:
    cols = [et.orient, LV.zbin(np.maximum(et.z, 0.0))]
    cols += [_encode(n, et.cond[n]) for n in BASELINE_KEYS]
    return np.column_stack(cols) if len(et) else np.zeros((0, 2 + len(BASELINE_KEYS)), dtype=int)


def placebo_expected(f: MarketFrame, ctx: Context, et: EventTable, metric: str, h: int,
                     pol: K.BreakoutPolicy | None = None) -> np.ndarray:
    """Placebo expectation of a metric for each event (same kind), from DISCOVERY placebo cells."""
    pol = pol or K.BreakoutPolicy()
    out = np.full(len(et), np.nan)
    pe = placebo_events(f, ctx, pol)
    for kind in set(et.kind.tolist()):
        key = ("m35_base", _fh(f), pol.key(), ctx.discovery_end, kind, metric, h)
        if key not in ctx.cache:
            sub = pe.select(pe.kind == kind)
            y = sub.metric(metric, h)
            ok = np.isfinite(y)
            ctx.cache[key] = LV._Cells.fit(baseline_keys(sub)[ok], y[ok])
        m = et.kind == kind
        if m.any():
            out[m] = ctx.cache[key].predict(baseline_keys(et.select(m)))
    return out


def residuals(f: MarketFrame, ctx: Context, family: str | tuple[str, ...], metric: str, h: int,
              pol: K.BreakoutPolicy | None = None, where: dict[str, str] | None = None) -> dict[str, np.ndarray]:
    fams = (family,) if isinstance(family, str) else tuple(family)
    et = real_events(f, ctx, pol)
    m = np.isin(et.family, fams)
    for name, val in (where or {}).items():
        m &= et.cond[name] == val
    sub = et.select(m)
    y = sub.metric(metric, h)
    exp = placebo_expected(f, ctx, sub, metric, h, pol)
    ok = np.isfinite(y) & np.isfinite(exp)
    return {"s": sub.s[ok], "b": sub.b[ok], "y": y[ok], "expected": exp[ok], "resid": (y - exp)[ok],
            "family": sub.family[ok], "orient": sub.orient[ok]}


# ---------------------------------------------------------------------- builders


def _extra(r: dict[str, np.ndarray]) -> dict[str, Any]:
    return {"mean_observed": float(r["y"].mean()) if len(r["y"]) else None,
            "mean_placebo_expected": float(r["expected"].mean()) if len(r["y"]) else None}


@builder("m35_vs_placebo")
def b_vs_placebo(f, ctx, p):
    r = residuals(f, ctx, p["family"], p["metric"], int(p["horizon"]), _pol(p), p.get("where"))
    return RelationDef(y=r["resid"], session=r["s"], se=SE_CLUSTER, unit="event", mu0=0.0, extra=_extra(r))


@builder("m35_symmetry")
def b_symmetry(f, ctx, p):
    kind = p["kind"]
    a = residuals(f, ctx, K.family_of("PDH", kind), p["metric"], int(p["horizon"]), _pol(p))
    c = residuals(f, ctx, K.family_of("PDL", kind), p["metric"], int(p["horizon"]), _pol(p))
    y = np.concatenate([a["resid"], c["resid"]])
    x = np.concatenate([np.ones(len(a["s"])), np.zeros(len(c["s"]))])
    s = np.concatenate([a["s"], c["s"]])
    order = np.argsort(s, kind="stable")
    return RelationDef(y=y[order], x=x[order], session=s[order], se=SE_CLUSTER, unit="event")


@builder("m35_event")
def b_event(f, ctx, p):
    pol = _pol(p)
    et = real_events(f, ctx, pol)
    m = et.family == p["family"]
    for name, val in (p.get("where") or {}).items():
        m &= et.cond[name] == val
    sub = et.select(m)
    mask = np.zeros((f.S, f.B), dtype=bool)
    direction = np.zeros((f.S, f.B), dtype=int)
    q = sub.orient * np.asarray([K.favourable(k) for k in sub.kind.tolist()], dtype=int)
    mask[sub.s, sub.b] = True
    direction[sub.s, sub.b] = q
    return EventDef(mask, direction, ExitSpec("TIME", int(p["horizon"])), note=p["family"])


# ---------------------------------------------------------------------- hypothesis library


POLICY_SENS = ({"close_units": 0.15}, {"close_units": 0.50}, {"pen_units": 0.10}, {"reset_units": 0.50})


def _hlabel(h: int) -> str:
    return K.HORIZON_LABELS[h]


def _placebo_spec(hid: str, domain: str, family: str, metric: str, h: int, where: dict[str, str] | None = None,
                  title: str | None = None, motivation: str = "") -> HypothesisSpec:
    params: dict[str, Any] = {"family": family, "metric": metric, "horizon": h}
    if where:
        params["where"] = dict(where)
    ctx_txt = (" given " + ", ".join(f"{k}={v}" for k, v in where.items())) if where else ""
    t = title or f"{FAMILY_TEXT[family]}{ctx_txt}: {_hlabel(h)} {METRIC_TEXT[metric].split(' (')[0]} versus placebo"
    sp = _rel(hid, domain, t, "m35_vs_placebo", params,
              motivation or "M3.5 Workstream B: does price behave differently after crossing the previous-session "
              "level than after crossing an arbitrary level at the same distance, time, volatility and speed?", "",
              f"{METRIC_TEXT[metric]} minus the placebo-level expectation (discovery placebo cells: side, distance "
              "bin, segment, volatility regime, approach speed, first/repeated crossing, previous-range class)",
              mean_mu0="0", sensitivity=POLICY_SENS)
    return sp


def prespecified_m35() -> list[HypothesisSpec]:
    specs: list[HypothesisSpec] = []
    prefix = {K.KIND_CROSS: "PX", K.KIND_CLOSE: "PK", K.KIND_FAILED: "PF"}
    counters: dict[str, int] = {}

    def nid(p: str) -> str:
        counters[p] = counters.get(p, 0) + 1
        return f"{p}{counters[p]:02d}"

    for fam, (_lv, _o, kind) in K.FAMILIES.items():
        for h in K.HORIZON_BARS:
            for metric in METRICS:
                specs.append(_placebo_spec(nid(prefix[kind]), "P", fam, metric, h))
    for kind in (K.KIND_CROSS, K.KIND_CLOSE, K.KIND_FAILED):
        for metric in ("CONTINUATION", "NET_UNITS"):
            for h in K.HORIZON_BARS:
                kt = {K.KIND_CROSS: "crossing", K.KIND_CLOSE: "close-confirmed breakout",
                      K.KIND_FAILED: "failed breakout"}[kind]
                sp = _rel(nid("PS"), "P", f"PDH versus PDL {kt}: placebo-adjusted {_hlabel(h)} "
                          f"{METRIC_TEXT[metric].split(' (')[0]}", "m35_symmetry",
                          {"kind": kind, "metric": metric, "horizon": h},
                          "M3.5 Workstream B: is the PDH behaviour different from the PDL behaviour?",
                          "level is PDH (1) or PDL (0)", "placebo-adjusted " + METRIC_TEXT[metric],
                          sensitivity=POLICY_SENS)
                specs.append(sp)
    for fam, (_lv, _o, kind) in K.FAMILIES.items():
        for h in K.HORIZON_BARS:
            prior = "reversal back inside the previous range" if kind == K.KIND_FAILED else "continuation"
            specs.append(_ev(nid("PT"), "P", f"{FAMILY_TEXT[fam]}: {_hlabel(h)} favourable return after costs",
                             "m35_event", {"family": fam, "horizon": h},
                             "M3.5: is the post-event move large enough to matter after the approved costs?", prior,
                             sensitivity=({"close_units": 0.15}, {"close_units": 0.50}, {"pen_units": 0.10}),
                             variables=("event at bar close", f"{_hlabel(h)} forward return")))
    for fam, where, text in PRESPECIFIED_SCENARIOS:
        for metric in ("CONTINUATION", "NET_UNITS"):
            specs.append(_placebo_spec(nid("Q"), "Q", fam, metric, 12, where,
                                       title=f"{text}: 60m {METRIC_TEXT[metric].split(' (')[0]} versus placebo",
                                       motivation="M3.5 Workstream C (pre-specified in the brief): does this scenario "
                                                  "change post-crossing behaviour beyond matched placebo levels?"))
    return specs


PRESPECIFIED_SCENARIOS: tuple[tuple[str, dict[str, str], str], ...] = (
    ("PDH_UPWARD_CROSS", {"PREV_RANGE": "NARROW"}, "PDH crossed after a narrow previous session"),
    ("PDH_UPWARD_CROSS", {"VOL_REGIME": "HIGH"}, "PDH crossed during high volatility"),
    ("PDH_UPWARD_CROSS", {"OPEN_POSITION": "INSIDE"}, "PDH crossed after opening below PDH"),
    ("PDH_UPWARD_CROSS", {"COMPRESSION": "YES"}, "PDH crossed after compression"),
    ("PDH_UPWARD_CROSS", {"EARLY_RANGE": "WIDE"}, "PDH crossed after a wide first 30 minutes"),
    ("PDL_DOWNWARD_CROSS", {"GAP": "AGAINST"}, "PDL crossed after an upward gap"),
    ("PDL_DOWNWARD_CROSS", {"VOL_TREND": "EXPANDING"}, "PDL crossed during volatility expansion"),
    ("PDH_FAILED_BREAKOUT", {"CROSSING_NUMBER": "REPEATED"}, "Failed PDH breakout after repeated tests"),
)


# ---------------------------------------------------------------------- scenario screen (S9)


@dataclass(frozen=True)
class ScenarioScanConfig:
    min_z: float = 3.5
    min_n: int = 60
    pair_lift: float = 1.25
    top_k: int = 10
    horizon: int = 12
    metrics: tuple[str, ...] = ("CONTINUATION", "NET_UNITS")
    keep_log_abs_z: float = 2.0


S9_BASES = tuple(K.FAMILIES)
S9_EXCLUDED = ("CONFIRMATION",)


def scan_scenarios(f: MarketFrame, abnormal: tuple[str, ...], cfg: ScenarioScanConfig = ScenarioScanConfig()
                   ) -> tuple[list[HypothesisSpec], list[dict[str, Any]], dict[str, Any]]:
    """Every family x metric x (single condition value | pair of values) on DISCOVERY data only."""
    ctx = Context(discovery_end=f.S)
    ctx.cache["abnormal_dates"] = tuple(abnormal)
    cands = []
    counts = {"tested": 0, "below_n": 0}
    for fam in S9_BASES:
        for metric in cfg.metrics:
            et = real_events(f, ctx)
            sub = et.select(et.family == fam)
            y_all = sub.metric(metric, cfg.horizon)
            exp = placebo_expected(f, ctx, sub, metric, cfg.horizon)
            ok = np.isfinite(y_all) & np.isfinite(exp)
            resid = (y_all - exp)[ok]
            sess = sub.s[ok]
            conds = {n: a[ok] for n, a in sub.cond.items() if n not in S9_EXCLUDED}
            base = mean_test(resid, clusters=sess)
            singles: dict[tuple[str, str], dict[str, Any]] = {}
            values = [(n, v) for n, a in conds.items() for v in sorted(set(a.tolist())) if v != "UNAVAILABLE"]
            masks = {nv: conds[nv[0]] == nv[1] for nv in values}
            for nv in values:
                m = masks[nv]
                counts["tested"] += 1
                if m.sum() < cfg.min_n:
                    counts["below_n"] += 1
                    continue
                st = mean_test(resid[m], clusters=sess[m])
                singles[nv] = st
                cands.append({"scanner": "S9", "key": f"{fam}|{metric}|{nv[0]}={nv[1]}|H{cfg.horizon}",
                              "n": st["n"], "mean": st["mean"], "z": st["z"], "pair": False,
                              "extra": {"base_n": base["n"], "base_mean": base["mean"], "base_z": base["z"]},
                              "_p": {"family": fam, "metric": metric, "where": {nv[0]: nv[1]}}})
            for a, c in combinations(values, 2):
                if a[0] == c[0]:
                    continue
                counts["tested"] += 1
                m = masks[a] & masks[c]
                if m.sum() < cfg.min_n:
                    counts["below_n"] += 1
                    continue
                st = mean_test(resid[m], clusters=sess[m])
                sa, sc = singles.get(a), singles.get(c)
                lift = None
                if st["mean"] is not None and sa and sc and sa["mean"] and sc["mean"]:
                    lift = abs(st["mean"]) / max(abs(sa["mean"]), abs(sc["mean"]))
                cands.append({"scanner": "S9", "key": f"{fam}|{metric}|{a[0]}={a[1]}&{c[0]}={c[1]}|H{cfg.horizon}",
                              "n": st["n"], "mean": st["mean"], "z": st["z"], "pair": True,
                              "extra": {"base_n": base["n"], "base_mean": base["mean"], "lift": lift},
                              "_p": {"family": fam, "metric": metric, "where": {a[0]: a[1], c[0]: c[1]}}})

    def eligible(c):
        if c["z"] is None or c["n"] < cfg.min_n or abs(c["z"]) < cfg.min_z:
            return False
        return (not c["pair"]) or (c["extra"].get("lift") is not None and c["extra"]["lift"] >= cfg.pair_lift)

    ranked = sorted((c for c in cands if eligible(c)), key=lambda c: (-abs(c["z"]), c["key"]))[:cfg.top_k]
    promoted = {c["key"] for c in ranked}
    specs = []
    for i, c in enumerate(ranked, start=1):
        p = c["_p"]
        ctxt = " and ".join(f"{k}={v}" for k, v in p["where"].items())
        sp = _placebo_spec(f"AUTO-S9-{i:02d}", "Q", p["family"], p["metric"], cfg.horizon, p["where"],
                           title=f"{FAMILY_TEXT[p['family']]} given {ctxt}: 60m "
                                 f"{METRIC_TEXT[p['metric']].split(' (')[0]} versus placebo",
                           motivation=f"S9 scenario screen ({counts['tested']} family x metric x scenario cells, "
                                      f"discovery only): placebo-adjusted mean {c['mean']:+.4f} (z={c['z']:.2f}, "
                                      f"n={c['n']}).")
        specs.append(replace(sp, origin=ORIGIN_AUTONOMOUS))
    log = []
    for c in cands:
        if c["key"] not in promoted and (c["z"] is None or abs(c["z"]) < cfg.keep_log_abs_z):
            continue
        reason = ("promoted" if c["key"] in promoted else "below |z| / n / lift screen" if not eligible(c)
                  else "eligible but outside top-k")
        log.append({k: v for k, v in c.items() if k != "_p"} | {"promoted": c["key"] in promoted, "reason": reason})
    summary = {**counts, "with_min_n": sum(1 for _ in cands), "eligible": sum(1 for c in cands if eligible(c)),
               "promoted": len(ranked), "logged": len(log), "config": cfg.__dict__ | {"metrics": list(cfg.metrics)}}
    return specs, log, summary


# ---------------------------------------------------------------------- descriptive tables


QS = (0.10, 0.25, 0.50, 0.75, 0.90)
FREQ_FIELDS = ("retest", "retest_hold", "crossed_back", "end_beyond_level", "reached_mid", "reached_opposite",
               "reached_ext25", "reached_ext50")
DIST_FIELDS = ("net_pct", "net_units", "net_points", "mfe_pct", "mae_pct", "mfe_units", "mae_units", "mfe_points",
               "mae_points", "max_up_pct", "max_down_pct")
TIME_FIELDS = ("t_mfe_bars", "t_mae_bars", "t_retest_bars", "t_crossed_back_bars")


def wilson(k: float, n: int) -> list[float] | None:
    if n == 0:
        return None
    p, zz = k / n, 1.96
    den = 1 + zz * zz / n
    c = (p + zz * zz / (2 * n)) / den
    hw = zz * np.sqrt(p * (1 - p) / n + zz * zz / (4 * n * n)) / den
    return [float(c - hw), float(c + hw)]


def _freq(x: np.ndarray) -> dict[str, Any]:
    n = len(x)
    k = float(np.sum(x))
    return {"p": k / n if n else None, "k": int(k), "ci95": wilson(k, n)}


def cell_stats(et: EventTable, m: np.ndarray, h: int, expected: dict[str, np.ndarray] | None = None,
               cost_pct: float | None = None) -> dict[str, Any]:
    o = et.out[h]
    comp = m & o["complete"]
    n = int(comp.sum())
    row: dict[str, Any] = {"n": n, "n_incomplete": int((m & ~o["complete"]).sum()),
                           "sessions": int(len(set(et.s[comp].tolist())))}
    if n == 0:
        return row
    cls = o["outcome"][comp]
    row["outcome"] = {c: _freq(cls == c) for c in K.OUTCOME_CLASSES}
    row["flags"] = {fl: _freq(o[fl][comp]) for fl in FREQ_FIELDS}
    row["dist"] = {}
    for fl in DIST_FIELDS:
        v = o[fl][comp]
        v = v[np.isfinite(v)]
        row["dist"][fl] = ({"mean": float(v.mean()), **{f"q{int(q * 100)}": float(np.quantile(v, q)) for q in QS}}
                           if len(v) else None)
    row["times_median_bars"] = {}
    for fl in TIME_FIELDS:
        v = o[fl][comp]
        v = v[np.isfinite(v)]
        row["times_median_bars"][fl] = float(np.median(v)) if len(v) else None
    if expected:
        row["placebo_expected"] = {k: (float(np.nanmean(v[comp])) if np.isfinite(v[comp]).any() else None)
                                   for k, v in expected.items()}
    if cost_pct is not None:
        g = o["net_pct"][comp]
        row["gross_mean_pct"] = float(np.mean(g))
        row["net_mean_pct_after_round_trip_cost"] = float(np.mean(g) - cost_pct)
    return row


def _period_masks(periods: Periods, s: np.ndarray) -> dict[str, np.ndarray]:
    pc = periods.code(s)
    return {"ALL": np.ones(len(s), dtype=bool), "DISCOVERY": pc == 0, "CONFIRMATION": pc == 1, "HOLDOUT": pc == 2,
            "PRE_HOLDOUT": pc < 2}


def _expected_all(f, ctx, et: EventTable, h: int) -> dict[str, np.ndarray]:
    return {mt: placebo_expected(f, ctx, et, mt, h) for mt in ("CONTINUATION", "REVERSAL", "RETEST", "NET_UNITS")}


def conditional_tables(f: MarketFrame, ctx: Context, periods: Periods, cost_pct: float) -> dict[str, Any]:
    """Per family x horizon: ALL / period cells and every single condition value (ALL periods)."""
    et = real_events(f, ctx)
    out: dict[str, Any] = {}
    for fam in K.FAMILIES:
        sub = et.select(et.family == fam)
        fam_out: dict[str, Any] = {}
        for h in K.HORIZON_BARS:
            exp = _expected_all(f, ctx, sub, h)
            pm = _period_masks(periods, sub.s)
            cells = {f"PERIOD={p}": cell_stats(sub, m, h, exp, cost_pct) for p, m in pm.items()}
            for name in K.CONDITION_NAMES:
                for v in sorted(set(sub.cond[name].tolist())):
                    cells[f"{name}={v}"] = cell_stats(sub, sub.cond[name] == v, h, exp, cost_pct)
            fam_out[str(h)] = cells
        out[fam] = fam_out
    return out


def counts_table(f: MarketFrame, ctx: Context, periods: Periods) -> dict[str, Any]:
    et = real_events(f, ctx)
    ls = LV.level_set(f, ctx)
    out: dict[str, Any] = {"eligible_sessions": int(ls.eligible.sum()), "families": {}}
    for fam in K.FAMILIES:
        m = et.family == fam
        pm = _period_masks(periods, et.s[m])
        years = f.year[et.s[m]]
        row = {"events": {p: int(x.sum()) for p, x in pm.items()},
               "sessions_with_event": int(len(set(et.s[m].tolist()))),
               "by_year": {int(y): int((years == y).sum()) for y in sorted(set(years.tolist()))},
               "confirmation": {str(k): int(c) for k, c in zip(*np.unique(et.confirm[m].astype(str),
                                                                            return_counts=True))},
               "crossing_number": {str(k): int(c) for k, c in zip(*np.unique(et.cond["CROSSING_NUMBER"][m].astype(str),
                                                                               return_counts=True))},
               "incomplete_by_horizon": {str(h): int((m & ~et.out[h]["complete"]).sum()) for h in K.HORIZON_BARS}}
        out["families"][fam] = row
    pe = placebo_events(f, ctx)
    out["placebo_events"] = {fam: int((pe.family == fam).sum()) for fam in K.FAMILIES}
    return out


def placebo_comparison(f: MarketFrame, ctx: Context, periods: Periods) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for fam in K.FAMILIES:
        row = {}
        for h in K.HORIZON_BARS:
            cell = {}
            for mt in METRICS:
                r = residuals(f, ctx, fam, mt, h)
                pm = _period_masks(periods, r["s"])
                cell[mt] = {p: {"n": int(x.sum()), "observed": float(r["y"][x].mean()) if x.any() else None,
                                "placebo_expected": float(r["expected"][x].mean()) if x.any() else None,
                                "difference": float(r["resid"][x].mean()) if x.any() else None}
                            for p, x in pm.items() if p != "PRE_HOLDOUT"}
            row[str(h)] = cell
        out[fam] = row
    return out


def symmetry_table(f: MarketFrame, ctx: Context, periods: Periods) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for kind in (K.KIND_CROSS, K.KIND_CLOSE, K.KIND_FAILED):
        row = {}
        for h in K.HORIZON_BARS:
            cell = {}
            for mt in METRICS:
                a = residuals(f, ctx, K.family_of("PDH", kind), mt, h)
                c = residuals(f, ctx, K.family_of("PDL", kind), mt, h)
                cell[mt] = {"PDH": {"n": int(len(a["y"])), "observed": float(a["y"].mean()) if len(a["y"]) else None,
                                    "placebo_adjusted": float(a["resid"].mean()) if len(a["y"]) else None},
                            "PDL": {"n": int(len(c["y"])), "observed": float(c["y"].mean()) if len(c["y"]) else None,
                                    "placebo_adjusted": float(c["resid"].mean()) if len(c["y"]) else None}}
            row[str(h)] = cell
        out[kind] = row
    return out


def stability_table(f: MarketFrame, ctx: Context) -> dict[str, Any]:
    """Placebo-adjusted 60-minute continuation and net move by year and by volatility regime."""
    out: dict[str, Any] = {}
    for fam in K.FAMILIES:
        row: dict[str, Any] = {}
        for mt in ("CONTINUATION", "NET_UNITS"):
            r = residuals(f, ctx, fam, mt, 12)
            yr = f.year[r["s"]]
            vr = f.vol_regime[r["s"]]
            row[mt] = {"by_year": {int(y): {"n": int((yr == y).sum()), "difference": float(r["resid"][yr == y].mean())}
                                   for y in sorted(set(yr.tolist()))},
                       "by_session_vol_regime": {str(v): {"n": int((vr == v).sum()),
                                                          "difference": float(r["resid"][vr == v].mean())}
                                                 for v in sorted(set(vr.astype(str).tolist()))}}
        out[fam] = row
    return out


def calibration_table(f: MarketFrame, ctx: Context, periods: Periods) -> dict[str, Any]:
    """Pre-holdout historical frequencies used as forecasts for holdout events (no refitting)."""
    et = real_events(f, ctx)
    out: dict[str, Any] = {}
    pc = periods.code(et.s)
    for fam in K.FAMILIES:
        row = {}
        for h in K.HORIZON_BARS:
            cell = {}
            o = et.out[h]
            base = (et.family == fam) & o["complete"]
            pre, hold = base & (pc < 2), base & (pc == 2)
            for name, y in (("CONTINUATION", o["outcome"] == "CONTINUATION"), ("REVERSAL", o["outcome"] == "REVERSAL"),
                            ("RETEST", o["retest"]), ("CROSSED_BACK", o["crossed_back"])):
                n_pre, n_hold = int(pre.sum()), int(hold.sum())
                if n_pre == 0 or n_hold == 0:
                    cell[name] = {"n_pre_holdout": n_pre, "n_holdout": n_hold, "status": "INSUFFICIENT_DATA"}
                    continue
                p_pre = float(y[pre].mean())
                yh = y[hold].astype(float)
                ci = wilson(yh.sum(), n_hold)
                brier = float(np.mean((p_pre - yh) ** 2))
                brier_oracle = float(np.mean((yh.mean() - yh) ** 2))
                status = ("LOW_SAMPLE" if n_hold < 30 else "CONSISTENT" if ci[0] <= p_pre <= ci[1] else "INCONSISTENT")
                cell[name] = {"n_pre_holdout": n_pre, "n_holdout": n_hold, "pre_holdout_frequency": p_pre,
                              "holdout_frequency": float(yh.mean()), "holdout_ci95": ci, "brier_pre_holdout_forecast":
                              brier, "brier_holdout_base_rate": brier_oracle, "status": status}
            row[str(h)] = cell
        out[fam] = row
    return {"families": out, "rule": "CONSISTENT when the pre-holdout frequency lies inside the holdout Wilson 95% "
            "interval (holdout n >= 30); frequencies are not presented as calibrated probabilities."}


def breakout_descriptive(f: MarketFrame, ctx: Context, periods: Periods, cost_pct: float) -> dict[str, Any]:
    return {"methodology": describe(), "cuts": compute_cuts(f, ctx), "counts": counts_table(f, ctx, periods),
            "conditional": conditional_tables(f, ctx, periods, cost_pct),
            "placebo_comparison": placebo_comparison(f, ctx, periods), "symmetry": symmetry_table(f, ctx, periods),
            "stability": stability_table(f, ctx), "calibration": calibration_table(f, ctx, periods)}


__all__ = ["BREAKOUTS_VERSION", "EventTable", "METRICS", "METRIC_TEXT", "PRESPECIFIED_SCENARIOS", "ScenarioScanConfig",
           "baseline_keys", "breakout_descriptive", "calibration_table", "cell_stats", "compute_cuts",
           "conditional_tables", "describe", "placebo_events", "placebo_expected", "prespecified_m35", "real_events",
           "residuals", "scan_scenarios", "wilson"]
