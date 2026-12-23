"""Discovery validation (discovery_validation.v1): split, statistics, robustness and status.

Chronological three-way split by session (no shuffling):
  DISCOVERY     first 50% of sessions  - hypotheses are generated and their direction is fixed here
  CONFIRMATION  next 20%               - first out-of-sample check of the fixed hypothesis
  HOLDOUT       final 30%              - decisive test; identical to the M3.2 out-of-sample period
Each hypothesis touches the confirmation and holdout data exactly once, with every parameter and its
direction fixed beforehand. Trades whose exit falls in a later period are purged.

Statistics: events use the mean (cluster-robust z by session) AND the exact sign test, both
one-sided in the hypothesised direction, and the larger p-value is the decision p-value. Relations
use the robust slope/mean z (cluster or Newey-West HAC). Multiple testing: Bonferroni over every
testable hypothesis registered in the run (m); Benjamini-Hochberg q-values are reported only.

Checks for VALIDATED (all applicable must pass; thresholds PROVISIONAL, never changed by the engine):
  discovery_direction, confirmation_direction, holdout_direction, holdout_bonferroni, holdout_retention,
  walk_forward (4 post-discovery folds), subperiod_years, parameter_sensitivity (when variants exist),
  direction_symmetry (two-sided events).
Statuses: INSUFFICIENT_DATA (sample minimums), VALIDATED, REJECTED (wrong holdout direction, or an
adequately sized holdout with nominal p > 0.05), PROMISING (consistent direction and nominal holdout
significance but another check fails), EXPLORATORY (everything else).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from .frame import MarketFrame
from .hypotheses import (
    CLAIM_ECONOMIC,
    KIND_EVENT,
    KIND_UNTESTABLE,
    STATUS_EXPLORATORY,
    STATUS_INSUFFICIENT,
    STATUS_PROMISING,
    STATUS_REJECTED,
    STATUS_VALIDATED,
    HypothesisSpec,
)
from .library import Context, build, variant_params
from .measures import RelationDef, Trades, measure_events, trade_metrics
from .stats import mean_test, one_sided_p, sign_test, slope_test

DISCOVERY_VALIDATION_VERSION = "discovery_validation.v1"
PERIOD_NAMES = ("DISCOVERY", "CONFIRMATION", "HOLDOUT")


@dataclass(frozen=True)
class DiscoveryValidationConfig:
    discovery_fraction: float = 0.5
    confirmation_fraction: float = 0.2
    alpha: float = 0.05
    nominal_alpha: float = 0.05
    min_events: tuple[int, int, int] = (30, 20, 20)
    min_relation_obs: tuple[int, int, int] = (100, 100, 100)
    walk_forward_folds: int = 4
    min_events_per_fold: int = 5
    min_obs_per_fold: int = 30
    min_walk_forward_pass_fraction: float = 0.75
    min_retention: float = 0.5
    min_year_pass_fraction: float = 2 / 3
    min_events_per_year: int = 10
    min_obs_per_year: int = 30
    min_sensitivity_pass_fraction: float = 2 / 3
    adequate_holdout_events: int = 100
    adequate_holdout_obs: int = 300
    parameter_status: str = "PROVISIONAL"

    def validate(self) -> None:
        if not 0.2 <= self.discovery_fraction <= 0.7 or not 0.1 <= self.confirmation_fraction <= 0.4:
            raise ValueError("split fractions out of range")
        if self.discovery_fraction + self.confirmation_fraction >= 0.9:
            raise ValueError("holdout must keep at least 10% of sessions")

    def fingerprint(self) -> str:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()[:16]


@dataclass(frozen=True)
class Periods:
    bounds: tuple[int, int, int, int]

    @classmethod
    def for_sessions(cls, n: int, cfg: DiscoveryValidationConfig) -> "Periods":
        d = int(n * cfg.discovery_fraction)
        c = int(n * (cfg.discovery_fraction + cfg.confirmation_fraction))
        return cls((0, d, c, n))

    @property
    def discovery_end(self) -> int:
        return self.bounds[1]

    def code(self, session: np.ndarray) -> np.ndarray:
        return np.searchsorted(np.asarray(self.bounds[1:3]), np.asarray(session), side="right")

    def describe(self, frame: MarketFrame) -> dict[str, Any]:
        d = frame.dates
        return {name: {"first_session": d[a].isoformat(), "last_session": d[b - 1].isoformat(), "sessions": b - a}
                for name, a, b in zip(PERIOD_NAMES, self.bounds[:-1], self.bounds[1:])}


# ---------------------------------------------------------------------- per-block statistics


def _event_block(t: Trades, metric: np.ndarray) -> dict[str, Any]:
    mt = mean_test(metric, clusters=t.session)
    st = sign_test(metric, 1)
    p_mean = one_sided_p(mt.get("z"), 1)
    p = None if p_mean is None or st["p"] is None else max(p_mean, st["p"])
    return {"n": len(metric), "mean": mt.get("mean"), "z": mt.get("z"), "p_mean": p_mean, "p_sign": st["p"], "p": p,
            "positive": st["positive"], "negative": st["negative"]}


def _rel_test(rel: RelationDef, sel: np.ndarray) -> dict[str, Any]:
    if rel.x is None:
        r = mean_test(rel.y[sel], mu0=rel.mu0, clusters=rel.session[sel], se=rel.se)
        eff = None if r.get("mean") is None else r["mean"] - rel.mu0
        return {"n": r["n"], "effect": eff, "z": r.get("z"), "mean": r.get("mean"), "mu0": rel.mu0}
    r = slope_test(rel.x[sel], rel.y[sel], clusters=rel.session[sel], se=rel.se)
    return {"n": r["n"], "effect": r.get("slope"), "z": r.get("z"), "corr": r.get("corr"),
            "x_mean": r.get("x_mean"), "y_mean": r.get("y_mean")}


def _rel_block(rel: RelationDef, sel: np.ndarray, sign: int) -> dict[str, Any]:
    b = _rel_test(rel, sel)
    b["p"] = one_sided_p(b.get("z"), sign)
    b["oriented_effect"] = None if b.get("effect") is None else b["effect"] * sign
    return b


def _folds(periods: Periods, folds: int) -> list[tuple[int, int]]:
    a, n = periods.bounds[1], periods.bounds[3]
    edges = np.linspace(a, n, folds + 1).astype(int)
    return list(zip(edges[:-1], edges[1:]))


# ---------------------------------------------------------------------- discovery stage


def _purge(t: Trades, frame: MarketFrame, periods: Periods) -> tuple[Trades, int]:
    entry_p = periods.code(t.session)
    exit_p = periods.code(t.exit_i // frame.B)
    keep = entry_p == exit_p
    return t.subset(keep), int((~keep).sum())


def discovery_direction(spec: HypothesisSpec, frame: MarketFrame, ctx: Context, cost_model, periods: Periods
                        ) -> tuple[int, dict[str, Any]]:
    """Fix the hypothesis direction from DISCOVERY sessions only (or keep a declared fixed sign)."""
    d_end = periods.discovery_end
    if spec.kind == KIND_EVENT:
        ev = build(spec.builder, frame, ctx, spec.params)
        sign0 = spec.fixed_sign or 1
        t = measure_events(frame, ev, sign0, cost_model, session_range=(0, d_end))
        t, purged = _purge(t, frame, periods)
        oriented = t.oriented
        blk = _event_block(t, oriented if not spec.fixed_sign else t.gross)
        if spec.fixed_sign:
            sign, source = spec.fixed_sign, "PRE_DECLARED"
        else:
            sign = 1 if (blk["mean"] or 0) >= 0 else -1
            source = "DISCOVERY_PERIOD"
        stats = {"n": len(t), "candidates": t.candidates, "purged": purged,
                 "mean_oriented_gross_pct": float(oriented.mean()) if len(t) else None, "z_oriented": blk["z"],
                 "mean_net_pct_tested_direction": float(t.net.mean()) if len(t) and spec.fixed_sign else None}
        return sign, stats
    rel = build(spec.builder, frame, ctx, spec.params)
    sel = rel.session < d_end
    b = _rel_test(rel, sel)
    sign = 1 if (b.get("effect") or 0) >= 0 else -1
    return (spec.fixed_sign or sign), {**b, "direction_source": "DISCOVERY_PERIOD"}


# ---------------------------------------------------------------------- full evaluation (raw, pre-decision)


def _event_eval(spec, frame, ctx, cost_model, periods, cfg) -> dict[str, Any]:
    sign = spec.expected_sign
    ev = build(spec.builder, frame, ctx, spec.params)
    t_all = measure_events(frame, ev, sign, cost_model)
    t, purged = _purge(t_all, frame, periods)
    primary = t.net if spec.claim == CLAIM_ECONOMIC else t.gross
    pcode = periods.code(t.session)
    blocks = {}
    for k, name in enumerate(PERIOD_NAMES):
        m = pcode == k
        sub = t.subset(m)
        blk = _event_block(sub, primary[m])
        blk.update({"gross_mean": float(sub.gross.mean()) if len(sub) else None,
                    "net_mean": float(sub.net.mean()) if len(sub) else None,
                    "net_sign_p": sign_test(sub.net, 1)["p"],
                    "mfe_median": float(np.median(sub.mfe)) if len(sub) else None,
                    "mae_median": float(np.median(sub.mae)) if len(sub) else None,
                    "economics": trade_metrics(sub.net, sub.session, periods.bounds[k + 1] - periods.bounds[k])})
        blocks[name] = blk
    wf = []
    for i, (a, b) in enumerate(_folds(periods, cfg.walk_forward_folds), start=1):
        m = (t.session >= a) & (t.session < b)
        vals = primary[m]
        ok = len(vals) >= cfg.min_events_per_fold
        wf.append({"fold": i, "first_session": frame.dates[a].isoformat(), "last_session": frame.dates[b - 1].isoformat(),
                   "n": int(len(vals)), "mean": float(vals.mean()) if len(vals) else None, "evaluable": ok,
                   "passed": bool(ok and vals.mean() > 0)})
    years = {}
    yr = frame.year[t.session] if len(t) else np.array([], dtype=int)
    for y in sorted(set(frame.year.tolist())):
        vals = primary[yr == y]
        years[int(y)] = {"n": int(len(vals)), "mean": float(vals.mean()) if len(vals) else None,
                         "evaluable": len(vals) >= cfg.min_events_per_year,
                         "passed": bool(len(vals) >= cfg.min_events_per_year and vals.mean() > 0)}
    hold = pcode == 2
    sym = {}
    for nat, label in ((1, "natural_up"), (-1, "natural_down")):
        m = hold & (t.natural == nat)
        if m.any():
            mt = mean_test(primary[m], clusters=t.session[m])
            sym[label] = {"n": int(m.sum()), "mean": mt.get("mean"), "z": mt.get("z")}
    regimes = {}
    vr = frame.vol_regime[t.session] if len(t) else np.array([])
    for r in ("LOW", "MID", "HIGH"):
        m = hold & (vr == r)
        regimes[r] = {"n": int(m.sum()), "mean": float(primary[m].mean()) if m.any() else None}
    segs = frame.segments()[(t.entry_i - 1) % frame.B] if len(t) else np.array([])
    tod = {}
    for sname in dict.fromkeys(frame.segments().tolist()):
        m = hold & (segs == sname)
        tod[sname] = {"n": int(m.sum()), "mean": float(primary[m].mean()) if m.any() else None}
    sens = []
    for vp in variant_params(spec):
        vt, _ = _purge(measure_events(frame, build(spec.builder, frame, ctx, vp), sign, cost_model), frame, periods)
        vprim = vt.net if spec.claim == CLAIM_ECONOMIC else vt.gross
        vh = periods.code(vt.session) == 2
        sens.append({"params": {k: v for k, v in vp.items() if spec.params.get(k) != v}, "holdout_n": int(vh.sum()),
                     "holdout_mean": float(vprim[vh].mean()) if vh.any() else None,
                     "passed": bool(vh.sum() >= cfg.min_events[2] and vprim[vh].mean() > 0)})
    reasons = {}
    for r in t.reason.tolist():
        reasons[r] = reasons.get(r, 0) + 1
    return {"blocks": blocks, "walk_forward": wf, "years": years, "symmetry": sym, "regimes_holdout": regimes,
            "tod_holdout": tod, "sensitivity": sens, "purged": purged, "excluded": dict(t_all.excluded),
            "candidates": t_all.candidates, "exit_reasons": reasons,
            "metric": "net_return_pct" if spec.claim == CLAIM_ECONOMIC else "gross_return_pct",
            "two_sided": bool((t.natural > 0).any() and (t.natural < 0).any()),
            "_trades": t}


def _relation_eval(spec, frame, ctx, periods, cfg) -> dict[str, Any]:
    sign = spec.expected_sign
    rel = build(spec.builder, frame, ctx, spec.params)
    pcode = periods.code(rel.session)
    blocks = {name: _rel_block(rel, pcode == k, sign) for k, name in enumerate(PERIOD_NAMES)}
    wf = []
    for i, (a, b) in enumerate(_folds(periods, cfg.walk_forward_folds), start=1):
        sel = (rel.session >= a) & (rel.session < b)
        blk = _rel_block(rel, sel, sign)
        ok = blk["n"] >= cfg.min_obs_per_fold and blk.get("oriented_effect") is not None
        wf.append({"fold": i, "first_session": frame.dates[a].isoformat(), "last_session": frame.dates[b - 1].isoformat(),
                   "n": blk["n"], "effect": blk.get("effect"), "evaluable": ok,
                   "passed": bool(ok and blk["oriented_effect"] > 0)})
    years = {}
    yr = frame.year[rel.session]
    for y in sorted(set(frame.year.tolist())):
        blk = _rel_block(rel, yr == y, sign)
        ok = blk["n"] >= cfg.min_obs_per_year and blk.get("oriented_effect") is not None
        years[int(y)] = {"n": blk["n"], "effect": blk.get("effect"), "evaluable": ok,
                         "passed": bool(ok and blk["oriented_effect"] > 0)}
    regimes = {}
    vr = frame.vol_regime[rel.session]
    for r in ("LOW", "MID", "HIGH"):
        blk = _rel_block(rel, (pcode == 2) & (vr == r), sign)
        regimes[r] = {"n": blk["n"], "effect": blk.get("effect")}
    sens = []
    for vp in variant_params(spec):
        vrel = build(spec.builder, frame, ctx, vp)
        blk = _rel_block(vrel, periods.code(vrel.session) == 2, sign)
        sens.append({"params": {k: v for k, v in vp.items() if spec.params.get(k) != v}, "holdout_n": blk["n"],
                     "holdout_effect": blk.get("effect"),
                     "passed": bool(blk["n"] >= cfg.min_relation_obs[2] and (blk.get("oriented_effect") or 0) > 0)})
    return {"blocks": blocks, "walk_forward": wf, "years": years, "regimes_holdout": regimes, "sensitivity": sens,
            "unit": rel.unit, "se_method": rel.se, "mode": "MEAN" if rel.x is None else "SLOPE", "mu0": rel.mu0,
            "extra": {k: v for k, v in rel.extra.items()}}


def evaluate_raw(spec: HypothesisSpec, frame: MarketFrame, ctx: Context, cost_model, periods: Periods,
                 cfg: DiscoveryValidationConfig) -> dict[str, Any]:
    if spec.kind == KIND_UNTESTABLE:
        return {"untestable": spec.untestable_reason}
    if spec.kind == KIND_EVENT:
        return _event_eval(spec, frame, ctx, cost_model, periods, cfg)
    return _relation_eval(spec, frame, ctx, periods, cfg)


# ---------------------------------------------------------------------- decision


def _effect(spec: HypothesisSpec, blk: dict[str, Any]) -> float | None:
    return blk.get("mean") if spec.kind == KIND_EVENT else blk.get("oriented_effect")


def decide(spec: HypothesisSpec, raw: dict[str, Any], cfg: DiscoveryValidationConfig, m: int) -> dict[str, Any]:
    adj = cfg.alpha / max(1, m)
    if spec.kind == KIND_UNTESTABLE:
        return {"status": STATUS_INSUFFICIENT, "reasons": [raw["untestable"]], "checks": [], "adjusted_alpha": adj}
    b = raw["blocks"]
    mins = cfg.min_events if spec.kind == KIND_EVENT else cfg.min_relation_obs
    pending = [f"{name.lower()} n={b[name]['n']} < {mins[k]} (PROVISIONAL minimum)"
               for k, name in enumerate(PERIOD_NAMES) if b[name]["n"] < mins[k]]
    evaluable = [f for f in raw["walk_forward"] if f["evaluable"]]
    if len(evaluable) < 2:
        pending.append(f"only {len(evaluable)} evaluable walk-forward folds")
    if pending:
        return {"status": STATUS_INSUFFICIENT, "reasons": pending, "checks": [], "adjusted_alpha": adj}
    e = {name: _effect(spec, b[name]) for name in PERIOD_NAMES}
    hp = b["HOLDOUT"]["p"]
    checks = [
        ("discovery_direction", e["DISCOVERY"] is not None and e["DISCOVERY"] > 0, f"discovery effect {e['DISCOVERY']}"),
        ("confirmation_direction", e["CONFIRMATION"] is not None and e["CONFIRMATION"] > 0,
         f"confirmation effect {e['CONFIRMATION']}"),
        ("holdout_direction", e["HOLDOUT"] is not None and e["HOLDOUT"] > 0, f"holdout effect {e['HOLDOUT']}"),
        ("holdout_bonferroni", hp is not None and hp <= adj, f"holdout p={hp} vs alpha/m={adj:.3g} (m={m})"),
    ]
    if e["DISCOVERY"] and e["DISCOVERY"] > 0 and e["HOLDOUT"] is not None:
        ret = e["HOLDOUT"] / e["DISCOVERY"]
        checks.append(("holdout_retention", ret >= cfg.min_retention,
                       f"holdout/discovery effect {ret:.3f} vs minimum {cfg.min_retention}"))
    else:
        checks.append(("holdout_retention", False, "discovery effect not in the hypothesised direction"))
    frac = sum(f["passed"] for f in evaluable) / len(evaluable)
    checks.append(("walk_forward", frac >= cfg.min_walk_forward_pass_fraction,
                   f"{sum(f['passed'] for f in evaluable)}/{len(evaluable)} post-discovery folds hold the direction"))
    ye = [y for y in raw["years"].values() if y["evaluable"]]
    if ye:
        yf = sum(y["passed"] for y in ye) / len(ye)
        checks.append(("subperiod_years", yf >= cfg.min_year_pass_fraction,
                       f"{sum(y['passed'] for y in ye)}/{len(ye)} calendar years hold the direction"))
    if raw["sensitivity"]:
        sf = sum(v["passed"] for v in raw["sensitivity"]) / len(raw["sensitivity"])
        checks.append(("parameter_sensitivity", sf >= cfg.min_sensitivity_pass_fraction,
                       f"{sum(v['passed'] for v in raw['sensitivity'])}/{len(raw['sensitivity'])} parameter variants "
                       "hold the direction in the holdout"))
    if spec.kind == KIND_EVENT and raw.get("two_sided"):
        contra = [k for k, v in raw["symmetry"].items()
                  if v["n"] >= cfg.min_events[2] and v.get("z") is not None and one_sided_p(v["z"], -1) <= 0.05]
        checks.append(("direction_symmetry", not contra,
                       "no side contradicts the hypothesis" if not contra else f"{contra} significantly opposite"))
    failed = [c for c in checks if not c[1]]
    names = {c[0]: c[1] for c in checks}
    adequate = cfg.adequate_holdout_events if spec.kind == KIND_EVENT else cfg.adequate_holdout_obs
    if not failed:
        status = STATUS_VALIDATED
    elif not names["holdout_direction"]:
        status = STATUS_REJECTED
    elif hp is None or hp > cfg.nominal_alpha:
        status = STATUS_REJECTED if b["HOLDOUT"]["n"] >= adequate else STATUS_EXPLORATORY
    elif names["discovery_direction"] and names["confirmation_direction"]:
        status = STATUS_PROMISING
    else:
        status = STATUS_EXPLORATORY
    reasons = ([f"{n}: {d}" for n, ok, d in failed] if failed
               else ["all applicable checks passed (thresholds PROVISIONAL)"])
    return {"status": status, "reasons": reasons, "adjusted_alpha": adj,
            "checks": [{"name": n, "passed": bool(ok), "detail": d} for n, ok, d in checks]}


def economic_verdict(spec: HypothesisSpec, raw: dict[str, Any], adj_alpha: float) -> str:
    if spec.kind != KIND_EVENT:
        return "NOT_TRADE_LIKE"
    h = raw["blocks"]["HOLDOUT"]
    net = h.get("net_mean")
    if net is None:
        return "NO_HOLDOUT_TRADES"
    if net <= 0:
        return "NET_NEGATIVE_AFTER_COSTS"
    if h.get("net_sign_p") is not None and h["net_sign_p"] <= adj_alpha:
        return "NET_POSITIVE_SIGNIFICANT"
    return "NET_POSITIVE_NOT_SIGNIFICANT"


__all__ = ["DISCOVERY_VALIDATION_VERSION", "DiscoveryValidationConfig", "PERIOD_NAMES", "Periods", "decide",
           "discovery_direction", "economic_verdict", "evaluate_raw"]
