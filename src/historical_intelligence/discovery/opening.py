"""M3.6 research program: early-session direction discovery and the dynamic bias engine (program.m36.v1).

Final dedicated historical research extension. Runs through the shared discovery engine (same chronological
50/20/30 split, statistics, Bonferroni family, walk-forward / annual / sensitivity checks and append-only
store) as a separate program published to its own store file; M3.2-M3.5 artefacts are never modified.

Unit u = ATR(14) of 5-minute bars at the previous session's final close. Reference price of a decision at the
close of bar tau is that close (tau = -1 means the session open). Every outcome is measured from the decision
reference to the horizon close (12:00 = bar 32, 13:00 = bar 44, 15:30 = bar 74): movement before a decision
is never credited. Drift-adjusted moves subtract the DISCOVERY mean move over the same bars, so a bullish
call does not earn NIFTY's upward drift for free.

Domains: R (opening windows, first-candle and subsequent-candle features, opening context) and S (dynamic
bias engine, one-reversal policies and model comparisons). All model parameters are selected on DISCOVERY
sessions only (objective: mean drift-adjusted movement captured per session over the three horizons, zero
when no bias is committed); confirmation and holdout are evaluated once.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, replace
from typing import Any

import numpy as np

from src.live_intelligence import opening_direction as OD

from . import levels as LV
from .evaluation import Periods
from .frame import MarketFrame
from .hypotheses import CLAIM_RELATION, KIND_RELATION, ORIGIN_PRESPECIFIED, HypothesisSpec
from .library import Context, builder
from .measures import RelationDef
from .stats import SE_HAC

M36_PROGRAM_VERSION = "program.m36.v1"
OUTCOME_VERSION = "opening_outcome.m36.v1"
HZ = OD.HORIZONS
HZ_NAMES = tuple(n for n, _ in HZ)
GAP_CUT_PCT = 0.25
LABELS = ("BULLISH_DOMINANT", "BEARISH_DOMINANT", "SIDEWAYS", "REVERSAL", "MIXED_OR_UNCLEAR")
UNCLEAR = 9
LOCK_BUCKETS = (("09:20 (bar 0)", 0, 0), ("09:25 (bar 1)", 1, 1), ("09:30 (bar 2)", 2, 2),
                ("09:35-09:45", 3, 5), ("09:50-10:15", 6, 11), ("10:20-11:15", 12, 23))
M36_LIMITATIONS = (
    "Genuine 5-minute candles only: the first 1-minute candle and 3-minute behaviour are NOT tested and no 1-minute "
    "candles were reconstructed. The earliest decision point is the close of the first 5-minute bar (09:20).",
    "M3.6 reuses the registered chronological split; the holdout has been examined by M3.2-M3.5 families on other "
    "questions. No M3.6 parameter was tuned on confirmation or holdout data; only forward data is fully independent.",
    "Inside a 5-minute bar the order of high and low is unknown; excursion timing uses bar order only.",
    "Outcome labels use documented thresholds in ATR units (sensitivity reported); statistical tests use continuous "
    "drift-adjusted moves, so the label thresholds do not change hypothesis statuses.",
    "Volume is zero in the dataset; no order-flow, options or breadth information is available.",
    "Reversal models are scored per decision (the lock from the lock close, the reversal from its own close). The "
    "final-state accuracy is survivorship-biased (losing locks are reversed away) and is reported only as such.",
)


# ---------------------------------------------------------------------- base arrays


@dataclass(frozen=True)
class OutcomeParams:
    k_net: float = 0.5
    e_min: float = 0.5
    a_max: float = 0.5
    t_min: float = 0.6
    side_mult: float = 1.5


OUTCOME_SENS: tuple[dict[str, float], ...] = ({"k_net": 0.35}, {"k_net": 0.75}, {"e_min": 0.4}, {"e_min": 0.6},
                                              {"t_min": 0.5}, {"a_max": 0.75})


def outcome_description(p: OutcomeParams = OutcomeParams()) -> dict[str, str]:
    return {
        "segment": "reference price (decision close, or session open) to the horizon close; extremes over the bars "
                   "after the reference up to the horizon",
        "n_min": f"meaningful net move |N| >= {p.k_net} * sqrt(bars in segment) u",
        "BULLISH_DOMINANT / BEARISH_DOMINANT": f"|N| >= n_min, efficiency |N|/range >= {p.e_min}, adverse excursion "
                                               f"<= {p.a_max} * |N|, >= {p.t_min:.0%} of closes on the final side",
        "REVERSAL": "|N| >= n_min, not dominant, adverse excursion >= n_min and reached before the favourable extreme "
                    "(direction = final direction)",
        "SIDEWAYS": f"|N| < n_min and both excursions < {p.side_mult} * n_min",
        "MIXED_OR_UNCLEAR": "everything else (never forced into a direction)",
    }


class Base:
    """Per-session arrays shared by every M3.6 calculation (all causal, discovery-only statistics)."""

    def __init__(self, f: MarketFrame, ctx: Context) -> None:
        S = f.S
        self.f = f
        self.S = S
        d_end = ctx.discovery_end
        ok, reason = LV.eligibility(f, ctx.cache.get("abnormal_dates", ()))
        u = np.full(S, np.nan)
        u[1:] = f.atr[:-1, -1]
        self.u = u
        self.elig = ok & np.isfinite(u) & (u > 0)
        self.eligibility_reasons = reason
        self.O = f.o[:, 0].copy()
        self.c, self.h, self.l = f.c, f.h, f.l
        self.pc = f.prev(f.s_close)
        self.pdh, self.pdl = f.prev(f.s_high), f.prev(f.s_low)
        self.sess = np.arange(S)
        self.disc = self.elig & (self.sess < d_end)
        with np.errstate(divide="ignore", invalid="ignore"):
            lu = np.log(u / self.pc * 100)
        self.regime_cuts = [float(x) for x in np.quantile(lu[self.disc], [1 / 3, 2 / 3])]
        rg = np.where(lu < self.regime_cuts[0], 0, np.where(lu < self.regime_cuts[1], 1, 2))
        self.regime = np.where(np.isfinite(lu), rg, -1)
        cc = np.concatenate([self.O[:, None], f.c], axis=1)
        with np.errstate(invalid="ignore"):
            step = np.diff(cc, axis=1) / u[:, None]
        self.step_mean = step[self.disc].mean(axis=0)
        self.M = np.concatenate([[0.0], np.cumsum(self.step_mean)])
        self.pup: dict[int, np.ndarray] = {}
        self.pdn: dict[int, np.ndarray] = {}
        for _n, H in HZ:
            up, dn = np.full(76, np.nan), np.full(76, np.nan)
            for t in range(-1, H):
                ref = self.O if t < 0 else f.c[:, t]
                mv = f.c[self.disc, H] - ref[self.disc]
                up[t + 1], dn[t + 1] = float((mv > 0).mean()), float((mv < 0).mean())
            self.pup[H], self.pdn[H] = up, dn
        self.maj_dir = 1 if float(((f.c[self.disc, -1] - self.O[self.disc]) > 0).mean()) >= 0.5 else -1

    def price(self, tau: np.ndarray) -> np.ndarray:
        t = np.asarray(tau)
        return np.where(t < 0, self.O, self.c[self.sess, np.clip(t, 0, 74)])

    def drift(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        return self.M[np.asarray(b) + 1] - self.M[np.asarray(a) + 1]

    def describe(self) -> dict[str, Any]:
        reasons: dict[str, int] = {}
        for r in self.eligibility_reasons.tolist():
            reasons[r] = reasons.get(r, 0) + 1
        return {"sessions": self.S, "eligible": int(self.elig.sum()), "eligibility_reasons": reasons,
                "unit": "ATR(14) of 5-minute bars at the previous session's final close",
                "regime_cuts_log_u_pct": self.regime_cuts, "regime_sample": "DISCOVERY eligible sessions",
                "majority_direction_discovery": self.maj_dir,
                "drift_per_bar_u_discovery": [float(x) for x in self.step_mean]}


def base(f: MarketFrame, ctx: Context) -> Base:
    key = ("m36_base", LV._fhash(f), ctx.discovery_end, tuple(ctx.cache.get("abnormal_dates", ())))
    if key not in ctx.cache:
        ctx.cache[key] = Base(f, ctx)
    return ctx.cache[key]


# ---------------------------------------------------------------------- outcomes


def outcome(B: Base, ref: np.ndarray, H: int, p: OutcomeParams = OutcomeParams()) -> dict[str, np.ndarray]:
    """Directional outcome of the segment from the reference (decision close; -1 = open) to the close of bar H."""
    ref = np.asarray(ref, dtype=int)
    idx = np.arange(75)
    m = (idx[None, :] > ref[:, None]) & (idx[None, :] <= H)
    p0 = B.price(ref)
    hm, lm = np.where(m, B.h, -np.inf), np.where(m, B.l, np.inf)
    hi, lo = hm.max(axis=1), lm.min(axis=1)
    nb = np.maximum(H - ref, 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        N = (B.c[:, H] - p0) / B.u
        up, dn = (hi - p0) / B.u, (p0 - lo) / B.u
        R = (hi - lo) / B.u
        E = np.where(R > 0, np.abs(N) / R, 0.0)
    nmin = p.k_net * np.sqrt(nb)
    fdir = np.sign(N)
    A = np.where(N > 0, dn, up)
    side = np.where(m, np.sign(B.c - p0[:, None]), 0)
    tfrac = (side == fdir[:, None]).sum(axis=1) / nb
    t_hi, t_lo = hm.argmax(axis=1), lm.argmin(axis=1)
    adverse_first = np.where(N > 0, t_lo < t_hi, t_hi < t_lo)
    big = np.abs(N) >= nmin
    dom = big & (E >= p.e_min) & (A <= p.a_max * np.abs(N)) & (tfrac >= p.t_min)
    rev = big & ~dom & (A >= nmin) & adverse_first
    sid = ~big & (np.maximum(up, dn) < p.side_mult * nmin)
    label = np.where(dom, np.where(N > 0, LABELS[0], LABELS[1]),
                     np.where(rev, LABELS[3], np.where(sid, LABELS[2], LABELS[4]))).astype(object)
    dir3 = np.where(dom | rev, fdir, np.where(sid, 0, UNCLEAR)).astype(int)
    return {"N": N, "up": up, "dn": dn, "R": R, "E": E, "A": A, "tfrac": tfrac, "label": label, "dir3": dir3,
            "nmin": nmin, "valid": ref < H}


# ---------------------------------------------------------------------- decisions (models)


@dataclass
class Decision:
    name: str
    tau: np.ndarray
    dir: np.ndarray
    rev_tau: np.ndarray
    rev_dir: np.ndarray
    confirm: np.ndarray | None = None
    init_dir: np.ndarray | None = None
    init_bar: np.ndarray | None = None


def _none(S: int) -> np.ndarray:
    return np.full(S, -9, dtype=int)


def window_model(B: Base, W: int, dead: float = 0.0, name: str = "") -> Decision:
    tau = W - 1
    D = (B.c[:, tau] - B.O) / B.u
    D = np.nan_to_num(D, nan=0.0)
    d = np.where(np.abs(D) >= dead, np.sign(D), 0).astype(int) if dead > 0 else np.sign(D).astype(int)
    d = np.where(np.isfinite(D), d, 0)
    return Decision(name or f"W{W}", np.full(B.S, tau), d, _none(B.S), np.zeros(B.S, dtype=int))


def first_confirm_model(B: Base, name: str = "B") -> Decision:
    c, h, l, o = B.c, B.h, B.l, B.f.o  # noqa: E741
    d0 = np.sign(c[:, 0] - o[:, 0]).astype(int)
    cont = ((d0 > 0) & (c[:, 1] > h[:, 0])) | ((d0 < 0) & (c[:, 1] < l[:, 0]))
    fail = ((d0 > 0) & (c[:, 1] < l[:, 0])) | ((d0 < 0) & (c[:, 1] > h[:, 0]))
    d = np.where(cont, d0, np.where(fail, -d0, 0)).astype(int)
    return Decision(name, np.full(B.S, 1), d, _none(B.S), np.zeros(B.S, dtype=int))


def orb_model(B: Base, or_bars: int = 6, deadline: int = 23, name: str = "ORB30") -> Decision:
    hi, lo = B.h[:, :or_bars].max(axis=1), B.l[:, :or_bars].min(axis=1)
    tau = np.full(B.S, deadline)
    d = np.zeros(B.S, dtype=int)
    done = np.zeros(B.S, dtype=bool)
    for b in range(or_bars, deadline + 1):
        up = ~done & (B.c[:, b] > hi)
        dn = ~done & (B.c[:, b] < lo)
        d[up], d[dn] = 1, -1
        tau[up | dn] = b
        done |= up | dn
    return Decision(name, tau, d, _none(B.S), np.zeros(B.S, dtype=int))


def constant_model(B: Base, direction: int, name: str) -> Decision:
    return Decision(name, np.full(B.S, -1), np.full(B.S, direction, dtype=int), _none(B.S), np.zeros(B.S, dtype=int))


def run_policy(B: Base, pol: OD.BiasPolicy, name: str | None = None) -> Decision:
    """Vectorised replica of opening_direction.evaluate_session over every session (identical arithmetic)."""
    pol.validate()
    S = B.S
    c, h, l = B.c, B.h, B.l  # noqa: E741
    O, u = B.O, B.u
    if pol.regime_conf is None:
        thr = np.full(S, float(pol.conf_disp))
    else:
        rc = np.asarray(pol.regime_conf, dtype=float)
        thr = np.where(B.regime >= 0, rc[np.clip(B.regime, 0, 2)], float(pol.conf_disp))
    with np.errstate(invalid="ignore", divide="ignore"):
        D = (c - O[:, None]) / u[:, None]
        steps = np.abs(np.diff(np.concatenate([O[:, None], c], axis=1), axis=1))
        path = np.cumsum(steps, axis=1)
        eff = np.where(path > 0, np.abs(c - O[:, None]) / path, 0.0)
        clv0 = np.where(h[:, 0] > l[:, 0], (c[:, 0] - l[:, 0]) / (h[:, 0] - l[:, 0]), 0.5)
    cmax, cmin = np.maximum.accumulate(h, axis=1), np.minimum.accumulate(l, axis=1)
    hi_prev = np.concatenate([np.full((S, 1), -np.inf), cmax[:, :-1]], axis=1)
    lo_prev = np.concatenate([np.full((S, 1), np.inf), cmin[:, :-1]], axis=1)
    hold, dl = pol.hold_bars, pol.lock_deadline_bar
    lock_dir = np.zeros(S, dtype=int)
    lock_bar = np.full(S, -9)
    pend_dir = np.zeros(S, dtype=int)
    pend_bar = np.full(S, -9)
    conf_bar = np.full(S, -9)
    init_dir = np.zeros(S, dtype=int)
    init_bar = np.full(S, -9)
    valid = np.isfinite(u) & (u > 0)
    for b in range(dl + 1):
        Db = D[:, b]
        if hold > 0:
            p = valid & (lock_dir == 0) & (pend_dir != 0)
            inval = p & (pend_dir * Db < thr)
            lk = p & ~inval & (b == pend_bar + hold)
            lock_dir[lk], lock_bar[lk] = pend_dir[lk], b
            pend_dir[inval | lk], pend_bar[inval | lk] = 0, -9
        if pol.earliest_bar <= b <= dl - hold:
            cand = valid & (lock_dir == 0) & (pend_dir == 0)
            d = np.sign(Db)
            d = np.where(np.isfinite(d), d, 0).astype(int)
            ok = cand & (d != 0) & (d * Db >= thr) & (eff[:, b] >= pol.min_eff)
            if pol.require_break:
                if b == 0:
                    ok &= np.where(d > 0, clv0 >= pol.first_bar_clv, clv0 <= 1 - pol.first_bar_clv)
                else:
                    ok &= np.where(d > 0, c[:, b] > hi_prev[:, b], c[:, b] < lo_prev[:, b])
            conf_bar[ok] = b
            if hold == 0:
                lock_dir[ok], lock_bar[ok] = d[ok], b
            else:
                pend_dir[ok], pend_bar[ok] = d[ok], b
        prov = np.where(Db >= pol.prov_disp, 1, np.where(Db <= -pol.prov_disp, -1, 0))
        sd = np.where(lock_dir != 0, lock_dir, np.where(pend_dir != 0, pend_dir, prov))
        new = valid & (init_dir == 0) & (sd != 0)
        init_dir[new], init_bar[new] = sd[new], b
    rev_tau = _none(S)
    rev_dir = np.zeros(S, dtype=int)
    locked = lock_dir != 0
    if pol.allow_reversal and locked.any():
        sl = np.clip(lock_bar, 0, 74)
        lc = c[B.sess, sl]
        lhi, llo = cmax[B.sess, sl], cmin[B.sess, sl]
        bb = np.arange(75)[None, :]
        dd = lock_dir[:, None]
        with np.errstate(invalid="ignore", divide="ignore"):
            against = -dd * (c - lc[:, None]) / u[:, None]
        cond = (locked[:, None] & (bb > lock_bar[:, None]) & (bb <= pol.cutoff()) & (against >= pol.rev_disp)
                & ((-dd) * D > 0))
        if pol.rev_beyond_range:
            cond &= np.where(dd > 0, c < llo[:, None], c > lhi[:, None])
        has = cond.any(axis=1)
        first = cond.argmax(axis=1)
        rev_tau[has] = first[has]
        rev_dir[has] = -lock_dir[has]
    tau = np.where(locked, lock_bar, dl)
    return Decision(name or pol.name, tau, lock_dir, rev_tau, rev_dir, conf_bar, init_dir, init_bar)


# ---------------------------------------------------------------------- evaluation


def capture(B: Base, dec: Decision, H: int, adjusted: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """(captured move per session in u, committed mask); zero when no bias is committed before H."""
    com = B.elig & (dec.dir != 0) & (dec.tau < H)
    rv = com & (dec.rev_tau >= 0) & (dec.rev_tau < H)
    end1 = np.where(rv, dec.rev_tau, H)
    p_lock, p_end1, p_h = B.price(dec.tau), B.price(end1), B.c[:, H]
    with np.errstate(invalid="ignore"):
        s1 = (p_end1 - p_lock) / B.u
        s2 = (p_h - p_end1) / B.u
        if adjusted:
            s1 = s1 - B.drift(np.clip(dec.tau, -1, 74), end1)
            s2 = s2 - B.drift(np.clip(end1, -1, 74), np.full(B.S, H))
    cap = dec.dir * s1 + np.where(rv, dec.rev_dir * s2, 0.0)
    return np.where(com, cap, 0.0), com


def evaluate(B: Base, dec: Decision, H: int, p: OutcomeParams = OutcomeParams()) -> dict[str, np.ndarray]:
    """Decision-level scoring. The lock is scored from the lock close in the lock direction whether or not a
    reversal follows; a reversal is scored separately from its own close. Scoring the final state instead would
    credit the reversal option with hindsight: losing locks are reversed away, so the surviving locks look accurate
    (`final_hit`, kept only as a labelled survivorship-biased figure)."""
    com = B.elig & (dec.dir != 0) & (dec.tau < H)
    rv = com & (dec.rev_tau >= 0) & (dec.rev_tau < H)
    ldir = np.where(com, dec.dir, 0)
    ref_eval = np.minimum(dec.tau, H - 1)
    oc = outcome(B, ref_eval, H, p)
    pr = B.price(ref_eval)
    with np.errstate(invalid="ignore"):
        mv = (B.c[:, H] - pr) / B.u
        pr_rev = B.price(dec.rev_tau)
        rev_hit = rv & (np.sign(B.c[:, H] - pr_rev) == dec.rev_dir)
        final_hit = com & np.where(rv, rev_hit, np.sign(B.c[:, H] - pr) == ldir)
        credited = ldir * (B.c[:, H] - B.O) / B.u
    adj_final = ldir * (mv - B.drift(ref_eval, np.full(B.S, H)))
    hit = com & (np.sign(B.c[:, H] - pr) == ldir)
    pb = np.where(ldir > 0, B.pup[H][ref_eval + 1], B.pdn[H][ref_eval + 1])
    cap_adj, _ = capture(B, dec, H, True)
    cap_raw, _ = capture(B, dec, H, False)
    false_rev = rv & ~rev_hit
    return {"com": com, "rev": rv, "fdir": ldir, "ref": ref_eval, "hit": hit, "hit_ex": np.where(com, hit - pb, 0.0),
            "rev_hit": rev_hit, "final_hit": final_hit,
            "strong": com & (oc["dir3"] == ldir), "false_commit": com & (oc["dir3"] == -ldir),
            "dir3": oc["dir3"], "label": oc["label"], "adj_final": np.where(com, adj_final, 0.0),
            "cap_adj": cap_adj, "cap_raw": cap_raw, "credited": np.where(com, credited, 0.0),
            "rem_mfe": np.where(ldir > 0, oc["up"], oc["dn"]), "rem_mae": np.where(ldir > 0, oc["dn"], oc["up"]),
            "abstain": B.elig & ~com, "false_rev": false_rev, "tau": dec.tau}


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    if n <= 0:
        return None
    ph = k / n
    den = 1 + z * z / n
    mid = (ph + z * z / (2 * n)) / den
    half = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return [round(mid - half, 4), round(mid + half, 4)]


def _r(x, nd=4):
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


def summarize(B: Base, ev: dict[str, np.ndarray], sel: np.ndarray) -> dict[str, Any]:
    sel = sel & B.elig
    n = int(sel.sum())
    com = ev["com"] & sel
    k = int(com.sum())
    hits = int((ev["hit"] & com).sum())
    out: dict[str, Any] = {"sessions": n, "committed": k, "coverage": _r(k / n) if n else None,
                           "accuracy": _r(hits / k) if k else None, "accuracy_ci95": wilson(hits, k)}
    if k:
        out["strong_accuracy"] = _r((ev["strong"] & com).sum() / k)
        out["false_commitment_rate"] = _r((ev["false_commit"] & com).sum() / k)
        out["hit_excess_mean"] = _r(ev["hit_ex"][com].mean())
        bull, bear = com & (ev["fdir"] > 0), com & (ev["fdir"] < 0)
        out["bullish_calls"], out["bearish_calls"] = int(bull.sum()), int(bear.sum())
        out["bullish_precision"] = _r((ev["hit"] & bull).sum() / bull.sum()) if bull.any() else None
        out["bearish_precision"] = _r((ev["hit"] & bear).sum() / bear.sum()) if bear.any() else None
        out["mean_adj_move_committed_u"] = _r(ev["adj_final"][com].mean())
        out["captured_adj_committed_u"] = _r(ev["cap_adj"][com].mean())
        out["median_decision_bar"] = _r(float(np.median(ev["tau"][com])), 1)
        out["mean_decision_bar"] = _r(float(np.mean(ev["tau"][com])), 2)
        out["median_remaining_mfe_u"] = _r(float(np.nanmedian(ev["rem_mfe"][com])), 3)
        out["median_remaining_mae_u"] = _r(float(np.nanmedian(ev["rem_mae"][com])), 3)
        out["credited_from_open_accuracy"] = _r(float((ev["credited"][com] > 0).mean()))
        nrev = int((ev["rev"] & com).sum())
        rhits = int((ev["rev_hit"] & com).sum())
        out["reversals"] = nrev
        out["false_reversals"] = int((ev["false_rev"] & com).sum())
        out["reversal_accuracy"] = _r(rhits / nrev) if nrev else None
        out["reversal_accuracy_ci95"] = wilson(rhits, nrev)
        out["decision_accuracy_pooled"] = _r((hits + rhits) / (k + nrev))
        out["final_state_accuracy_survivorship_biased"] = _r(float((ev["final_hit"] & com).sum() / k))
    out["captured_adj_per_session_u"] = _r(ev["cap_adj"][sel].mean()) if n else None
    abst = ev["abstain"] & sel
    side = sel & (ev["dir3"] == 0)
    out["abstained"] = int(abst.sum())
    out["sideways_precision"] = _r((abst & side).sum() / abst.sum()) if abst.any() else None
    out["sideways_recall"] = _r((abst & side).sum() / side.sum()) if side.any() else None
    out["sideways_base_rate"] = _r(side.sum() / n) if n else None
    rec = []
    for cls in (1, -1, 0):
        t = sel & (ev["dir3"] == cls)
        if t.any():
            rec.append(float(((ev["fdir"] == cls) & t).sum() / t.sum()))
    out["balanced_accuracy"] = _r(float(np.mean(rec))) if rec else None
    return out


# ---------------------------------------------------------------------- model specifications and selection


def decision_from_spec(B: Base, spec: dict[str, Any], conf_scale: float = 1.0) -> Decision:
    kind = spec["kind"]
    if kind == "window":
        return window_model(B, int(spec["W"]), float(spec.get("dead", 0.0)), spec.get("name", ""))
    if kind == "first_confirm":
        return first_confirm_model(B)
    if kind == "orb":
        return orb_model(B, int(spec.get("or_bars", 6)), int(spec.get("deadline", 23)))
    if kind == "constant":
        return constant_model(B, int(spec["direction"]), spec.get("name", "CONST"))
    if kind == "policy":
        pol = OD.BiasPolicy.from_dict(spec["policy"])
        if conf_scale != 1.0:
            pol = replace(pol, conf_disp=pol.conf_disp * conf_scale,
                          regime_conf=None if pol.regime_conf is None else
                          tuple(x * conf_scale for x in pol.regime_conf))
        return run_policy(B, pol)
    raise ValueError(f"unknown model kind {kind!r}")


def objective(B: Base, dec: Decision, sel: np.ndarray) -> float:
    vals = [capture(B, dec, H)[0][sel].mean() for _n, H in HZ]
    return float(np.mean(vals))


def _disc_metrics(B: Base, dec: Decision, sel: np.ndarray) -> dict[str, Any]:
    out = {"objective_u": _r(objective(B, dec, sel))}
    for name, H in HZ:
        cap, com = capture(B, dec, H)
        com = com & sel
        hit = com & (np.sign(B.c[:, H] - B.price(np.minimum(dec.tau, H - 1))) == dec.dir)
        out[name] = {"coverage": _r(com.sum() / sel.sum()), "accuracy": _r(hit.sum() / com.sum()) if com.any() else None}
    lk = sel & (dec.dir != 0)
    out["median_lock_bar"] = _r(float(np.median(dec.tau[lk])), 1) if lk.any() else None
    return out


CONF_GRID = (0.5, 0.75, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0)
G_GRID = {"conf_disp": CONF_GRID, "require_break": (True, False), "min_eff": (0.0, 0.4, 0.6),
          "earliest_bar": (0, 1, 2), "lock_deadline_bar": (2, 5, 11, 23), "hold_bars": (0, 1)}
REV_GRID = {"rev_disp": (1.0, 1.5, 2.0, 3.0, 4.0), "rev_beyond_range": (True, False)}
CUTOFF_GRID = (5, 11, 17, 23, 32, 44)
DEAD_GRID = (0.0, 0.5, 1.0, 1.5, 2.0, 3.0)
WINDOWS = {"A": 1, "C": 2, "D": 3, "E": 4, "F": 6}
EARLINESS_DEADLINES = (0, 1, 2, 3, 5, 8, 11, 17, 23)


def _grid(g: dict[str, tuple]) -> list[dict[str, Any]]:
    keys = list(g)
    out = [{}]
    for k in keys:
        out = [{**o, k: v} for o in out for v in g[k]]
    return out


def select_models(B: Base) -> dict[str, Any]:
    """Every model parameter chosen on DISCOVERY sessions only (deterministic, first maximum in grid order)."""
    sel = B.disc
    log: dict[str, Any] = {"objective": "mean over 12:00 / 13:00 / close of the drift-adjusted movement captured per "
                                        "discovery session in u (0 when no bias is committed before the horizon)"}
    windows = {}
    for m, W in WINDOWS.items():
        scores = [objective(B, window_model(B, W, dz), sel) for dz in DEAD_GRID]
        windows[m] = {"W": W, "dead": DEAD_GRID[int(np.argmax(scores))],
                      "scores": {str(dz): _r(s) for dz, s in zip(DEAD_GRID, scores)}}
    log["windows"] = windows
    cands = []
    for g in _grid(G_GRID):
        if g["earliest_bar"] > g["lock_deadline_bar"] - g["hold_bars"]:
            continue
        pol = OD.BiasPolicy(name="G", **g)
        cands.append((objective(B, run_policy(B, pol), sel), pol))
    order = sorted(range(len(cands)), key=lambda i: -cands[i][0])
    G = cands[order[0]][1]
    log["g_candidates"] = len(cands)
    log["g_top"] = [{"policy": cands[i][1].describe(), **_disc_metrics(B, run_policy(B, cands[i][1]), sel)}
                    for i in order[:10]]
    rev = []
    for r in _grid(REV_GRID):
        for cut in (None,) + CUTOFF_GRID:
            pol = replace(G, name="H" if cut is None else "HC", allow_reversal=True, rev_cutoff_bar=cut, **r)
            rev.append((objective(B, run_policy(B, pol), sel), pol))
    H = max((x for x in rev if x[1].rev_cutoff_bar is None), key=lambda x: x[0])[1]
    HC = max((x for x in rev if x[1].rev_cutoff_bar is not None), key=lambda x: x[0])[1]
    log["reversal_grid"] = [{"rev_disp": p.rev_disp, "rev_beyond_range": p.rev_beyond_range,
                             "rev_cutoff_bar": p.rev_cutoff_bar, "objective_u": _r(s)} for s, p in rev]
    base_rev = H if objective(B, run_policy(B, H), sel) >= objective(B, run_policy(B, HC), sel) else HC
    rc = []
    for ri in range(3):
        rs = sel & (B.regime == ri)
        scores = [objective(B, run_policy(B, replace(base_rev, conf_disp=cd)), rs) for cd in CONF_GRID]
        rc.append(CONF_GRID[int(np.argmax(scores))])
        log.setdefault("regime_scores", {})[OD.REGIMES[ri]] = {str(cd): _r(s) for cd, s in zip(CONF_GRID, scores)}
    I = replace(base_rev, name="I", regime_conf=tuple(rc))
    early = []
    for dl in EARLINESS_DEADLINES:
        best = None
        for g in _grid({"conf_disp": CONF_GRID, "require_break": (True, False), "min_eff": (0.0, 0.4, 0.6),
                        "hold_bars": (0, 1)}):
            if g["hold_bars"] > dl:
                continue
            pol = OD.BiasPolicy(name=f"G_DL{dl}", earliest_bar=0, lock_deadline_bar=dl, **g)
            s = objective(B, run_policy(B, pol), sel)
            if best is None or s > best[0]:
                best = (s, pol)
        early.append(best[1].describe())
    log["earliness_policies"] = early
    return {"G": G.describe(), "H": H.describe(), "HC": HC.describe(), "I": I.describe(),
            "I_base": base_rev.name, "windows": {m: {"W": w["W"], "dead": w["dead"]} for m, w in windows.items()},
            "log": log}


def model_specs(selection: dict[str, Any]) -> dict[str, dict[str, Any]]:
    w = selection["windows"]
    specs: dict[str, dict[str, Any]] = {
        "A": {"kind": "window", "W": 1, "dead": 0.0, "name": "A"},
        "B": {"kind": "first_confirm"},
        "C": {"kind": "window", "W": 2, "dead": 0.0, "name": "C"},
        "D": {"kind": "window", "W": 3, "dead": 0.0, "name": "D"},
        "E": {"kind": "window", "W": 4, "dead": 0.0, "name": "E"},
        "F": {"kind": "window", "W": 6, "dead": 0.0, "name": "F"},
        "G": {"kind": "policy", "policy": selection["G"]},
        "H": {"kind": "policy", "policy": selection["H"]},
        "HC": {"kind": "policy", "policy": selection["HC"]},
        "I": {"kind": "policy", "policy": selection["I"]},
        "ORB30": {"kind": "orb", "or_bars": 6, "deadline": 23},
        "MAJORITY": {"kind": "constant", "direction": None, "name": "MAJORITY"},
        "ALWAYS_SIDEWAYS": {"kind": "constant", "direction": 0, "name": "ALWAYS_SIDEWAYS"},
    }
    for m, x in w.items():
        specs[f"{m}*"] = {"kind": "window", "W": x["W"], "dead": x["dead"], "name": f"{m}*"}
    return specs


MODEL_TEXT = {
    "A": "first 5-minute candle direction", "B": "first candle plus second-candle confirmation",
    "C": "first 10 minutes direction", "D": "first 15 minutes direction", "E": "first 20 minutes direction",
    "F": "first 30 minutes direction", "G": "dynamic confirmation with early lock (no reversal)",
    "H": "dynamic confirmation with one reversal (any time)",
    "HC": "dynamic confirmation with one reversal before a discovered cutoff",
    "I": "dynamic confirmation, one reversal, volatility-aware thresholds",
    "ORB30": "simple 30-minute opening-range breakout baseline", "MAJORITY": "historical majority-direction baseline",
    "ALWAYS_SIDEWAYS": "always-sideways baseline",
}


# ---------------------------------------------------------------------- features


def features(B: Base) -> dict[str, tuple[np.ndarray, int, str | None]]:
    """name -> (x per session, decision bar tau, orientation) ; all values known at the close of bar tau."""
    cached = getattr(B, "_features", None)
    if cached is not None:
        return cached
    f, c, h, l, o, u = B.f, B.c, B.h, B.l, B.f.o, B.u  # noqa: E741
    with np.errstate(invalid="ignore", divide="ignore"):
        body0, rng0 = c[:, 0] - o[:, 0], h[:, 0] - l[:, 0]
        d0 = np.sign(body0)
        clv0 = np.where(rng0 > 0, (c[:, 0] - l[:, 0]) / rng0, 0.5)
        uw0 = h[:, 0] - np.maximum(o[:, 0], c[:, 0])
        lw0 = np.minimum(o[:, 0], c[:, 0]) - l[:, 0]
        rng1 = h[:, 1] - l[:, 1]
        gap_u = (B.O - B.pc) / u
        gap_pct = (B.O / B.pc - 1) * 100
        s3 = np.sign(c[:, 2] - B.O)
        colour = np.sign(c[:, :3] - o[:, :3])
        prev_dir = np.sign(B.pc - f.prev(f.o[:, 0]))
        prev_clv = np.where(B.pdh > B.pdl, (B.pc - B.pdl) / (B.pdh - B.pdl), 0.5)
        prev_rank = f.trailing_rank(f.prev(f.s_range_pct), 250)
        r0u = rng0 / u
    big_cut = float(np.median(r0u[B.disc]))
    gap_big = np.abs(gap_pct) >= GAP_CUT_PCT
    vr = f.vol_regime
    out: dict[str, tuple[np.ndarray, int, str | None]] = {
        "FC_DIRECTION": (d0, 0, None),
        "FC_BODY_U": (body0 / u, 0, None),
        "FC_CLOSE_LOCATION": (clv0 - 0.5, 0, None),
        "FC_BODY_RATIO": (np.where(rng0 > 0, body0 / np.where(rng0 > 0, rng0, 1), 0.0), 0, None),
        "FC_UPPER_WICK_U": (uw0 / u, 0, None),
        "FC_LOWER_WICK_U": (lw0 / u, 0, None),
        "FC_RANGE_DIR_U": (d0 * r0u, 0, None),
        "GAP_U": (gap_u, 0, None),
        "B1_CONTINUATION": (np.where(d0 > 0, c[:, 1] > h[:, 0], c[:, 1] < l[:, 0]).astype(float), 1, "d0"),
        "B1_FAILURE": (np.where(d0 > 0, c[:, 1] < l[:, 0], c[:, 1] > h[:, 0]).astype(float), 1, "d0"),
        "B1_PIERCE_REJECT": (np.where(d0 > 0, (h[:, 1] > h[:, 0]) & (c[:, 1] <= h[:, 0]),
                                      (l[:, 1] < l[:, 0]) & (c[:, 1] >= l[:, 0])).astype(float), 1, "d0"),
        "B2_CONSECUTIVE": ((colour == d0[:, None]).sum(axis=1).astype(float), 2, "d0"),
        "B1_RANGE_EXPANSION": (np.where((rng0 > 0) & (rng1 > 0), np.log(np.where(rng1 > 0, rng1, 1)
                                                                          / np.where(rng0 > 0, rng0, 1)), np.nan),
                               1, "d0"),
        "B1_REJECTION_WICK_U": (np.where(d0 > 0, h[:, 1] - np.maximum(o[:, 1], c[:, 1]),
                                         np.minimum(o[:, 1], c[:, 1]) - l[:, 1]) / u, 1, "d0"),
        "B2_OR10_ACCEPT": (np.where(d0 > 0, c[:, 2] > h[:, :2].max(axis=1), c[:, 2] < l[:, :2].min(axis=1))
                           .astype(float), 2, "d0"),
        "CTX_GAP_ALIGNED": ((gap_big & (np.sign(gap_pct) == s3)).astype(float), 2, "s3"),
        "CTX_GAP_OPPOSED": ((gap_big & (np.sign(gap_pct) == -s3)).astype(float), 2, "s3"),
        "CTX_PREV_DIR_ALIGNED": ((prev_dir == s3).astype(float), 2, "s3"),
        "CTX_OPEN_OUTSIDE_ALIGNED": ((((B.O > B.pdh) & (s3 > 0)) | ((B.O < B.pdl) & (s3 < 0))).astype(float), 2,
                                     "s3"),
        "CTX_HIGH_VOL": ((vr == "HIGH").astype(float), 2, "s3"),
        "CTX_LARGE_FIRST_CANDLE": ((r0u >= big_cut).astype(float), 2, "s3"),
        "CTX_PREV_RANGE_WIDE": (np.where(np.isfinite(prev_rank), (prev_rank >= 2 / 3).astype(float), np.nan), 2,
                                "s3"),
        "CTX_PREV_CLOSE_LOC_ALIGNED": ((s3 * (prev_clv - 0.5) > 0).astype(float), 2, "s3"),
    }
    out["_d0"], out["_s3"] = (d0, 0, None), (s3, 2, None)
    B._features = out
    return out


FEATURE_TEXT = {
    "FC_DIRECTION": "first-candle direction (+1 / -1)", "FC_BODY_U": "first-candle signed body (u)",
    "FC_CLOSE_LOCATION": "first-candle close location minus 0.5", "FC_BODY_RATIO": "first-candle signed body / range",
    "FC_UPPER_WICK_U": "first-candle upper wick (u)", "FC_LOWER_WICK_U": "first-candle lower wick (u)",
    "FC_RANGE_DIR_U": "first-candle range (u) signed by its direction", "GAP_U": "opening gap (u)",
    "B1_CONTINUATION": "second candle closes beyond the first candle's extreme in its direction",
    "B1_FAILURE": "second candle closes beyond the first candle's opposite extreme",
    "B1_PIERCE_REJECT": "second candle pierces the first candle's extreme but closes back inside (failed breakout)",
    "B2_CONSECUTIVE": "number of the first three candles in the first candle's colour",
    "B1_RANGE_EXPANSION": "log(second-candle range / first-candle range)",
    "B1_REJECTION_WICK_U": "second-candle rejection wick against the first candle's direction (u)",
    "B2_OR10_ACCEPT": "third candle closes beyond the 10-minute opening range in the first candle's direction",
    "CTX_GAP_ALIGNED": "gap of at least 0.25% in the 15-minute direction",
    "CTX_GAP_OPPOSED": "gap of at least 0.25% against the 15-minute direction",
    "CTX_PREV_DIR_ALIGNED": "previous session closed in the 15-minute direction",
    "CTX_OPEN_OUTSIDE_ALIGNED": "open beyond PDH (bullish) / PDL (bearish) in the 15-minute direction",
    "CTX_HIGH_VOL": "high volatility regime (M3.3 20-day rank > 2/3)",
    "CTX_LARGE_FIRST_CANDLE": "first-candle range above the discovery median (u)",
    "CTX_PREV_RANGE_WIDE": "previous-session range in the top third of the trailing 250 sessions",
    "CTX_PREV_CLOSE_LOC_ALIGNED": "previous session closed in its half on the 15-minute direction side",
}


def feature_relation(B: Base, name: str, H: int) -> RelationDef:
    fx = features(B)
    x, tau, orient = fx[name]
    o = np.ones(B.S) if orient is None else fx["_" + orient][0]
    with np.errstate(invalid="ignore"):
        y = o * ((B.c[:, H] - B.c[:, tau]) / B.u - B.drift(np.full(B.S, tau), np.full(B.S, H)))
    keep = B.elig & np.isfinite(x) & np.isfinite(y) & (o != 0)
    return RelationDef(y=y[keep], x=np.asarray(x, dtype=float)[keep], session=B.sess[keep], se=SE_HAC, unit="session",
                       x_label=FEATURE_TEXT[name], y_label=f"drift-adjusted move to {_hn(H)} (u)")


def _hn(H: int) -> str:
    return {v: k for k, v in HZ}[H]


# ---------------------------------------------------------------------- builders


def _cached_decision(f: MarketFrame, ctx: Context, spec: dict[str, Any], conf_scale: float = 1.0) -> Decision:
    B = base(f, ctx)
    key = ("m36_dec", LV._fhash(f), json.dumps(spec, sort_keys=True), conf_scale)
    if key not in ctx.cache:
        sp = dict(spec)
        if sp["kind"] == "constant" and sp.get("direction") is None:
            sp["direction"] = B.maj_dir
        ctx.cache[key] = decision_from_spec(B, sp, conf_scale)
    return ctx.cache[key]


@builder("m36_model")
def b_model(f, ctx, p):
    B = base(f, ctx)
    H = OD.HORIZON_BAR[p["horizon"]]
    dec = _cached_decision(f, ctx, p["spec"], float(p.get("conf_scale", 1.0)))
    ev = evaluate(B, dec, H)
    com = ev["com"]
    y = ev["cap_adj"] if p["metric"] == "CAPTURE" else ev["hit_ex"]
    return RelationDef(y=y[com], session=B.sess[com], se=SE_HAC, unit="session", mu0=0.0,
                       extra={"coverage": float(com[B.elig].mean()), "accuracy": float(ev["hit"][com].mean())
                              if com.any() else None})


@builder("m36_compare")
def b_compare(f, ctx, p):
    B = base(f, ctx)
    H = OD.HORIZON_BAR[p["horizon"]]
    sc = float(p.get("conf_scale", 1.0))
    a, _ = capture(B, _cached_decision(f, ctx, p["a"], sc), H)
    b, _ = capture(B, _cached_decision(f, ctx, p["b"], sc if p["b"]["kind"] == "policy" else 1.0), H)
    keep = B.elig
    return RelationDef(y=(a - b)[keep], session=B.sess[keep], se=SE_HAC, unit="session", mu0=0.0)


@builder("m36_reversal")
def b_reversal(f, ctx, p):
    B = base(f, ctx)
    H = OD.HORIZON_BAR[p["horizon"]]
    dec = _cached_decision(f, ctx, p["spec"], float(p.get("conf_scale", 1.0)))
    rv = B.elig & (dec.dir != 0) & (dec.rev_tau >= 0) & (dec.rev_tau < H)
    with np.errstate(invalid="ignore"):
        y = dec.rev_dir * ((B.c[:, H] - B.price(dec.rev_tau)) / B.u
                           - B.drift(np.clip(dec.rev_tau, -1, 74), np.full(B.S, H)))
    return RelationDef(y=y[rv], session=B.sess[rv], se=SE_HAC, unit="reversal", mu0=0.0)


@builder("m36_feature")
def b_feature(f, ctx, p):
    return feature_relation(base(f, ctx), p["feature"], OD.HORIZON_BAR[p["horizon"]])


# ---------------------------------------------------------------------- hypotheses


def _spec(hid: str, domain: str, title: str, bld: str, params: dict[str, Any], motivation: str, y_label: str,
          x_label: str = "", fixed_sign: int | None = None, sensitivity: tuple = ()) -> HypothesisSpec:
    if x_label:
        statement = f"{title}: {x_label} predicts {y_label} with a consistent slope sign out of sample."
        null = "The slope of the outcome on the predictor is zero."
    else:
        statement = (f"{title}: the mean of {y_label} is positive" if fixed_sign == 1 else
                     f"{title}: the mean of {y_label} differs from 0 in the direction fixed on discovery data") + "."
        null = "The mean of the outcome is zero (null value: 0)."
    return HypothesisSpec(
        hypothesis_id=hid, title=title, domain=domain, origin=ORIGIN_PRESPECIFIED, kind=KIND_RELATION,
        claim=CLAIM_RELATION, motivation=motivation, statement=statement, null_hypothesis=null,
        measurement=(f"One observation per session ({'predictor: ' + x_label + '; ' if x_label else ''}outcome: "
                     f"{y_label}); Newey-West HAC standard errors over the session series; outcomes measured from the "
                     "decision close to the horizon close (never earlier)."),
        builder=bld, params=dict(params), variables=tuple(v for v in (x_label, y_label) if v),
        sample_requirements={"discovery": 100, "confirmation": 100, "holdout": 100}, sensitivity=tuple(sensitivity),
        fixed_sign=fixed_sign, prior_expectation="none (measured, not assumed)")


MODEL_HYP = ("A", "B", "C", "D", "E", "F", "G", "H", "HC", "I", "ORB30")
COMPARISONS = (("G", "A"), ("G", "F"), ("H", "G"), ("HC", "G"), ("I", "I_BASE"))
FEATURE_HORIZONS = ("NOON", "CLOSE")


def prespecified_m36(selection: dict[str, Any]) -> list[HypothesisSpec]:
    specs: list[HypothesisSpec] = []
    ms = model_specs(selection)
    cnt: dict[str, int] = {}

    def nid(p: str) -> str:
        cnt[p] = cnt.get(p, 0) + 1
        return f"{p}{cnt[p]:02d}"

    conf_sens = ({"conf_scale": 0.75}, {"conf_scale": 1.25})
    for name in sorted(k for k in FEATURE_TEXT if k.startswith(("FC_", "GAP"))):
        for hz in FEATURE_HORIZONS:
            specs.append(_spec(nid("RF"), "R", f"{FEATURE_TEXT[name]} -> move from 09:20 to {hz}", "m36_feature",
                               {"feature": name, "horizon": hz},
                               "M3.6 Workstream B: does the first 5-minute candle carry information about the "
                               "subsequent move (measured from its close)?", f"drift-adjusted move to {hz} (u)",
                               x_label=FEATURE_TEXT[name]))
    for name in sorted(k for k in FEATURE_TEXT if k.startswith(("B1_", "B2_"))):
        for hz in FEATURE_HORIZONS:
            specs.append(_spec(nid("RC"), "R", f"{FEATURE_TEXT[name]} -> first-candle-oriented move to {hz}",
                               "m36_feature", {"feature": name, "horizon": hz},
                               "M3.6 Workstream B: does subsequent-candle behaviour confirm or reject the first "
                               "candle's direction?", f"move to {hz} oriented by the first candle (u)",
                               x_label=FEATURE_TEXT[name]))
    for name in sorted(k for k in FEATURE_TEXT if k.startswith("CTX_")):
        for hz in FEATURE_HORIZONS:
            specs.append(_spec(nid("RX"), "R", f"Context: {FEATURE_TEXT[name]} -> 15-minute-direction move to {hz}",
                               "m36_feature", {"feature": name, "horizon": hz},
                               "M3.6 Workstream B section 9: does the opening context change how informative the "
                               "15-minute direction is?", f"move to {hz} oriented by the 15-minute direction (u)",
                               x_label=FEATURE_TEXT[name]))
    for m in MODEL_HYP:
        sens = conf_sens if ms[m]["kind"] == "policy" else ()
        for hz in HZ_NAMES:
            for metric, ytxt in (("CAPTURE", "drift-adjusted movement captured from the decision"),
                                 ("HIT_EXCESS", "lock-decision accuracy (scored from the lock close, whether or not "
                                                "a reversal follows) minus the unconditional frequency of that "
                                                "direction from the same bar")):
                dom = "R" if m in ("A", "C", "D", "E", "F") else "S"
                specs.append(_spec(nid("RW" if dom == "R" else "SM"), dom,
                                   f"Model {m} ({MODEL_TEXT[m]}): "
                                   f"{'captured movement' if metric == 'CAPTURE' else 'lock-decision hit excess'} "
                                   f"to {hz}", "m36_model",
                                   {"model": m, "spec": ms[m], "horizon": hz, "metric": metric},
                                   "M3.6 Workstreams A / C / F: does the model identify the direction of the move that "
                                   "follows its decision, on committed sessions?", f"{ytxt} to {hz} (u or share)",
                                   fixed_sign=1, sensitivity=sens))
    base_name = selection["I_base"]
    for a, b in COMPARISONS:
        sb = ms[base_name] if b == "I_BASE" else ms[b]
        btxt = base_name if b == "I_BASE" else b
        for hz in HZ_NAMES:
            specs.append(_spec(nid("SX"), "S", f"Model {a} captures more than model {btxt} by {hz}", "m36_compare",
                               {"a": ms[a], "b": sb, "horizon": hz, "a_name": a, "b_name": btxt},
                               "M3.6 Workstreams D / F: paired comparison on identical sessions (zero when a model "
                               "commits no bias).", f"per-session capture of {a} minus {btxt} (u)", fixed_sign=1,
                               sensitivity=conf_sens if ms[a]["kind"] == "policy" else ()))
    for m in ("H", "HC"):
        for hz in HZ_NAMES:
            specs.append(_spec(nid("SR"), "S", f"Model {m}: the revised direction after a reversal is right by {hz}",
                               "m36_reversal", {"spec": ms[m], "horizon": hz, "model": m},
                               "M3.6 Workstream D: when the one permitted reversal fires, does the new direction "
                               "hold?", f"drift-adjusted move from the reversal close to {hz} in the new direction (u)",
                               fixed_sign=1, sensitivity=conf_sens))
    return specs


# ---------------------------------------------------------------------- descriptive analyses


PERIODS3 = ("DISCOVERY", "CONFIRMATION", "HOLDOUT")


def _period_masks(B: Base, periods: Periods) -> dict[str, np.ndarray]:
    pc = periods.code(B.sess)
    out = {n: B.elig & (pc == k) for k, n in enumerate(PERIODS3)}
    out["PRE_HOLDOUT"] = B.elig & (pc < 2)
    out["ALL"] = B.elig.copy()
    return out


def _decisions(B: Base, selection: dict[str, Any]) -> dict[str, Decision]:
    out = {}
    for name, sp in model_specs(selection).items():
        sp = dict(sp)
        if sp["kind"] == "constant" and sp.get("direction") is None:
            sp["direction"] = B.maj_dir
        out[name] = decision_from_spec(B, sp)
    return out


def _label_table(B: Base, masks, p: OutcomeParams = OutcomeParams()) -> dict[str, Any]:
    out = {}
    for name, H in HZ:
        oc = outcome(B, np.full(B.S, -1), H, p)
        out[name] = {}
        for pn in ("DISCOVERY", "CONFIRMATION", "HOLDOUT", "ALL"):
            m = masks[pn]
            out[name][pn] = {lab: _r((oc["label"][m] == lab).mean()) for lab in LABELS}
            out[name][pn]["n"] = int(m.sum())
            out[name][pn]["reversal_up_share"] = _r(((oc["label"] == LABELS[3]) & (oc["N"] > 0))[m].mean())
    return out


def _bucket_table(B: Base, dec: Decision, mask: np.ndarray) -> dict[str, Any]:
    out = {}
    for name, H in HZ:
        ev = evaluate(B, dec, H)
        rows = {}
        for lab, a, b in LOCK_BUCKETS:
            m = mask & ev["com"] & (dec.tau >= a) & (dec.tau <= b)
            k = int(m.sum())
            hits = int((ev["hit"] & m).sum())
            rows[lab] = {"n": k, "accuracy": _r(hits / k) if k else None, "ci95": wilson(hits, k),
                         "mean_adj_u": _r(ev["adj_final"][m].mean()) if k else None,
                         "median_remaining_mfe_u": _r(float(np.nanmedian(ev["rem_mfe"][m])), 3) if k else None,
                         "median_remaining_mae_u": _r(float(np.nanmedian(ev["rem_mae"][m])), 3) if k else None}
        out[name] = rows
    lk = mask & (dec.dir != 0)
    hist = {lab: int((lk & (dec.tau >= a) & (dec.tau <= b)).sum()) for lab, a, b in LOCK_BUCKETS}
    hist["no_bias"] = int((mask & (dec.dir == 0)).sum())
    return {"by_horizon": out, "lock_histogram": hist,
            "first_provisional_median_bar": _r(float(np.median(dec.init_bar[mask & (dec.init_bar >= 0)])), 1)
            if dec.init_bar is not None and (mask & (dec.init_bar >= 0)).any() else None,
            "confirm_median_bar": _r(float(np.median(dec.confirm[lk]))) if dec.confirm is not None and lk.any() else None}


def _reversal_table(B: Base, decs: dict[str, Decision], masks) -> dict[str, Any]:
    out = {}
    for m in ("H", "HC", "I"):
        d = decs[m]
        out[m] = {}
        for pn in ("DISCOVERY", "CONFIRMATION", "HOLDOUT"):
            mk = masks[pn]
            locks = mk & (d.dir != 0)
            row = {"locks": int(locks.sum())}
            for name, H in HZ:
                rv = locks & (d.rev_tau >= 0) & (d.rev_tau < H)
                ch, _ = capture(B, d, H)
                cg, _ = capture(B, decs["G"], H)
                with np.errstate(invalid="ignore"):
                    newdir = d.rev_dir * (B.c[:, H] - B.price(d.rev_tau))
                k = int(rv.sum())
                row[name] = {"reversals": k, "reversal_rate": _r(k / locks.sum()) if locks.any() else None,
                             "false_reversal_rate": _r(float((newdir[rv] < 0).mean())) if k else None,
                             "median_reversal_bar": _r(float(np.median(d.rev_tau[rv])), 1) if k else None,
                             "benefit_per_reversal_u": _r(float((ch - cg)[rv].mean())) if k and m != "I" else None,
                             "share_reversals_improving": _r(float(((ch - cg)[rv] > 0).mean())) if k and m != "I"
                             else None,
                             "damage_when_wrong_u": _r(float((ch - cg)[rv & (newdir < 0)].mean()))
                             if (rv & (newdir < 0)).any() and m != "I" else None,
                             "benefit_per_session_u": _r(float((ch - cg)[mk].mean())) if m != "I" else None}
            out[m][pn] = row
    return out


def _combination_table(B: Base, masks) -> list[dict[str, Any]]:
    fx = features(B)
    d0 = fx["_d0"][0]
    c, h, l = B.c, B.h, B.l  # noqa: E741
    beh = np.where(np.where(d0 > 0, c[:, 1] > h[:, 0], c[:, 1] < l[:, 0]), "CONTINUE",
                   np.where(np.where(d0 > 0, c[:, 1] < l[:, 0], c[:, 1] > h[:, 0]), "FAIL",
                            np.where(np.sign(c[:, 1] - B.f.o[:, 1]) == d0, "INSIDE_WITH", "INSIDE_AGAINST")))
    with np.errstate(invalid="ignore"):
        gp = (B.O / B.pc - 1) * 100
    gap = np.where(np.abs(gp) < GAP_CUT_PCT, "FLAT", np.where(np.sign(gp) == d0, "GAP_WITH", "GAP_AGAINST"))
    rows = []
    for dn, dv in (("BULL", 1), ("BEAR", -1)):
        for bh in ("CONTINUE", "INSIDE_WITH", "INSIDE_AGAINST", "FAIL"):
            for gc in ("ALL", "GAP_WITH", "FLAT", "GAP_AGAINST"):
                sel = (d0 == dv) & (beh == bh) & ((gap == gc) if gc != "ALL" else True)
                row = {"first_candle": dn, "second_candle": bh, "gap": gc}
                for pn in ("DISCOVERY", "HOLDOUT"):
                    m = sel & masks[pn]
                    cell = {"n": int(m.sum())}
                    for hn, H in (("NOON", 32), ("CLOSE", 74)):
                        with np.errstate(invalid="ignore"):
                            mv = dv * ((B.c[:, H] - B.c[:, 1]) / B.u - B.drift(np.full(B.S, 1), np.full(B.S, H)))
                            raw = dv * (B.c[:, H] - B.c[:, 1])
                        cell[hn] = {"continuation_share": _r(float((raw[m] > 0).mean())) if m.any() else None,
                                    "mean_adj_u": _r(float(mv[m].mean())) if m.any() else None}
                    row[pn] = cell
                rows.append(row)
    return rows


def _first_candle_table(B: Base, masks) -> dict[str, Any]:
    fx = features(B)
    d0 = fx["_d0"][0]
    clv = fx["FC_CLOSE_LOCATION"][0] + 0.5
    body = np.abs(fx["FC_BODY_U"][0])
    cuts = [float(x) for x in np.quantile(body[B.disc], [1 / 3, 2 / 3])]
    size = np.where(body < cuts[0], "SMALL", np.where(body < cuts[1], "MEDIUM", "LARGE"))
    loc = np.where(clv >= 0.7, "CLOSE_HIGH", np.where(clv <= 0.3, "CLOSE_LOW", "CLOSE_MID"))
    day = outcome(B, np.full(B.S, -1), 74)["dir3"]
    out: dict[str, Any] = {"body_size_cuts_u": cuts, "cells": []}
    for dn, dv in (("BULL", 1), ("BEAR", -1)):
        for kind, arr, vals in (("ALL", None, ("ALL",)), ("SIZE", size, ("SMALL", "MEDIUM", "LARGE")),
                                ("CLOSE_LOCATION", loc, ("CLOSE_HIGH", "CLOSE_MID", "CLOSE_LOW"))):
            for v in vals:
                sel = (d0 == dv) & ((arr == v) if arr is not None else True)
                row = {"first_candle": dn, "split": kind, "value": v}
                for pn in ("DISCOVERY", "HOLDOUT"):
                    m = sel & masks[pn]
                    cell = {"n": int(m.sum())}
                    for hn, H in HZ:
                        with np.errstate(invalid="ignore"):
                            raw = dv * (B.c[:, H] - B.c[:, 0])
                            mv = dv * ((B.c[:, H] - B.c[:, 0]) / B.u - B.drift(np.zeros(B.S, dtype=int),
                                                                                np.full(B.S, H)))
                        cell[hn] = {"same_direction_share": _r(float((raw[m] > 0).mean())) if m.any() else None,
                                    "mean_adj_u": _r(float(mv[m].mean())) if m.any() else None}
                    cell["day_label_same_direction_share"] = _r(float((day[m] == dv).mean())) if m.any() else None
                    cell["day_label_opposite_share"] = _r(float((day[m] == -dv).mean())) if m.any() else None
                    row[pn] = cell
                out["cells"].append(row)
    for pn in ("DISCOVERY", "HOLDOUT"):
        m = masks[pn]
        out.setdefault("base_day_label", {})[pn] = {"bull": _r(float((day[m] == 1).mean())),
                                                    "bear": _r(float((day[m] == -1).mean())),
                                                    "sideways": _r(float((day[m] == 0).mean())),
                                                    "unclear": _r(float((day[m] == UNCLEAR).mean()))}
    return out


def _context_table(B: Base, decs: dict[str, Decision], masks) -> dict[str, Any]:
    fx = features(B)
    out = {}
    D = decs["D"]
    for name in (k for k in FEATURE_TEXT if k.startswith("CTX_")):
        x = fx[name][0]
        out[name] = {}
        for pn in ("DISCOVERY", "HOLDOUT"):
            out[name][pn] = {}
            for hn, H in (("NOON", 32), ("CLOSE", 74)):
                ev = evaluate(B, D, H)
                cell = {}
                for v, lab in ((1.0, "context"), (0.0, "no_context")):
                    m = masks[pn] & ev["com"] & (x == v)
                    k = int(m.sum())
                    hits = int((ev["hit"] & m).sum())
                    cell[lab] = {"n": k, "accuracy": _r(hits / k) if k else None, "ci95": wilson(hits, k),
                                 "mean_adj_u": _r(float(ev["adj_final"][m].mean())) if k else None}
                out[name][pn][hn] = cell
    return out


def _robustness(B: Base, decs: dict[str, Decision], names) -> dict[str, Any]:
    yrs = B.f.year
    out: dict[str, Any] = {"by_year": {}, "by_vol_regime": {}, "by_unit_regime": {}}
    for m in names:
        d = decs[m]
        evs = {hn: evaluate(B, d, H) for hn, H in HZ}
        out["by_year"][m] = {}
        for y in sorted(set(yrs[B.elig].tolist())):
            sel = B.elig & (yrs == y)
            out["by_year"][m][int(y)] = {hn: {k: v for k, v in summarize(B, evs[hn], sel).items()
                                              if k in ("sessions", "coverage", "accuracy", "captured_adj_per_session_u")}
                                         for hn in ("13:00", "CLOSE")}
        out["by_vol_regime"][m] = {}
        for r in ("LOW", "MID", "HIGH"):
            sel = B.elig & (B.f.vol_regime == r)
            out["by_vol_regime"][m][r] = {hn: {k: v for k, v in summarize(B, evs[hn], sel).items()
                                               if k in ("sessions", "coverage", "accuracy", "accuracy_ci95",
                                                        "captured_adj_per_session_u")} for hn in HZ_NAMES}
        out["by_unit_regime"][m] = {}
        for ri, r in enumerate(OD.REGIMES):
            sel = B.elig & (B.regime == ri)
            out["by_unit_regime"][m][r] = {hn: {k: v for k, v in summarize(B, evs[hn], sel).items()
                                                if k in ("sessions", "coverage", "accuracy", "accuracy_ci95",
                                                         "captured_adj_per_session_u")} for hn in HZ_NAMES}
    return out


def descriptive_m36(f: MarketFrame, ctx: Context, periods: Periods, selection: dict[str, Any]) -> dict[str, Any]:
    B = base(f, ctx)
    masks = _period_masks(B, periods)
    decs = _decisions(B, selection)
    models = {}
    for name, d in decs.items():
        models[name] = {}
        for hn, H in HZ:
            ev = evaluate(B, d, H)
            models[name][hn] = {pn: summarize(B, ev, masks[pn]) for pn in ("DISCOVERY", "CONFIRMATION", "HOLDOUT",
                                                                         "PRE_HOLDOUT", "ALL")}
    sens = {}
    for v in OUTCOME_SENS:
        p = OutcomeParams(**v)
        key = ",".join(f"{k}={x}" for k, x in v.items())
        sens[key] = {"labels_from_open": _label_table(B, masks, p),
                     "strong_accuracy_holdout": {m: {hn: summarize(B, evaluate(B, decs[m], H, p), masks["HOLDOUT"])
                                                     .get("strong_accuracy") for hn, H in HZ}
                                                 for m in ("A", "D", "F", "G", selection["I_base"], "I")}}
    early = []
    for pd in selection["log"]["earliness_policies"]:
        d = run_policy(B, OD.BiasPolicy.from_dict(pd))
        row = {"policy": pd}
        for hn, H in HZ:
            ev = evaluate(B, d, H)
            row[hn] = {pn: {k: v for k, v in summarize(B, ev, masks[pn]).items()
                            if k in ("coverage", "accuracy", "accuracy_ci95", "captured_adj_per_session_u",
                                     "median_remaining_mfe_u", "median_decision_bar", "false_commitment_rate")}
                       for pn in ("DISCOVERY", "CONFIRMATION", "HOLDOUT")}
        early.append(row)
    top = []
    for row in selection["log"]["g_top"]:
        d = run_policy(B, OD.BiasPolicy.from_dict(row["policy"]))
        top.append({"policy": row["policy"], "discovery": {k: v for k, v in row.items() if k != "policy"},
                    "confirmation": {hn: {k: v for k, v in summarize(B, evaluate(B, d, H), masks["CONFIRMATION"])
                                          .items() if k in ("coverage", "accuracy", "captured_adj_per_session_u")}
                                     for hn, H in HZ}})
    locks = {m: {pn: _bucket_table(B, decs[m], masks[pn]) for pn in ("PRE_HOLDOUT", "HOLDOUT")}
             for m in ("G", "H", "HC", "I")}
    return {
        "methodology": {"program": M36_PROGRAM_VERSION, "outcome_version": OUTCOME_VERSION,
                        "core_version": OD.OPENING_DIRECTION_VERSION, "outcome_definitions": outcome_description(),
                        "outcome_params": asdict(OutcomeParams()), "outcome_sensitivity": list(OUTCOME_SENS),
                        "horizons": {n: {"bar": H, "close_time": OD.bar_close_time(H)} for n, H in HZ},
                        "models": MODEL_TEXT, "selection_objective": selection["log"]["objective"],
                        "grids": {"G": {k: list(v) for k, v in G_GRID.items()},
                                  "reversal": {k: list(v) for k, v in REV_GRID.items()},
                                  "cutoffs": list(CUTOFF_GRID), "dead_zone": list(DEAD_GRID)},
                        "base": B.describe()},
        "selection": {k: v for k, v in selection.items() if k != "log"},
        "selection_log": {k: v for k, v in selection["log"].items() if k not in ("g_top", "earliness_policies")},
        "labels_from_open": _label_table(B, masks),
        "label_sensitivity": sens,
        "models": models,
        "first_candle": _first_candle_table(B, masks),
        "combinations": _combination_table(B, masks),
        "context": _context_table(B, decs, masks),
        "lock_times": locks,
        "earliness": early,
        "g_top_confirmation": top,
        "reversal": _reversal_table(B, decs, masks),
        "robustness": _robustness(B, decs, ("A", "D", "F", "G", "H", "HC", "I")),
    }


# ---------------------------------------------------------------------- program


@dataclass
class M36Program:
    abnormal_dates: tuple[str, ...]
    only_ids: tuple[str, ...] = ()
    limitations: tuple[str, ...] = M36_LIMITATIONS

    def __post_init__(self) -> None:
        self._selection: dict[str, Any] | None = None

    def describe(self) -> dict[str, Any]:
        sel = self._selection or {}
        return {"program": "M3.6", "version": M36_PROGRAM_VERSION, "outcome_version": OUTCOME_VERSION,
                "core_version": OD.OPENING_DIRECTION_VERSION, "abnormal_dates": sorted(self.abnormal_dates),
                "only_ids": list(self.only_ids), "outcome_params": asdict(OutcomeParams()),
                "selection": {k: v for k, v in sel.items() if k != "log"}}

    def prepare(self, frame: MarketFrame, ctx: Context, periods: Periods) -> None:
        ctx.cache["abnormal_dates"] = tuple(self.abnormal_dates)
        self._selection = select_models(base(frame, ctx))

    @property
    def selection(self) -> dict[str, Any]:
        if self._selection is None:
            raise RuntimeError("prepare() has not run")
        return self._selection

    def build_specs(self, frame, periods, ctx, config) -> tuple[list[HypothesisSpec], list[dict[str, Any]]]:
        specs = prespecified_m36(self.selection)
        if self.only_ids:
            specs = [s for s in specs if s.hypothesis_id in self.only_ids]
        for s in specs:
            s.validate()
        return specs, []

    def descriptive(self, frame, periods, ctx) -> dict[str, Any]:
        return descriptive_m36(frame, ctx, periods, self.selection)


# ---------------------------------------------------------------------- evidence pack


def build_opening_pack(*, descriptive: dict[str, Any], results: list[dict[str, Any]], run: dict[str, Any],
                       recommended: str | None) -> dict[str, Any]:
    """Frozen parameters and historical evidence for a future live Opening Direction panel (not activated)."""
    sel = descriptive["selection"]
    status = {r["hypothesis_id"]: {"status": r["status"], "title": r["title"]} for r in results}
    hold = {m: {hn: descriptive["models"][m][hn]["HOLDOUT"] for hn in HZ_NAMES} for m in ("G", "H", "HC", "I")}
    pack = {
        "schema": OD.OPENING_PACK_SCHEMA,
        "core_version": OD.OPENING_DIRECTION_VERSION,
        "generated_from": {"m36_run_id": run["run_id"], "m36_results_hash": run["results_hash"],
                           "dataset_id": run["dataset_id"], "dataset_content_hash": run["content_hash"],
                           "program": M36_PROGRAM_VERSION},
        "activation": "NOT ACTIVATED: research evidence for a future read-only panel; never connected to decisions, "
                      "orders, risk, sizing, stops or targets",
        "recommended_policy": recommended,
        "policies": {k: sel[k] for k in ("G", "H", "HC", "I")},
        "regime_cuts_log_u_pct": descriptive["methodology"]["base"]["regime_cuts_log_u_pct"],
        "horizons": descriptive["methodology"]["horizons"],
        "historical_holdout": hold,
        "lock_buckets_holdout": {m: descriptive["lock_times"][m]["HOLDOUT"] for m in ("G", "H", "HC", "I")},
        "hypothesis_statuses": status,
        "limitations": list(M36_LIMITATIONS),
        "wording": "historical frequencies on the out-of-sample holdout; not probabilities, not trading signals",
    }
    pack["content_hash"] = OD.canonical_hash(pack)
    return pack


__all__ = ["Base", "Decision", "HZ", "LABELS", "M36Program", "M36_LIMITATIONS", "M36_PROGRAM_VERSION", "MODEL_TEXT",
           "OUTCOME_VERSION", "OutcomeParams", "base", "build_opening_pack", "capture", "decision_from_spec",
           "descriptive_m36", "evaluate", "features", "first_confirm_model", "model_specs", "orb_model",
           "outcome", "prespecified_m36", "run_policy", "select_models", "summarize", "window_model", "wilson"]
