"""M3.7 research program: continuous price-action intelligence and market storytelling (program.m37.v1).

Runs the live core (src.live_intelligence.price_action, one implementation, candle by candle) over every eligible
session and tests, through the shared discovery engine (same chronological 50/20/30 split, HAC statistics,
Bonferroni family, walk-forward / annual / sensitivity checks), whether PRICE-ACTION-DERIVED buying / selling
pressure and the persistent narrative state carry information about the move that follows. Published to its own
store file; M3.2-M3.6 artefacts are never modified, and the negative M3.6 result is not revisited.

Unit u = ATR(14) of 5-minute bars at the previous session's final close (shared with M3.6). Decision at the close
of bar t; outcome at horizon H bars = (close[t+H] - close[t]) / u minus the DISCOVERY mean drift over the same
bars; only t + H <= 74 is scored (no overnight outcomes). Every bar's state uses bars 0..t only.

Overlap control: a session contributes ONE observation per hypothesis, so the heavily overlapping bar-level
outcomes inside a session are never treated as independent; HAC standard errors over the session series handle
residual serial dependence between sessions. The observation is the SUM of direction x outcome over the
session's committed bars (v2). v1 used the per-session MEAN over committed bars, whose denominator depends on
later bars of the same session (a continuation creates more commitments, each down-weighted); that weighting
manufactures reversal / continuation effects on a pure random walk and is not used for inference. Comparisons
average over all scorable bars (constant denominator) and were unaffected.

Calibration (amplitude percentile grids, state thresholds, conviction cuts) comes from the DISCOVERY distribution
of the amplitudes themselves; no parameter is selected by outcome performance. Weights, half-life and quantile
levels were fixed before any outcome was examined; sensitivity variants (half-life 2 / 5 bars, entry quantile
0.60 / 0.80) are reported through the engine's parameter-sensitivity check.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from src.live_intelligence import price_action as PA

from . import levels as LV
from . import opening as OP
from .evaluation import Periods
from .frame import MarketFrame
from .hypotheses import CLAIM_RELATION, KIND_RELATION, ORIGIN_PRESPECIFIED, HypothesisSpec
from .library import Context, builder
from .measures import RelationDef
from .stats import SE_HAC

M37_PROGRAM_VERSION = "program.m37.v2"
HZ = (("15m", 3), ("30m", 6), ("60m", 12), ("120m", 24))
HZ_NAMES = tuple(n for n, _ in HZ)
HZ_BAR = dict(HZ)
NB = PA.BARS_PER_SESSION
ENTRY_Q, EXIT_Q = 0.70, 0.40
PERIODS3 = ("DISCOVERY", "CONFIRMATION", "HOLDOUT")
M37_LIMITATIONS = (
    "OHLC only: the 'buying' and 'selling' pressure here is PRICE-ACTION-DERIVED. OHLC does not reveal aggressive "
    "orders, order flow, depth or who initiated trades; volume is zero in this dataset.",
    "Genuine 5-minute candles only; no 1-minute candles were reconstructed. Inside a bar the order of high and low "
    "is unknown, so intrabar sequencing (e.g. which wick formed first) cannot be used.",
    "Component weights (equal), the 3-bar half-life and the 0.70 / 0.40 threshold quantiles were fixed a priori; "
    "they were not optimised, so better-performing settings may exist (and would need fresh data to validate).",
    "Amplitude percentiles locate a value inside the DISCOVERY distribution; they are not probabilities and their "
    "outcome relevance is measured, not assumed. Conviction is a tercile of |net amplitude|, not a probability.",
    "M3.7 reuses the registered chronological split; the holdout has been examined by M3.2-M3.6 families on other "
    "questions. No M3.7 parameter was tuned on confirmation or holdout data; only forward data is fully independent.",
    "Bar-level outcomes within a session overlap heavily; inference uses one mean per session, and bar-level "
    "accuracies / balanced accuracies are descriptive with session-clustered confidence intervals.",
    "States, swings and amplitudes reset at every session open; overnight information is not used.",
)

FEATURES = ("PROGRESS", "CLOSE_LOCATION", "WICK_REJECTION", "RECOVERY", "EXTENSION", "DEFENCE", "RAW_BAR",
            "NET_AMPLITUDE")
FEATURE_TEXT = {
    "PROGRESS": "close-to-close progress (buying minus selling)",
    "CLOSE_LOCATION": "close location within the candle range",
    "WICK_REJECTION": "wick rejection (lower wick minus upper wick)",
    "RECOVERY": "recovery of a break of the previous candle's low / high",
    "EXTENSION": "close beyond the session high / low so far",
    "DEFENCE": "defence of the previous candle's low / high",
    "RAW_BAR": "single-candle evidence (sum of all six components, buying minus selling)",
    "NET_AMPLITUDE": "accumulated net amplitude (BUY minus SELL, exponentially weighted)",
}
BASELINES = ("FIRST_CANDLE", "LAST_CANDLE", "MOMENTUM_6", "OPENING_RANGE", "STRUCTURE")
BASELINE_TEXT = {
    "FIRST_CANDLE": "direction of the session's first 5-minute candle",
    "LAST_CANDLE": "direction of the latest completed candle",
    "MOMENTUM_6": "sign of the close change over the last 6 candles (30 minutes)",
    "OPENING_RANGE": "close beyond the 30-minute opening range (zero inside it / before 09:45)",
    "STRUCTURE": "confirmed HH+HL (+1) / LH+LL (-1) swing structure (2/2 fractals, non-repainting)",
}


# ---------------------------------------------------------------------- engine pass


@dataclass
class EnginePass:
    half_life: float
    entry_q: float
    cal: PA.PressureCalibration
    state: np.ndarray        # S x 75 int8: direction of the narrative state (+1 / 0 / -1)
    code: np.ndarray         # S x 75 int8: index into PA.STATES
    conv: np.ndarray         # S x 75 int8: 0 none, 1 WEAK, 2 MODERATE, 3 STRONG
    events: np.ndarray       # S x 75 int32
    buy_amp: np.ndarray
    sell_amp: np.ndarray
    buy_pct: np.ndarray
    sell_pct: np.ndarray
    buy_raw: np.ndarray
    sell_raw: np.ndarray
    bparts: np.ndarray       # S x 75 x 6
    sparts: np.ndarray


def _run_all(B: OP.Base, cal: PA.PressureCalibration | None, half_life: float, sessions: np.ndarray):
    S = B.S
    ba, sa = np.full((S, NB), np.nan), np.full((S, NB), np.nan)
    out = {"ba": ba, "sa": sa}
    if cal is not None:
        out.update(state=np.zeros((S, NB), np.int8), code=np.zeros((S, NB), np.int8),
                   conv=np.zeros((S, NB), np.int8), events=np.zeros((S, NB), np.int32),
                   bp=np.full((S, NB), -1, np.int16), sp=np.full((S, NB), -1, np.int16),
                   br=np.full((S, NB), np.nan), sr=np.full((S, NB), np.nan),
                   bparts=np.full((S, NB, 6), np.nan), sparts=np.full((S, NB, 6), np.nan))
    f = B.f
    cidx = {c: i for i, c in enumerate(PA.CONVICTIONS, start=1)}
    sidx = {s: i for i, s in enumerate(PA.STATES)}
    for s in np.flatnonzero(sessions):
        nar = PA.run_session(f.o[s], f.h[s], f.l[s], f.c[s], float(B.u[s]), cal, half_life)
        for st in nar.history:
            b = st.bar
            ba[s, b], sa[s, b] = st.buy_amp, st.sell_amp
            if cal is not None:
                out["state"][s, b] = st.direction
                out["code"][s, b] = sidx[st.state]
                out["conv"][s, b] = cidx.get(st.conviction, 0)
                out["events"][s, b] = st.events
                out["bp"][s, b], out["sp"][s, b] = st.buy_pct, st.sell_pct
                out["br"][s, b], out["sr"][s, b] = st.buy_raw, st.sell_raw
                out["bparts"][s, b], out["sparts"][s, b] = st.buy_parts, st.sell_parts
    return out


def engine_pass(f: MarketFrame, ctx: Context, half_life: float = PA.HALF_LIFE_BARS,
                entry_q: float = ENTRY_Q) -> EnginePass:
    key = ("m37_pass", LV._fhash(f), ctx.discovery_end, tuple(ctx.cache.get("abnormal_dates", ())), half_life, entry_q)
    if key in ctx.cache:
        return ctx.cache[key]
    B = OP.base(f, ctx)
    akey = ("m37_cal_amps", key[1:4], half_life)
    if akey not in ctx.cache:
        amp = _run_all(B, None, half_life, B.disc)
        ctx.cache[akey] = (amp["ba"][B.disc].ravel(), amp["sa"][B.disc].ravel())
    bs, ss = ctx.cache[akey]
    cal = PA.build_calibration(bs, ss, entry_q, EXIT_Q, half_life)
    r = _run_all(B, cal, half_life, B.elig)
    ep = EnginePass(half_life=half_life, entry_q=entry_q, cal=cal, state=r["state"], code=r["code"], conv=r["conv"],
                    events=r["events"], buy_amp=r["ba"], sell_amp=r["sa"], buy_pct=r["bp"], sell_pct=r["sp"],
                    buy_raw=r["br"], sell_raw=r["sr"], bparts=r["bparts"], sparts=r["sparts"])
    ctx.cache[key] = ep
    return ep


# ---------------------------------------------------------------------- outcomes and direction series


class Outcomes:
    """Forward moves, discovery base rates and baselines (all causal; base rates from DISCOVERY only)."""

    def __init__(self, B: OP.Base) -> None:
        f = B.f
        self.B = B
        t = np.arange(NB)
        self.fwd: dict[int, np.ndarray] = {}
        self.mv: dict[int, np.ndarray] = {}
        self.pup: dict[int, np.ndarray] = {}
        self.pdn: dict[int, np.ndarray] = {}
        self.flat_cut: dict[int, float] = {}
        self.mfe: dict[int, tuple[np.ndarray, np.ndarray]] = {}
        for _n, H in HZ:
            mv = np.full((B.S, NB), np.nan)
            mv[:, : NB - H] = (f.c[:, H:] - f.c[:, : NB - H]) / B.u[:, None]
            dr = np.full(NB, np.nan)
            dr[: NB - H] = B.M[t[: NB - H] + H + 1] - B.M[t[: NB - H] + 1]
            self.mv[H] = mv
            self.fwd[H] = mv - dr[None, :]
            d = mv[B.disc]
            fin = np.isfinite(d)
            cnt = fin.sum(axis=0)
            with np.errstate(invalid="ignore"):
                self.pup[H] = np.where(cnt > 0, (fin & (d > 0)).sum(axis=0) / np.maximum(cnt, 1), np.nan)
                self.pdn[H] = np.where(cnt > 0, (fin & (d < 0)).sum(axis=0) / np.maximum(cnt, 1), np.nan)
            self.flat_cut[H] = float(np.nanquantile(np.abs(d), 1 / 3)) if np.isfinite(d).any() else 0.0
            up, dn = np.full((B.S, NB), np.nan), np.full((B.S, NB), np.nan)
            for tt in range(NB - H):
                up[:, tt] = (f.h[:, tt + 1: tt + H + 1].max(axis=1) - f.c[:, tt]) / B.u
                dn[:, tt] = (f.c[:, tt] - f.l[:, tt + 1: tt + H + 1].min(axis=1)) / B.u
            self.mfe[H] = (up, dn)
        self.baselines = baselines(f)

    def hit_ex(self, D: np.ndarray, H: int) -> np.ndarray:
        mv = self.mv[H]
        with np.errstate(invalid="ignore"):
            hit = np.where(D > 0, mv > 0, np.where(D < 0, mv < 0, False)).astype(float)
        base = np.where(D > 0, self.pup[H][None, :], np.where(D < 0, self.pdn[H][None, :], np.nan))
        return np.where(np.isfinite(mv), hit - base, np.nan)


def outcomes(f: MarketFrame, ctx: Context) -> Outcomes:
    key = ("m37_out", LV._fhash(f), ctx.discovery_end, tuple(ctx.cache.get("abnormal_dates", ())))
    if key not in ctx.cache:
        ctx.cache[key] = Outcomes(OP.base(f, ctx))
    return ctx.cache[key]


def structure_series(h: np.ndarray, l: np.ndarray, left: int = 2, right: int = 2) -> np.ndarray:  # noqa: E741
    """Per-session confirmed swing structure known at each bar close, mirroring
    src.market_regime.features.detect_confirmed_swings (pivot i confirmed at bar i + right; strict on the left,
    non-strict on the right; HH / LH and HL / LL against the previous swing of the same kind). Returns +1 for
    HH + HL, -1 for LH + LL, 0 otherwise (initial, mixed or partial structure)."""
    S, n = h.shape
    out = np.zeros((S, n), np.int8)
    last_h = np.full(S, np.nan)
    last_l = np.full(S, np.nan)
    lab_h = np.zeros(S, np.int8)
    lab_l = np.zeros(S, np.int8)
    for t in range(n):
        i = t - right
        if i >= left:
            is_h = np.ones(S, bool)
            is_l = np.ones(S, bool)
            for j in range(1, left + 1):
                is_h &= h[:, i] > h[:, i - j]
                is_l &= l[:, i] < l[:, i - j]
            for j in range(1, right + 1):
                is_h &= h[:, i] >= h[:, i + j]
                is_l &= l[:, i] <= l[:, i + j]
            had = np.isfinite(last_h)
            lab_h = np.where(is_h & had, np.where(h[:, i] > last_h, 1, -1), lab_h).astype(np.int8)
            last_h = np.where(is_h, h[:, i], last_h)
            had = np.isfinite(last_l)
            lab_l = np.where(is_l & had, np.where(l[:, i] > last_l, 1, -1), lab_l).astype(np.int8)
            last_l = np.where(is_l, l[:, i], last_l)
        out[:, t] = np.where((lab_h == 1) & (lab_l == 1), 1, np.where((lab_h == -1) & (lab_l == -1), -1, 0))
    return out


def baselines(f: MarketFrame) -> dict[str, np.ndarray]:
    o, h, l, c = f.o, f.h, f.l, f.c  # noqa: E741
    S = c.shape[0]
    first = np.repeat(np.sign(c[:, :1] - o[:, :1]), NB, axis=1)
    last = np.sign(c - o)
    ref = np.concatenate([np.repeat(o[:, :1], 6, axis=1), c[:, : NB - 6]], axis=1)
    mom = np.sign(c - ref)
    orb = np.zeros((S, NB))
    hi, lo = h[:, :6].max(axis=1, keepdims=True), l[:, :6].min(axis=1, keepdims=True)
    orb[:, 5:] = np.where(c[:, 5:] > hi, 1, np.where(c[:, 5:] < lo, -1, 0))
    return {"FIRST_CANDLE": first, "LAST_CANDLE": last, "MOMENTUM_6": mom, "OPENING_RANGE": orb,
            "STRUCTURE": structure_series(h, l).astype(float)}


def feature_dir(ep: EnginePass, name: str) -> np.ndarray:
    if name == "NET_AMPLITUDE":
        x = ep.buy_amp - ep.sell_amp
    elif name == "RAW_BAR":
        x = ep.buy_raw - ep.sell_raw
    else:
        k = PA.COMPONENTS.index(name)
        x = ep.bparts[:, :, k] - ep.sparts[:, :, k]
    with np.errstate(invalid="ignore"):
        return np.where(np.isfinite(x), np.sign(np.round(x, 12)), 0.0)


def _changed_into(code: np.ndarray, states: tuple[int, ...]) -> np.ndarray:
    prev = np.concatenate([np.zeros((code.shape[0], 1), code.dtype), code[:, :-1]], axis=1)
    return np.isin(code, states) & (code != prev)


def event_dir(ep: EnginePass, name: str) -> np.ndarray:
    ev = ep.events
    if name == "REJECTION":
        adv = (ev & PA.EV_REJECTED_ADVANCE) > 0
        dec = (ev & PA.EV_REJECTED_DECLINE) > 0
        return np.where(adv & ~dec, -1.0, np.where(dec & ~adv, 1.0, 0.0))
    if name == "WEAKENING":
        return np.where((ev & PA.EV_WEAKENING) > 0, -ep.state.astype(float), 0.0)
    raise KeyError(name)


def engine_dir(ep: EnginePass, kind: str) -> np.ndarray:
    st = ep.state.astype(float)
    if kind in ("EDGE", "HITEX"):
        return st
    i_bull, i_bear, i_tr = (PA.STATES.index(x) for x in (PA.BULLISH, PA.BEARISH, PA.TRANSITIONING))
    if kind == "ENTRY":
        return np.where(_changed_into(ep.code, (i_bull, i_bear)), st, 0.0)
    if kind == "TRANSITION":
        into = _changed_into(ep.code, (i_tr,))
        prev = np.concatenate([np.zeros((st.shape[0], 1)), st[:, :-1]], axis=1)
        return np.where(into, -prev, 0.0)
    raise KeyError(kind)


def session_mean(B: OP.Base, D: np.ndarray, Y: np.ndarray, commit_only: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """Mean of D * Y over each session's scored bars (committed bars when commit_only).

    With commit_only the denominator (number of commitments in the session) depends on what happens LATER in
    the session, which biases the session-weighted mean even on a random walk (continuations create more
    commitments, each down-weighted). Used only with commit_only=False (constant denominator) and for the
    documented v1 comparison; hypothesis tests use session_sum.
    """
    ok = np.isfinite(Y) & B.elig[:, None]
    if commit_only:
        ok &= D != 0
    with np.errstate(invalid="ignore"):
        v = np.where(ok, D * np.where(np.isfinite(Y), Y, 0.0), 0.0)
    n = ok.sum(axis=1)
    keep = n > 0
    y = np.where(keep, v.sum(axis=1) / np.maximum(n, 1), np.nan)
    return y[keep], B.sess[keep]


def session_sum(B: OP.Base, D: np.ndarray, Y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """One observation per eligible session: SUM of D * Y over its scored bars (0 when it never commits).

    Every term uses a direction known at bar t and an outcome after t, so each has zero expectation when the
    direction carries no information; the sum keeps that property whatever the number of commitments."""
    ok = np.isfinite(Y) & B.elig[:, None] & (D != 0)
    with np.errstate(invalid="ignore"):
        v = np.where(ok, D * np.where(np.isfinite(Y), Y, 0.0), 0.0)
    return v.sum(axis=1)[B.elig], B.sess[B.elig]


def pooled(B: OP.Base, D: np.ndarray, Y: np.ndarray, sel: np.ndarray) -> dict[str, Any]:
    """Mean of D * Y over all committed bars of the selected sessions, with a session-clustered 95% interval."""
    ok = np.isfinite(Y) & sel[:, None] & (D != 0)
    with np.errstate(invalid="ignore"):
        v = np.where(ok, D * np.where(np.isfinite(Y), Y, 0.0), 0.0)
    return cluster_ratio(v.sum(axis=1), ok.sum(axis=1))


# ---------------------------------------------------------------------- builders


def _ep(f, ctx, p) -> EnginePass:
    return engine_pass(f, ctx, float(p.get("half_life", PA.HALF_LIFE_BARS)), float(p.get("entry_q", ENTRY_Q)))


@builder("m37_feature")
def b_feature(f, ctx, p):
    B, O = OP.base(f, ctx), outcomes(f, ctx)
    ep = _ep(f, ctx, p)
    D = event_dir(ep, p["feature"]) if p["feature"] in ("REJECTION", "WEAKENING") else feature_dir(ep, p["feature"])
    y, s = session_sum(B, D, O.fwd[HZ_BAR[p["horizon"]]])
    return RelationDef(y=y, session=s, se=SE_HAC, unit="session", mu0=0.0)


@builder("m37_engine")
def b_engine(f, ctx, p):
    B, O = OP.base(f, ctx), outcomes(f, ctx)
    ep = _ep(f, ctx, p)
    H = HZ_BAR[p["horizon"]]
    D = engine_dir(ep, p["kind"])
    if p["kind"] == "HITEX":
        y, s = session_sum(B, np.abs(D), O.hit_ex(D, H))
    else:
        y, s = session_sum(B, D, O.fwd[H])
    return RelationDef(y=y, session=s, se=SE_HAC, unit="session", mu0=0.0)


@builder("m37_compare")
def b_compare(f, ctx, p):
    B, O = OP.base(f, ctx), outcomes(f, ctx)
    ep = _ep(f, ctx, p)
    D = ep.state.astype(float) - O.baselines[p["baseline"]]
    y, s = session_mean(B, D, O.fwd[HZ_BAR[p["horizon"]]], commit_only=False)
    return RelationDef(y=y, session=s, se=SE_HAC, unit="session", mu0=0.0)


# ---------------------------------------------------------------------- hypotheses


def _spec(hid: str, domain: str, title: str, bld: str, params: dict[str, Any], motivation: str, y_label: str,
          sensitivity: tuple = ()) -> HypothesisSpec:
    return HypothesisSpec(
        hypothesis_id=hid, title=title, domain=domain, origin=ORIGIN_PRESPECIFIED, kind=KIND_RELATION,
        claim=CLAIM_RELATION, motivation=motivation, statement=f"{title}: the mean of {y_label} is positive.",
        null_hypothesis="The mean of the outcome is zero (null value: 0).",
        measurement=(f"One observation per eligible session: the SUM over its scored bars of {y_label} (0 when it "
                     "never commits; comparisons: the mean over all scorable bars, a constant denominator); Newey-West "
                     "HAC standard errors over the session series; every bar's direction uses bars 0..t only and the "
                     "outcome runs from the close of bar t to the close of bar t + H (t + H <= 74)."),
        builder=bld, params=dict(params), variables=(y_label,),
        sample_requirements={"discovery": 100, "confirmation": 100, "holdout": 100}, sensitivity=tuple(sensitivity),
        fixed_sign=1, prior_expectation="none (measured, not assumed)")


HL_SENS = ({"half_life": 2.0}, {"half_life": 5.0})
ENGINE_SENS = HL_SENS + ({"entry_q": 0.6}, {"entry_q": 0.8})
ENGINE_KINDS = {
    "EDGE": ("narrative state direction: drift-adjusted move", "state direction x drift-adjusted move (u)"),
    "HITEX": ("narrative state direction: hit excess", "directional hit minus the discovery base rate of that "
                                                       "direction from the same bar (share)"),
    "ENTRY": ("new BULLISH / BEARISH interpretation: drift-adjusted move", "move in the new state's direction from "
                                                                          "the entry close (u)"),
    "TRANSITION": ("move to TRANSITIONING: move against the previous state", "move against the previous state's "
                                                                            "direction from the transition close (u)"),
}


def prespecified_m37() -> list[HypothesisSpec]:
    specs: list[HypothesisSpec] = []
    cnt: dict[str, int] = {}

    def nid(p: str) -> str:
        cnt[p] = cnt.get(p, 0) + 1
        return f"{p}{cnt[p]:02d}"

    for name in FEATURES:
        for hz in HZ_NAMES:
            specs.append(_spec(nid("TF"), "T", f"Pressure feature {name} ({FEATURE_TEXT[name]}) -> move over {hz}",
                               "m37_feature", {"feature": name, "horizon": hz},
                               "M3.7 RQ1/2/6: does this price-action-derived pressure component, taken as a direction "
                               "(sign of buying minus selling), anticipate the subsequent move?",
                               f"component direction x drift-adjusted move over {hz} (u)",
                               HL_SENS if name == "NET_AMPLITUDE" else ()))
    for name, motive in (("REJECTION", "RQ4/5: after a rejected advance (decline) at a session extreme, does price "
                                       "continue down (up)?"),
                         ("WEAKENING", "RQ3: when the dominant side's amplitude weakens for consecutive candles, "
                                       "does price move against the current state?")):
        for hz in HZ_NAMES:
            specs.append(_spec(nid("TE"), "T", f"Event {name} -> move over {hz}", "m37_feature",
                               {"feature": name, "horizon": hz}, f"M3.7 {motive}",
                               f"event direction x drift-adjusted move over {hz} (u)",
                               ENGINE_SENS if name == "WEAKENING" else ()))
    for kind, (title, ytxt) in ENGINE_KINDS.items():
        for hz in HZ_NAMES:
            specs.append(_spec(nid("UE"), "U", f"Engine {title} over {hz}", "m37_engine", {"kind": kind, "horizon": hz},
                               "M3.7 RQ6/7: does the persistent narrative state (or its changes) identify the "
                               "direction of the move that follows?", f"{ytxt} over {hz}", ENGINE_SENS))
    for bl in BASELINES:
        for hz in HZ_NAMES:
            specs.append(_spec(nid("UB"), "U", f"Engine state beats baseline {bl} over {hz}", "m37_compare",
                               {"baseline": bl, "horizon": hz},
                               f"M3.7 RQ8: paired per-session comparison with {BASELINE_TEXT[bl]} (each bar: "
                               "(engine direction - baseline direction) x drift-adjusted move; neutral = 0).",
                               f"engine-minus-{bl} directional capture over {hz} (u)", ENGINE_SENS))
    return specs


# ---------------------------------------------------------------------- descriptive analyses


def _r(x, nd: int = 4):
    if x is None:
        return None
    x = float(x)
    return round(x, nd) if math.isfinite(x) else None


def cluster_ratio(k_s: np.ndarray, n_s: np.ndarray) -> dict[str, Any]:
    """Pooled ratio sum(k)/sum(n) with a session-clustered 95% interval."""
    keep = n_s > 0
    k, n = k_s[keep].astype(float), n_s[keep].astype(float)
    G, N = int(keep.sum()), float(n.sum())
    if G < 2 or N <= 0:
        return {"value": None, "ci95": None, "bars": int(N), "sessions": G}
    p = k.sum() / N
    se = math.sqrt(float(((k - p * n) ** 2).sum()) * G / (G - 1)) / N
    return {"value": _r(p), "ci95": [_r(p - 1.96 * se), _r(p + 1.96 * se)], "bars": int(N), "sessions": G}


def _period_masks(B: OP.Base, periods: Periods) -> dict[str, np.ndarray]:
    pc = periods.code(B.sess)
    return {n: B.elig & (pc == k) for k, n in enumerate(PERIODS3)}


def direction_metrics(B: OP.Base, O: Outcomes, D: np.ndarray, H: int, sel: np.ndarray) -> dict[str, Any]:
    """Descriptive bar-level metrics for a direction series on the selected sessions."""
    mv, fwd = O.mv[H], O.fwd[H]
    ok = sel[:, None] & np.isfinite(mv)
    com = ok & (D != 0)
    nz = com & (mv != 0)
    with np.errstate(invalid="ignore"):
        hit = nz & (np.sign(mv) == D)
    out: dict[str, Any] = {"scored_bars": int(ok.sum()), "coverage": _r(com.sum() / max(ok.sum(), 1)),
                           "neutral_frequency": _r(1 - com.sum() / max(ok.sum(), 1))}
    out["accuracy"] = cluster_ratio(hit.sum(axis=1), nz.sum(axis=1))
    for sgn, nm in ((1, "precision_up"), (-1, "precision_down")):
        m = nz & (D == sgn)
        out[nm] = cluster_ratio((hit & m).sum(axis=1), m.sum(axis=1))
    cut = O.flat_cut[H]
    with np.errstate(invalid="ignore"):
        truth = np.where(np.abs(mv) < cut, 0, np.sign(mv))
    rec = []
    for cl in (1, 0, -1):
        m = ok & (truth == cl)
        rec.append(float(((D == cl) & m).sum() / m.sum()) if m.sum() else float("nan"))
    out["balanced_accuracy_3class"] = _r(np.nanmean(rec))
    out["recall_up_flat_down"] = [_r(x) for x in rec]
    false_c = com & (truth == -D)
    out["false_commitment_rate"] = _r(false_c.sum() / max(com.sum(), 1))
    e = pooled(B, D, fwd, sel)
    out["edge_u_per_committed_bar"] = e["value"]
    out["edge_u_ci95"] = e["ci95"]
    return out


def _model_series(ep: EnginePass, O: Outcomes) -> dict[str, np.ndarray]:
    m = {"ENGINE": ep.state.astype(float), "NET_AMPLITUDE_SIGN": feature_dir(ep, "NET_AMPLITUDE"),
         "RAW_BAR_SIGN": feature_dir(ep, "RAW_BAR")}
    m.update(O.baselines)
    return m


def _amplitude_table(B, O, ep, masks) -> dict[str, Any]:
    H = 6
    up, dn = O.mfe[H]
    fwd = O.fwd[H]
    out: dict[str, Any] = {}
    for side, pct in (("BUY", ep.buy_pct), ("SELL", ep.sell_pct)):
        sgn = 1 if side == "BUY" else -1
        rows: dict[str, Any] = {}
        for per, m in masks.items():
            sel = m[:, None] & (pct >= 0) & np.isfinite(fwd)
            bands = {}
            for lo, hi, nm in ((0, 50, "LOW"), (50, 80, "MODERATE"), (80, 95, "HIGH"), (95, 101, "EXTREME")):
                b = sel & (pct >= lo) & (pct < hi)
                bands[nm] = {"bars": int(b.sum()), "share": _r(b.sum() / max(sel.sum(), 1)),
                             "mean_oriented_fwd_30m_u": _r((sgn * fwd)[b].mean()) if b.any() else None,
                             "mean_up_excursion_30m_u": _r(up[b].mean()) if b.any() else None,
                             "mean_down_excursion_30m_u": _r(dn[b].mean()) if b.any() else None}
            dec = []
            for q in range(10):
                b = sel & (pct >= q * 10) & (pct < (q + 1) * 10 + (1 if q == 9 else 0))
                dec.append(_r((sgn * fwd)[b].mean()) if b.any() else None)
            vals = [d for d in dec if d is not None]
            rho = None
            if len(vals) >= 5:
                rk = np.argsort(np.argsort(vals))
                rho = _r(np.corrcoef(rk, np.arange(len(vals)))[0, 1])
            rows[per] = {"bands": bands, "decile_mean_oriented_fwd_30m_u": dec, "decile_spearman": rho}
        out[side] = rows
    d = masks["DISCOVERY"][:, None] & np.isfinite(ep.buy_amp)
    out["independence"] = {
        "corr_buy_sell_amplitude_discovery": _r(np.corrcoef(ep.buy_amp[d], ep.sell_amp[d])[0, 1]),
        "share_both_high_80": _r(((ep.buy_pct >= 80) & (ep.sell_pct >= 80))[d].mean()),
        "share_both_low_50": _r(((ep.buy_pct < 50) & (ep.sell_pct < 50))[d].mean()),
        "sum_of_percentiles_range": [int((ep.buy_pct + ep.sell_pct)[d].min()), int((ep.buy_pct + ep.sell_pct)[d].max())],
    }
    return out


def _transition_table(B, O, ep, masks) -> dict[str, Any]:
    i_bull, i_bear, i_tr, i_neu = (PA.STATES.index(x) for x in (PA.BULLISH, PA.BEARISH, PA.TRANSITIONING, PA.NEUTRAL))
    code = ep.code
    entry = _changed_into(code, (i_bull, i_bear))
    tr = _changed_into(code, (i_tr,))
    out: dict[str, Any] = {}
    for per, m in masks.items():
        S = int(m.sum())
        e = entry & m[:, None]
        early_exit = np.zeros_like(e)
        for k in range(1, 4):
            nxt = np.zeros_like(e)
            nxt[:, :-k] = (code[:, k:] == i_tr)
            early_exit |= e & nxt
        flips = 0
        for s in np.flatnonzero(m):
            d = ep.state[s][ep.state[s] != 0]
            flips += int((np.diff(d) != 0).sum()) if d.size > 1 else 0
        occ = {st: _r((code[m] == PA.STATES.index(st)).mean()) for st in PA.STATES}
        durations = []
        for s in np.flatnonzero(m):
            run, cur = 0, -1
            for v in code[s]:
                if v in (i_bull, i_bear) and v == cur:
                    run += 1
                else:
                    if cur in (i_bull, i_bear) and run:
                        durations.append(run)
                    run, cur = (1 if v in (i_bull, i_bear) else 0), v
            if cur in (i_bull, i_bear) and run:
                durations.append(run)
        res = {"sessions": S, "state_occupancy": occ, "entries_per_session": _r(e.sum() / max(S, 1)),
               "transitions_per_session": _r((tr & m[:, None]).sum() / max(S, 1)),
               "direction_flips_per_session": _r(flips / max(S, 1)),
               "false_transition_rate_exit_within_3_bars": _r(early_exit.sum() / max(e.sum(), 1)),
               "mean_state_duration_bars": _r(np.mean(durations)) if durations else None}
        for hn, H in HZ:
            mv = O.mv[H]
            D = np.where(e, ep.state, 0)
            sc = e & np.isfinite(mv)
            with np.errstate(invalid="ignore"):
                adverse = sc & (D * mv < 0)
            up, dn = O.mfe[H]
            mfe = np.where(D > 0, up, dn)
            mae = np.where(D > 0, dn, up)
            res[hn] = {"entries_scored": int(sc.sum()),
                       "false_change_rate_adverse_move": _r(adverse.sum() / max(sc.sum(), 1)),
                       "remaining_mfe_u": _r(mfe[sc].mean()) if sc.any() else None,
                       "remaining_mae_u": _r(mae[sc].mean()) if sc.any() else None}
        out[per] = res
    return out


def _weakening_table(B, O, ep, masks) -> dict[str, Any]:
    i_tr = PA.STATES.index(PA.TRANSITIONING)
    directional = ep.state != 0
    weak = (ep.events & PA.EV_WEAKENING) > 0
    nxt = np.zeros_like(directional)
    for k in range(1, 7):
        x = np.zeros_like(directional)
        x[:, :-k] = ep.code[:, k:] == i_tr
        nxt |= x
    out = {}
    for per, m in masks.items():
        base = directional & m[:, None]
        w, nw = base & weak, base & ~weak
        out[per] = {"directional_bars": int(base.sum()), "weakening_share": _r(w.sum() / max(base.sum(), 1)),
                    "p_transition_within_6_given_weakening": _r((nxt & w).sum() / max(w.sum(), 1)),
                    "p_transition_within_6_otherwise": _r((nxt & nw).sum() / max(nw.sum(), 1))}
    return out


def _event_table(B, O, ep, masks) -> dict[str, Any]:
    out: dict[str, Any] = {}
    names = ("UP_EXTENSION", "DOWN_EXTENSION", "REJECTED_ADVANCE", "REJECTED_DECLINE", "RECOVERY_UP", "RECOVERY_DOWN",
             "WEAKENING", "STRENGTHENING", "INDECISION")
    orient = {"UP_EXTENSION": 1, "DOWN_EXTENSION": -1, "REJECTED_ADVANCE": -1, "REJECTED_DECLINE": 1,
              "RECOVERY_UP": 1, "RECOVERY_DOWN": -1}
    for nm in names:
        flag = (ep.events & PA.EVENTS_BY_NAME[nm]) > 0
        if nm in orient:
            D = np.where(flag, orient[nm], 0.0)
        elif nm == "INDECISION":
            D = None
        else:
            D = np.where(flag, ep.state if nm == "STRENGTHENING" else -ep.state, 0.0)
        row = {}
        for per, m in masks.items():
            f = flag & m[:, None]
            r = {"events": int(f.sum()), "per_session": _r(f.sum() / max(int(m.sum()), 1))}
            if D is not None:
                for hn, H in HZ:
                    pe = pooled(B, D, O.fwd[H], m)
                    r[hn] = {"scored_events": pe["bars"], "sessions": pe["sessions"],
                             "mean_oriented_u": pe["value"], "ci95": pe["ci95"]}
            else:
                for hn, H in HZ:
                    mv = np.abs(O.mv[H])
                    a = f & np.isfinite(mv)
                    b = m[:, None] & ~flag & np.isfinite(mv)
                    r[hn] = {"mean_abs_move_u_after": _r(mv[a].mean()) if a.any() else None,
                             "mean_abs_move_u_otherwise": _r(mv[b].mean()) if b.any() else None}
            row[per] = r
        out[nm] = {"orientation": "+1 = expects up" if nm in orient else ("with the state" if nm == "STRENGTHENING"
                   else "against the state" if nm == "WEAKENING" else "magnitude only"), "periods": row}
    return out


def _combination_table(B, O, ep, masks) -> dict[str, Any]:
    """Each component alone vs all components combined vs leave-one-out (30-minute horizon)."""
    H = 6
    out = {}
    raw = ep.buy_raw - ep.sell_raw
    for nm in PA.COMPONENTS + ("ALL_COMBINED",):
        row = {}
        if nm == "ALL_COMBINED":
            alone, loo = np.sign(raw), None
        else:
            k = PA.COMPONENTS.index(nm)
            x = ep.bparts[:, :, k] - ep.sparts[:, :, k]
            alone = np.sign(np.round(x, 12))
            loo = np.sign(np.round(raw - x, 12))
        for per, m in masks.items():
            Dm = np.where(np.isfinite(raw), alone, 0.0)
            r = {"alone_edge_u": pooled(B, Dm, O.fwd[H], m)["value"],
                 "alone_coverage": _r((Dm != 0)[m].mean())}
            if loo is not None:
                Dl = np.where(np.isfinite(raw), loo, 0.0)
                r["leave_one_out_edge_u"] = pooled(B, Dl, O.fwd[H], m)["value"]
            row[per] = r
        out[nm] = row
    return out


def _weighting_table(B, O, ep, masks) -> dict[str, Any]:
    """v1 per-session MEAN over commitments (biased, future-dependent weights) vs the v2 SUM and pooled mean."""
    series = {"EXTENSION": feature_dir(ep, "EXTENSION"), "REJECTION": event_dir(ep, "REJECTION"),
              "ENGINE_ENTRY": engine_dir(ep, "ENTRY"), "ENGINE_STATE": engine_dir(ep, "EDGE")}
    out = {}
    for name, D in series.items():
        row = {}
        for hn, H in (("30m", 6), ("120m", 24)):
            cell = {}
            for per, m in masks.items():
                Dm = np.where(m[:, None], D, 0.0)
                ym, _ = session_mean(B, Dm, O.fwd[H])
                ys, ss = session_sum(B, Dm, O.fwd[H])
                ys = ys[m[ss]]
                cell[per] = {"v1_session_mean_of_means_u": _r(ym.mean()) if ym.size else None,
                             "v2_mean_session_sum_u": _r(ys.mean()) if ys.size else None,
                             "pooled_per_commitment_u": pooled(B, D, O.fwd[H], m)["value"]}
            row[hn] = cell
        out[name] = row
    return out


def _lag_table(B, O, ep, masks) -> dict[str, Any]:
    f = B.f
    cc = np.concatenate([B.O[:, None], f.c], axis=1)
    r1 = np.diff(cc, axis=1) / B.u[:, None]
    net = ep.buy_amp - ep.sell_amp
    dnet = np.diff(np.concatenate([np.zeros((B.S, 1)), net], axis=1), axis=1)
    out = {}
    for per, m in masks.items():
        row = {"net_change_vs_return_k_bars_later": [], "net_level_vs_return_k_bars_later": []}
        for k in range(0, 13):
            a = dnet[:, : NB - k]
            b = r1[:, k:]
            lv = net[:, : NB - k]
            sel = m[:, None] & np.isfinite(a) & np.isfinite(b)
            row["net_change_vs_return_k_bars_later"].append(_r(np.corrcoef(a[sel], b[sel])[0, 1]) if sel.sum() > 30
                                                            else None)
            row["net_level_vs_return_k_bars_later"].append(_r(np.corrcoef(lv[sel], b[sel])[0, 1]) if sel.sum() > 30
                                                           else None)
        out[per] = row
    out["note"] = ("k = 0 is the same bar (contemporaneous, by construction strongly positive); k >= 1 is the first "
                   "future bar. A pressure change that led price would show positive k >= 1 correlations.")
    return out


def _by_year_regime(B, O, ep, periods) -> dict[str, Any]:
    H = 6
    D = ep.state.astype(float)
    yrs = {}
    for y in sorted(set(B.f.year.tolist())):
        m = B.elig & (B.f.year == y)
        if m.sum() < 20:
            continue
        mt = direction_metrics(B, O, D, H, m)
        yrs[int(y)] = {"sessions": int(m.sum()), "edge_u": mt["edge_u_per_committed_bar"],
                       "accuracy": mt["accuracy"]["value"], "coverage": mt["coverage"]}
    pc = periods.code(B.sess)
    reg = {}
    for per_k, per in enumerate(PERIODS3):
        row = {}
        for ri, rn in enumerate(("LOW", "MID", "HIGH")):
            m = B.elig & (pc == per_k) & (B.regime == ri)
            mt = direction_metrics(B, O, D, H, m)
            row[rn] = {"sessions": int(m.sum()), "edge_u": mt["edge_u_per_committed_bar"],
                       "accuracy": mt["accuracy"]["value"]}
        reg[per] = row
    return {"horizon": "30m", "years": yrs, "volatility_regimes": reg,
            "regime_definition": "terciles of log(u / previous close) on DISCOVERY sessions (shared with M3.6)"}


def _conviction_table(B, O, ep, masks) -> dict[str, Any]:
    out = {}
    for hn, H in HZ:
        row = {}
        for per, m in masks.items():
            r = {}
            for ci, cn in enumerate(PA.CONVICTIONS, start=1):
                D = np.where(ep.conv == ci, ep.state, 0).astype(float)
                mt = direction_metrics(B, O, D, H, m)
                r[cn] = {"bars": int(((ep.conv == ci) & m[:, None]).sum()), "accuracy": mt["accuracy"],
                         "edge_u": mt["edge_u_per_committed_bar"]}
            row[per] = r
        out[hn] = row
    return out


def example_narratives(B: OP.Base, ep: EnginePass, masks, bars=(5, 11, 23, 47, 74)) -> list[dict[str, Any]]:
    """First, middle and last eligible HOLDOUT session (fixed rule, not selected by content)."""
    hs = np.flatnonzero(masks["HOLDOUT"])
    if hs.size == 0:
        return []
    picks = sorted({int(hs[0]), int(hs[hs.size // 2]), int(hs[-1])})
    f = B.f
    out = []
    for s in picks:
        nar = PA.PressureNarrator(float(B.u[s]), ep.cal)
        snaps = []
        for b in range(NB):
            nar.update(b, f.o[s, b], f.h[s, b], f.l[s, b], f.c[s, b])
            if b in bars:
                e = nar.explain()
                snaps.append({k: e[k] for k in ("time", "state", "conviction", "buy_amplitude_u", "sell_amplitude_u",
                                                "buy_percentile", "sell_percentile", "events", "supporting",
                                                "contradicting", "invalidation", "what_changed", "narrative")})
        out.append({"session": f.dates[s].isoformat(), "snapshots": snaps})
    return out


def descriptive_m37(f: MarketFrame, ctx: Context, periods: Periods) -> dict[str, Any]:
    B, O = OP.base(f, ctx), outcomes(f, ctx)
    ep = engine_pass(f, ctx)
    masks = _period_masks(B, periods)
    models = _model_series(ep, O)
    perf = {name: {hn: {per: direction_metrics(B, O, D, H, m) for per, m in masks.items()} for hn, H in HZ}
            for name, D in models.items()}
    sens = {}
    for hl, eq in ((2.0, ENTRY_Q), (5.0, ENTRY_Q), (PA.HALF_LIFE_BARS, 0.6), (PA.HALF_LIFE_BARS, 0.8)):
        v = engine_pass(f, ctx, hl, eq)
        sens[f"half_life={hl},entry_q={eq}"] = {
            hn: {per: {k: (mt[k]["value"] if isinstance(mt[k], dict) else mt[k])
                       for k in ("coverage", "accuracy", "edge_u_per_committed_bar")}
                 for per, mt in ((p, direction_metrics(B, O, v.state.astype(float), H, m)) for p, m in masks.items())}
            for hn, H in HZ}
    return {
        "methodology": {"base": B.describe(), "core_version": PA.PRICE_ACTION_VERSION,
                        "horizons": {n: f"{H} bars ({H * 5} minutes)" for n, H in HZ},
                        "calibration": ep.cal.describe(), "entry_quantile": ENTRY_Q, "exit_quantile": EXIT_Q,
                        "flat_cut_abs_move_u": {n: _r(O.flat_cut[H]) for n, H in HZ},
                        "baselines": BASELINE_TEXT, "features": FEATURE_TEXT,
                        "period_sessions": {k: int(v.sum()) for k, v in masks.items()}},
        "amplitude_calibration": _amplitude_table(B, O, ep, masks),
        "performance": perf,
        "transitions": _transition_table(B, O, ep, masks),
        "weakening": _weakening_table(B, O, ep, masks),
        "events": _event_table(B, O, ep, masks),
        "combinations_30m": _combination_table(B, O, ep, masks),
        "weighting_artefact": _weighting_table(B, O, ep, masks),
        "lag": _lag_table(B, O, ep, masks),
        "years_regimes": _by_year_regime(B, O, ep, periods),
        "conviction": _conviction_table(B, O, ep, masks),
        "sensitivity_engine": sens,
        "examples": example_narratives(B, ep, masks),
    }


# ---------------------------------------------------------------------- program


@dataclass
class M37Program:
    abnormal_dates: tuple[str, ...]
    only_ids: tuple[str, ...] = ()
    limitations: tuple[str, ...] = M37_LIMITATIONS

    def describe(self) -> dict[str, Any]:
        return {"program": "M3.7", "version": M37_PROGRAM_VERSION, "core_version": PA.PRICE_ACTION_VERSION,
                "abnormal_dates": sorted(self.abnormal_dates), "only_ids": list(self.only_ids),
                "half_life_bars": PA.HALF_LIFE_BARS, "entry_quantile": ENTRY_Q, "exit_quantile": EXIT_Q,
                "horizons": dict(HZ)}

    def prepare(self, frame: MarketFrame, ctx: Context, periods: Periods) -> None:
        ctx.cache["abnormal_dates"] = tuple(self.abnormal_dates)
        engine_pass(frame, ctx)

    def build_specs(self, frame, periods, ctx, config) -> tuple[list[HypothesisSpec], list[dict[str, Any]]]:
        specs = prespecified_m37()
        if self.only_ids:
            specs = [s for s in specs if s.hypothesis_id in self.only_ids]
        for s in specs:
            s.validate()
        return specs, []

    def descriptive(self, frame, periods, ctx) -> dict[str, Any]:
        return descriptive_m37(frame, ctx, periods)


# ---------------------------------------------------------------------- evidence pack


def build_price_action_pack(*, descriptive: dict[str, Any], results: list[dict[str, Any]],
                            run: dict[str, Any]) -> dict[str, Any]:
    """Frozen calibration and historical evidence for a future read-only narrative panel (NOT ACTIVATED)."""
    status = {r["hypothesis_id"]: {"status": r["status"], "title": r["title"]} for r in results}
    perf = descriptive["performance"]
    pack = {
        "schema": PA.PRICE_ACTION_PACK_SCHEMA,
        "core_version": PA.PRICE_ACTION_VERSION,
        "generated_from": {"m37_run_id": run["run_id"], "m37_results_hash": run["results_hash"],
                           "dataset_id": run["dataset_id"], "dataset_content_hash": run["content_hash"],
                           "program": M37_PROGRAM_VERSION},
        "activation": "NOT ACTIVATED: research evidence for a future read-only narrative panel; never connected to "
                      "candidates, orchestration, risk, sizing, stops, targets, orders or live signals",
        "calibration": descriptive["methodology"]["calibration"],
        "regime_cuts_log_u_pct": descriptive["methodology"]["base"]["regime_cuts_log_u_pct"],
        "historical_holdout": {name: {hn: perf[name][hn]["HOLDOUT"] for hn in HZ_NAMES}
                               for name in ("ENGINE",) + BASELINES},
        "conviction_holdout": {hn: descriptive["conviction"][hn]["HOLDOUT"] for hn in HZ_NAMES},
        "hypothesis_statuses": status,
        "supersedes": "qorvex_price_action_evidence_v1.json (program.m37.v1, per-session mean weighting artefact; "
                      "retained unmodified, not to be used)",
        "limitations": list(M37_LIMITATIONS),
        "wording": "price-action-derived pressure from OHLC only; percentiles are historical positions and conviction "
                   "is a tercile of net amplitude, neither is a probability; not a trading signal",
    }
    pack["content_hash"] = PA.canonical_hash(pack)
    return pack


__all__ = ["BASELINES", "FEATURES", "HZ", "M37Program", "M37_LIMITATIONS", "M37_PROGRAM_VERSION", "Outcomes",
           "baselines", "build_price_action_pack", "descriptive_m37", "engine_dir", "engine_pass", "event_dir",
           "feature_dir", "outcomes", "prespecified_m37", "session_mean", "structure_series"]
