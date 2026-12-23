"""Controlled autonomous hypothesis generation (generator.m33.v1).

The generator receives a frame truncated to the DISCOVERY sessions (MarketFrame.head), so it cannot
see confirmation or holdout data. Each scanner evaluates a fixed, finite candidate set, records every
candidate (promoted or not) in the screening log, and promotes at most `top_k` candidates whose
discovery |z| >= min_z with n >= min_n. Promoted candidates become AUTONOMOUS hypotheses with all
parameters (including any data-derived threshold) frozen at registration. The generator never
changes validation thresholds.

Scanners (candidate counts are fixed by design, not by results):
  S1 time-slot drift (69 slots), S2 weekday x segment returns (20), S3 month-of-year returns (12),
  S4 three-candle colour sequence x volatility regime (24), S5 causal feature deciles (24),
  S6 directional condition x context filter x horizon (14 x 9 x 2 = 252), S7 segment x volatility
  regime forward range (12).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from .frame import MarketFrame
from .hypotheses import (
    CLAIM_DIRECTION,
    CLAIM_RELATION,
    KIND_EVENT,
    KIND_RELATION,
    ORIGIN_AUTONOMOUS,
    HypothesisSpec,
)
from .library import (
    B_1130,
    B_1430,
    B_OR30,
    BASE_CONDITIONS,
    BUILDERS,
    CONTEXT_FILTERS,
    SCAN_FEATURES,
    Context,
    _fwd,
    candle_code,
)
from .stats import SE_HAC, mean_test

GENERATOR_VERSION = "generator.m33.v1"
SEGMENT_BARS = {"OPENING": (0, B_OR30 - 1), "MORNING": (B_OR30, B_1130 - 1), "MIDDAY": (B_1130, B_1430 - 1),
                "CLOSING": (B_1430, 74)}
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


@dataclass(frozen=True)
class GeneratorConfig:
    min_z: float = 3.0
    min_n: int = 100
    top_k: tuple[tuple[str, int], ...] = (("S1", 4), ("S2", 3), ("S3", 2), ("S4", 4), ("S5", 4), ("S6", 6), ("S7", 3))
    combo_lift: float = 1.5
    horizon: int = 6

    def k(self, scanner: str) -> int:
        return dict(self.top_k)[scanner]


def _cand(scanner, key, stats, spec_fn) -> dict[str, Any]:
    return {"scanner": scanner, "key": key, "n": stats.get("n", 0), "mean": stats.get("mean"), "z": stats.get("z"),
            "extra": {k: v for k, v in stats.items() if k not in ("n", "mean", "z")}, "_spec": spec_fn}


def _bar_stats(y: np.ndarray, mask: np.ndarray, sessions: np.ndarray) -> dict[str, Any]:
    m = mask & np.isfinite(y)
    return mean_test(y[m], clusters=sessions[m])


def _scan_s1(f, cfg):
    fwd = _fwd(f, cfg.horizon)
    out = []
    for b in range(0, f.B - cfg.horizon - 1):
        st = mean_test(fwd[:, b], se=SE_HAC)
        t = f"{9 + (15 + 5 * b) // 60:02d}:{(15 + 5 * b) % 60:02d}"
        out.append(_cand("S1", f"slot_{t}", st, lambda b=b, t=t, st=st: _event_spec(
            "S1", f"Time-slot drift: bar opening {t}", "slot_drift", {"bar": b, "horizon": cfg.horizon},
            f"S1 scan of {f.B - cfg.horizon - 1} bar slots: the 30-minute return after the {t} bar had mean "
            f"{st['mean']:+.4f}% (z={st['z']:.2f}, n={st['n']}) in discovery.")))
    return out


def _scan_s2(f, cfg):
    out = []
    for w, wname in enumerate(WEEKDAYS):
        sel = f.weekday == w
        for seg, (a, b) in SEGMENT_BARS.items():
            y = (f.c[sel, b] / f.o[sel, a] - 1) * 100
            st = mean_test(y, se=SE_HAC)
            params = {"quantity": "segment_return", "from_bar": a, "to_bar": b, "weekday": w}
            out.append(_cand("S2", f"{wname}_{seg}", st, lambda st=st, params=params, wname=wname, seg=seg: _rel_spec(
                "S2", f"{wname} {seg.lower()} segment return", "subset_mean", params,
                f"S2 scan of 20 weekday x segment cells: {wname} {seg} mean {st['mean']:+.4f}% (z={st['z']:.2f}, "
                f"n={st['n']}) in discovery.", f"{seg.lower()} segment return % on {wname}s")))
    return out


def _scan_s3(f, cfg):
    out = []
    for m in range(1, 13):
        y = f.s_ret_cc[f.month == m]
        st = mean_test(y, se=SE_HAC)
        out.append(_cand("S3", MONTHS[m - 1], st, lambda st=st, m=m: _rel_spec(
            "S3", f"{MONTHS[m - 1]} session returns", "subset_mean", {"quantity": "session_return", "month": m},
            f"S3 scan of 12 months: {MONTHS[m - 1]} close-to-close mean {st['mean']:+.4f}% (z={st['z']:.2f}, "
            f"n={st['n']}) in discovery.", f"close-to-close return % in {MONTHS[m - 1]}")))
    return out


def _seq_label(code: int, n: int) -> str:
    return "".join("U" if (code >> (n - 1 - j)) & 1 else "D" for j in range(n))


def _scan_s4(f, cfg):
    fwd = _fwd(f, cfg.horizon)
    sess = np.repeat(np.arange(f.S)[:, None], f.B, axis=1)
    code = candle_code(f, 3)
    out = []
    for c in range(8):
        for r in ("LOW", "MID", "HIGH"):
            mask = (code == c) & f.bar_level(f.vol_regime == r)
            st = _bar_stats(fwd, mask, sess)
            lab = _seq_label(c, 3)
            out.append(_cand("S4", f"{lab}_{r}", st, lambda st=st, c=c, r=r, lab=lab: _event_spec(
                "S4", f"Candle sequence {lab} (oldest first) in a {r} volatility regime", "sequence_regime",
                {"n": 3, "code": c, "vol_regime": r, "horizon": cfg.horizon},
                f"S4 scan of 24 sequence x regime cells: after {lab} in {r} regimes the 30-minute return mean was "
                f"{st['mean']:+.4f}% (z={st['z']:.2f}, n={st['n']}) in discovery.")))
    return out


def _scan_s5(f, cfg):
    fwd = _fwd(f, cfg.horizon)
    sess = np.repeat(np.arange(f.S)[:, None], f.B, axis=1)
    out = []
    for name, fn in SCAN_FEATURES.items():
        x = fn(f)
        fin = x[np.isfinite(x)]
        for side, q in (("HIGH", 0.9), ("LOW", 0.1)):
            thr = round(float(np.quantile(fin, q)), 4)
            mask = (x >= thr) if side == "HIGH" else (x <= thr)
            st = _bar_stats(fwd, mask & np.isfinite(x), sess)
            out.append(_cand("S5", f"{name}_{side}", st, lambda st=st, name=name, side=side, thr=thr: _event_spec(
                "S5", f"{name} in its discovery {'top' if side == 'HIGH' else 'bottom'} decile "
                      f"({'>=' if side == 'HIGH' else '<='} {thr})", "feature_extreme",
                {"feature": name, "side": side, "threshold": thr, "horizon": cfg.horizon},
                f"S5 scan of 24 feature-decile cells: {name} {side} decile (threshold {thr}, from discovery data) "
                f"30-minute return mean {st['mean']:+.4f}% (z={st['z']:.2f}, n={st['n']}).")))
    return out


def _scan_s6(f, ctx, cfg):
    sess = np.repeat(np.arange(f.S)[:, None], f.B, axis=1)
    out = []
    for base, (bname, bparams) in BASE_CONDITIONS.items():
        ev = BUILDERS[bname](f, ctx, dict(bparams))
        d = np.broadcast_to(ev.direction, ev.mask.shape)
        for h in (6, 12):
            y = _fwd(f, h) * d
            base_st = _bar_stats(y, ev.mask, sess)
            for cname, cf in CONTEXT_FILTERS.items():
                mask = ev.mask & cf(f, d)
                st = _bar_stats(y, mask, sess)
                lift = (abs(st["mean"]) / abs(base_st["mean"])
                        if st.get("mean") is not None and base_st.get("mean") not in (None, 0) else None)
                st = {**st, "base_n": base_st["n"], "base_mean": base_st.get("mean"), "base_z": base_st.get("z"),
                      "lift": lift}
                out.append(_cand("S6", f"{base}|{cname}|H{h}", st,
                                 lambda st=st, base=base, cname=cname, h=h: _event_spec(
                                     "S6", f"{base} within context '{cname}' ({h} bars)", "condition_in_context",
                                     {"base": base, "context": cname, "horizon": h},
                                     f"S6 interaction scan (252 condition x context x horizon cells): {base} + {cname} "
                                     f"oriented mean {st['mean']:+.4f}% (z={st['z']:.2f}, n={st['n']}) versus the "
                                     f"condition alone {st['base_mean']:+.4f}% (n={st['base_n']}) in discovery.")))
    return out


def _scan_s7(f, ctx, cfg):
    k = 12
    fh = np.full(f.c.shape, np.nan)
    fl = np.full(f.c.shape, np.nan)
    fh[:, :-k] = f.window_high(k)[:, k:]
    fl[:, :-k] = f.window_low(k)[:, k:]
    y = (fh - fl) / f.atr
    slots = np.zeros(f.B, dtype=bool)
    slots[list(range(0, f.B - k, 3))] = True
    sess = np.repeat(np.arange(f.S)[:, None], f.B, axis=1)
    base = y[:, slots][np.isfinite(y[:, slots])]
    mu0 = round(float(base.mean()), 4)
    segs = f.segments()
    out = []
    for seg in ("OPENING", "MORNING", "MIDDAY", "CLOSING"):
        for r in ("LOW", "MID", "HIGH"):
            mask = slots[None, :] & (segs[None, :] == seg) & f.bar_level(f.vol_regime == r)
            m = mask & np.isfinite(y)
            st = mean_test(y[m], mu0=mu0, clusters=sess[m])
            out.append(_cand("S7", f"{seg}_{r}", st, lambda st=st, seg=seg, r=r: _rel_spec(
                "S7", f"Forward 12-bar range in the {seg.lower()} segment of {r} volatility regimes", "conditional_range",
                {"segment": seg, "vol_regime": r, "mu0": mu0},
                f"S7 scan of 12 segment x regime cells: mean next-12-bar range {st['mean']:.3f} ATR versus the "
                f"discovery average {mu0} ATR (z={st['z']:.2f}, n={st['n']}).", "next 12-bar range in ATR",
                mean_mu0=str(mu0))))
    return out


def _event_spec(scanner, title, bld, params, motivation) -> HypothesisSpec:
    from .measures import ExitSpec

    ex = ExitSpec(params.get("exit", "TIME"), int(params.get("horizon", 6)))
    return HypothesisSpec(
        hypothesis_id="", title=title, domain=_SCANNER_DOMAIN[scanner], origin=ORIGIN_AUTONOMOUS, kind=KIND_EVENT,
        claim=CLAIM_DIRECTION, motivation=motivation,
        statement=f"After: {title}. Over {ex.label()} from the next bar's open, the forward return keeps the "
                  "direction observed in the discovery period.",
        null_hypothesis="The forward return after the condition has zero mean and zero median.",
        measurement=f"Decision at the bar close; entry at the next bar's open; exit {ex.label()}; single position; "
                    "gross and net (approved costs) returns.",
        builder=bld, params=dict(params), variables=("condition at bar close", "forward return"),
        sample_requirements={"discovery": 30, "confirmation": 20, "holdout": 20},
        prior_expectation="none (data-generated)")


def _rel_spec(scanner, title, bld, params, motivation, y_label, mean_mu0="0") -> HypothesisSpec:
    return HypothesisSpec(
        hypothesis_id="", title=title, domain=_SCANNER_DOMAIN[scanner], origin=ORIGIN_AUTONOMOUS, kind=KIND_RELATION,
        claim=CLAIM_RELATION, motivation=motivation,
        statement=f"{title}: the mean of {y_label} differs from {mean_mu0} in the direction seen in discovery.",
        null_hypothesis=f"The mean of {y_label} equals {mean_mu0}.",
        measurement="Robust mean test (Newey-West HAC for session series, cluster-by-session for bar samples).",
        builder=bld, params=dict(params), variables=(y_label,),
        sample_requirements={"discovery": 100, "confirmation": 100, "holdout": 100},
        prior_expectation="none (data-generated)")


_SCANNER_DOMAIN = {"S1": "C", "S2": "G", "S3": "G", "S4": "E", "S5": "I", "S6": "H", "S7": "B"}


def generate(discovery_frame: MarketFrame, cfg: GeneratorConfig = GeneratorConfig()
             ) -> tuple[list[HypothesisSpec], list[dict[str, Any]]]:
    """Run every scanner on discovery data; return promoted specs and the full screening log."""
    f = discovery_frame
    ctx = Context(discovery_end=f.S)
    scans = {"S1": _scan_s1(f, cfg), "S2": _scan_s2(f, cfg), "S3": _scan_s3(f, cfg), "S4": _scan_s4(f, cfg),
             "S5": _scan_s5(f, cfg), "S6": _scan_s6(f, ctx, cfg), "S7": _scan_s7(f, ctx, cfg)}
    specs: list[HypothesisSpec] = []
    log: list[dict[str, Any]] = []
    for scanner, cands in scans.items():
        def eligible(c):
            if c["z"] is None or c["n"] < cfg.min_n or abs(c["z"]) < cfg.min_z:
                return False
            if scanner == "S6":
                lift = c["extra"].get("lift")
                return lift is not None and lift >= cfg.combo_lift
            return True
        ranked = sorted((c for c in cands if eligible(c)), key=lambda c: (-abs(c["z"]), c["key"]))
        promoted = {c["key"] for c in ranked[:cfg.k(scanner)]}
        for i, c in enumerate(sorted(ranked[:cfg.k(scanner)], key=lambda c: (-abs(c["z"]), c["key"])), start=1):
            specs.append(replace(c["_spec"](), hypothesis_id=f"AUTO-{scanner}-{i:02d}"))
        for c in cands:
            reason = ("promoted" if c["key"] in promoted else
                      "below |z| / n / lift screen" if not eligible(c) else "eligible but outside top-k")
            log.append({k: v for k, v in c.items() if k != "_spec"} | {"promoted": c["key"] in promoted,
                                                                      "reason": reason})
    return specs, log


__all__ = ["GENERATOR_VERSION", "GeneratorConfig", "generate"]
