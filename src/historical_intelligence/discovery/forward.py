"""Forward validation of frozen discovery hypotheses (M3.4, forward_validation.m34.v1).

The definitions come verbatim from a published discovery run's registration records (read-only)
and every reconstructed definition must reproduce its registered fingerprint, so nothing can be
re-tuned. A forward test appends genuine sessions after the original dataset to the original frame
(so trailing features and discovery-fitted thresholds are computed exactly as before, with the
same discovery boundary) and evaluates only sessions from forward_start onward, once.

Forward classification (separate from the historical VALIDATED status, never overwriting it):
  INSUFFICIENT_DATA  forward sample below the frozen holdout minimum (events 20, relations 100)
  FORWARD_CONFIRMED  same direction, one-sided p <= alpha / m_forward (Bonferroni over the frozen
                     family) and forward / historical-holdout effect >= min_retention
  REVERSED           opposite direction with one-sided p <= reversal_alpha in the opposite direction
  WEAKENED           anything else (same direction but not significant / not retained, or an
                     insignificant opposite sign)
  NOT_TESTED         no genuine forward data was available (with the blocking reason)
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

import numpy as np

from .evaluation import DiscoveryValidationConfig, _event_block, _rel_block
from .frame import MarketFrame
from .hypotheses import CLAIM_ECONOMIC, KIND_EVENT, STATUS_FORWARD_CONFIRMED, HypothesisSpec
from .library import Context, build
from .measures import measure_events
from .stats import one_sided_p

FORWARD_VERSION = "forward_validation.m34.v1"
FWD_CONFIRMED = STATUS_FORWARD_CONFIRMED
FWD_WEAKENED = "WEAKENED"
FWD_REVERSED = "REVERSED"
FWD_INSUFFICIENT = "INSUFFICIENT_DATA"
FWD_NOT_TESTED = "NOT_TESTED"
FORWARD_STATUSES = (FWD_CONFIRMED, FWD_WEAKENED, FWD_REVERSED, FWD_INSUFFICIENT, FWD_NOT_TESTED)
_TUPLE_FIELDS = ("variables", "data_requirements", "sensitivity", "components")


@dataclass(frozen=True)
class ForwardConfig:
    alpha: float = 0.05
    min_retention: float = 0.5
    reversal_alpha: float = 0.05
    min_events: int = DiscoveryValidationConfig().min_events[2]
    min_relation_obs: int = DiscoveryValidationConfig().min_relation_obs[2]


def spec_from_registration(reg: dict[str, Any]) -> HypothesisSpec:
    names = {f.name for f in fields(HypothesisSpec)}
    kw = {k: v for k, v in reg.items() if k in names}
    for k in _TUPLE_FIELDS:
        if k in kw and kw[k] is not None:
            kw[k] = tuple(kw[k])
    return HypothesisSpec(**kw)


def frozen_family(db_path: Path | str, run_id: str, status: str = "VALIDATED") -> list[dict[str, Any]]:
    """Read-only: the published hypotheses of a run with the given status, reconstructed and verified."""
    path = Path(db_path)
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=2.0)
    try:
        regs = {json.loads(s)["hypothesis_id"]: (json.loads(s), fp) for s, fp in conn.execute(
            "SELECT spec_json, fingerprint FROM hypothesis_registrations WHERE run_id=?", (run_id,))}
        res = [json.loads(r) for (r,) in conn.execute(
            "SELECT result_json FROM hypothesis_results WHERE run_id=? ORDER BY result_id", (run_id,))]
    finally:
        conn.close()
    out = []
    for r in res:
        if r["status"] != status:
            continue
        reg, fp = regs[r["hypothesis_id"]]
        spec = spec_from_registration(reg)
        out.append({"hypothesis_id": r["hypothesis_id"], "spec": spec, "registered_fingerprint": fp,
                    "fingerprint_verified": spec.fingerprint() == fp == r["fingerprint"],
                    "historical_status": r["status"], "historical_holdout": (r.get("raw") or {}).get("blocks", {})
                    .get("HOLDOUT"), "title": r["title"], "kind": r["kind"]})
    return out


def evaluate_frozen(spec: HypothesisSpec, frame: MarketFrame, ctx: Context, cost_model, forward_start: int
                    ) -> dict[str, Any]:
    """One evaluation of a frozen definition on sessions [forward_start, frame.S)."""
    sign = spec.expected_sign or 1
    if spec.kind == KIND_EVENT:
        ev = build(spec.builder, frame, ctx, spec.params)
        t = measure_events(frame, ev, sign, cost_model, session_range=(forward_start, frame.S))
        primary = t.net if spec.claim == CLAIM_ECONOMIC else t.gross
        blk = _event_block(t, primary)
        blk.update({"gross_mean": float(t.gross.mean()) if len(t) else None,
                    "net_mean": float(t.net.mean()) if len(t) else None, "effect": blk.get("mean"),
                    "z_opposite_p": one_sided_p(blk.get("z"), -1)})
        return blk
    rel = build(spec.builder, frame, ctx, spec.params)
    sel = rel.session >= forward_start
    blk = _rel_block(rel, sel, sign)
    blk["effect"] = blk.get("oriented_effect")
    blk["z_opposite_p"] = one_sided_p(blk.get("z"), -sign)
    return blk


def classify(spec: HypothesisSpec, blk: dict[str, Any], historical_effect: float | None, m: int,
             cfg: ForwardConfig) -> tuple[str, str]:
    minimum = cfg.min_events if spec.kind == KIND_EVENT else cfg.min_relation_obs
    n = blk.get("n", 0)
    if n < minimum:
        return FWD_INSUFFICIENT, f"forward n={n} < frozen holdout minimum {minimum}"
    eff, p = blk.get("effect"), blk.get("p")
    adj = cfg.alpha / max(1, m)
    if eff is not None and eff < 0 and (blk.get("z_opposite_p") or 1.0) <= cfg.reversal_alpha:
        return FWD_REVERSED, f"opposite direction, effect {eff:+.4g}, opposite-side p={blk['z_opposite_p']:.3g}"
    ret = (eff / historical_effect) if eff is not None and historical_effect and historical_effect > 0 else None
    if eff is not None and eff > 0 and p is not None and p <= adj and ret is not None and ret >= cfg.min_retention:
        return FWD_CONFIRMED, f"same direction, p={p:.3g} <= alpha/m={adj:.3g}, retention {ret:.2f}"
    return FWD_WEAKENED, (f"effect {eff if eff is None else f'{eff:+.4g}'}, p={p if p is None else f'{p:.3g}'} "
                          f"(alpha/m={adj:.3g}), retention {ret if ret is None else f'{ret:.2f}'}")


def run_forward(family: list[dict[str, Any]], frame: MarketFrame, forward_start: int, discovery_end: int,
                cost_model, cfg: ForwardConfig = ForwardConfig(), ctx_cache: dict[str, Any] | None = None
                ) -> dict[str, Any]:
    if not 0 < forward_start < frame.S:
        raise ValueError("forward_start must leave at least one forward session")
    ctx = Context(discovery_end=discovery_end)
    ctx.cache.update(ctx_cache or {})
    m = len(family)
    rows = []
    for item in family:
        spec = item["spec"]
        if not item.get("fingerprint_verified", True):
            rows.append({"hypothesis_id": item["hypothesis_id"], "forward_status": FWD_NOT_TESTED,
                         "reason": "registered fingerprint could not be reproduced; definition not frozen"})
            continue
        blk = evaluate_frozen(spec, frame, ctx, cost_model, forward_start)
        hist = item.get("historical_holdout") or {}
        h_eff = hist.get("mean") if spec.kind == KIND_EVENT else hist.get("oriented_effect")
        status, reason = classify(spec, blk, h_eff, m, cfg)
        rows.append({"hypothesis_id": item["hypothesis_id"], "title": item.get("title"),
                     "fingerprint": spec.fingerprint(), "forward_status": status, "reason": reason,
                     "forward": blk, "historical_holdout_effect": h_eff,
                     "historical_status": item.get("historical_status")})
    return {"version": FORWARD_VERSION, "config": asdict(cfg), "m_forward": m,
            "adjusted_alpha": cfg.alpha / max(1, m), "forward_sessions": frame.S - forward_start,
            "forward_first_session": frame.dates[forward_start].isoformat(),
            "forward_last_session": frame.dates[-1].isoformat(), "results": rows,
            "status_counts": {s: sum(r["forward_status"] == s for r in rows) for s in FORWARD_STATUSES}}


def blocked_report(family: list[dict[str, Any]], reason: str, inventory: dict[str, Any],
                   cfg: ForwardConfig = ForwardConfig()) -> dict[str, Any]:
    rows = [{"hypothesis_id": it["hypothesis_id"], "title": it.get("title"), "fingerprint": it["spec"].fingerprint(),
             "registered_fingerprint": it["registered_fingerprint"], "fingerprint_verified": it["fingerprint_verified"],
             "forward_status": FWD_NOT_TESTED, "reason": reason, "historical_status": it.get("historical_status"),
             "historical_holdout_effect": (it.get("historical_holdout") or {}).get(
                 "mean" if it["spec"].kind == KIND_EVENT else "oriented_effect")} for it in family]
    return {"version": FORWARD_VERSION, "config": asdict(cfg), "m_forward": len(family),
            "adjusted_alpha": cfg.alpha / max(1, len(family)), "blocked": True, "reason": reason,
            "data_inventory": inventory, "results": rows,
            "status_counts": {s: sum(r["forward_status"] == s for r in rows) for s in FORWARD_STATUSES}}


def frozen_reproduction(family: list[dict[str, Any]], frame: MarketFrame, holdout_start: int, holdout_end: int,
                        discovery_end: int, cost_model, ctx_cache: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Re-evaluate each frozen definition on the ORIGINAL holdout and compare with the published block.

    Proves the reconstructed definitions are the ones that were validated (same n and effect)."""
    ctx = Context(discovery_end=discovery_end)
    ctx.cache.update(ctx_cache or {})
    sub = frame.head(holdout_end)
    out = []
    for it in family:
        spec = it["spec"]
        blk = evaluate_frozen(spec, sub, ctx, cost_model, holdout_start)
        hist = it.get("historical_holdout") or {}
        h_eff = hist.get("mean") if spec.kind == KIND_EVENT else hist.get("oriented_effect")
        same_n = blk.get("n") == hist.get("n")
        same_eff = (blk.get("effect") is not None and h_eff is not None
                    and bool(np.isclose(blk["effect"], h_eff, rtol=1e-6, atol=1e-9)))
        out.append({"hypothesis_id": it["hypothesis_id"], "n": blk.get("n"), "published_n": hist.get("n"),
                    "effect": blk.get("effect"), "published_effect": h_eff, "match": bool(same_n and same_eff)})
    return out


__all__ = ["FORWARD_STATUSES", "FORWARD_VERSION", "FWD_CONFIRMED", "FWD_INSUFFICIENT", "FWD_NOT_TESTED",
           "FWD_REVERSED", "FWD_WEAKENED", "ForwardConfig", "blocked_report", "classify", "evaluate_frozen",
           "frozen_family", "frozen_reproduction", "run_forward", "spec_from_registration"]
