"""Deterministic definitions shared by M3.5 research and live QORVEX analysis (core.m35.v1).

The M3.5 research program and the live service both call these functions, so a live event, feature
or outcome is computed by exactly the code that produced the historical evidence. Pure numpy; no
I/O, no UI, no broker or database access.

Previous-session level crossing events (u = ATR(14) of 5-minute bars at the previous session's final
close; prices are "oriented": o = +1 for PDH, -1 for PDL, so every rule reads as a level above price):
  armed            the session starts armed when the open is at or below L (oriented); it re-arms
                   after a close at or below L - reset_units*u
  CROSS            first bar, while armed, whose oriented high exceeds L + pen_units*u
                   (PDH_UPWARD_CROSS / PDL_DOWNWARD_CROSS); disarms; crossing number k counts episodes
  confirmation     on the crossing bar: CLOSE (close >= L + close_units*u), MARGINAL (close beyond L
                   but short of that), WICK (close back at or below L)
  CLOSE_BREAK      first close >= L + close_units*u within the episode (PDH_CLOSE_BREAKOUT /
                   PDL_CLOSE_BREAKDOWN); may be the crossing bar itself
  FAILED           after CLOSE_BREAK, a close back at or below L (oriented) within fail_window bars
                   (PDH_FAILED_BREAKOUT / PDL_FAILED_BREAKDOWN); its own origin, measured separately
Each event is decided at the close of its bar using bars <= that bar only. The origin of every
outcome is the event bar's close; horizons are counted in completed 5-minute bars after it and never
extend past the session's last bar (otherwise the outcome is INCOMPLETE).
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from typing import Any, Sequence

import numpy as np

CORE_VERSION = "live_intelligence.core.m35.v1"
BARS_PER_SESSION = 75
SESSION_START_MINUTE = 9 * 60 + 15
ATR_PERIOD = 14
HORIZON_BARS = (6, 12, 24)
HORIZON_LABELS = {6: "30m", 12: "60m", 24: "120m"}
SEGMENTS = (("OPENING", 0, 6), ("MORNING", 6, 27), ("MIDDAY", 27, 63), ("CLOSING", 63, 75))

KIND_CROSS = "CROSS"
KIND_CLOSE = "CLOSE_BREAK"
KIND_FAILED = "FAILED"
FAMILIES: dict[str, tuple[str, int, str]] = {
    "PDH_UPWARD_CROSS": ("PDH", 1, KIND_CROSS),
    "PDH_CLOSE_BREAKOUT": ("PDH", 1, KIND_CLOSE),
    "PDH_FAILED_BREAKOUT": ("PDH", 1, KIND_FAILED),
    "PDL_DOWNWARD_CROSS": ("PDL", -1, KIND_CROSS),
    "PDL_CLOSE_BREAKDOWN": ("PDL", -1, KIND_CLOSE),
    "PDL_FAILED_BREAKDOWN": ("PDL", -1, KIND_FAILED),
}
OUTCOME_CLASSES = ("CONTINUATION", "REVERSAL", "CONSOLIDATION")


def family_of(level: str, kind: str) -> str:
    for name, (lv, _o, k) in FAMILIES.items():
        if lv == level and k == kind:
            return name
    raise KeyError((level, kind))


def favourable(kind: str) -> int:
    """+1: the favourable direction is the crossing direction; -1 for failed events (back inside)."""
    return -1 if kind == KIND_FAILED else 1


@dataclass(frozen=True)
class BreakoutPolicy:
    pen_units: float = 0.05
    close_units: float = 0.25
    accept_bars: int = 2
    fail_window: int = 6
    reset_units: float = 0.25
    retest_units: float = 0.10
    continuation_units: float = 0.50

    def validate(self) -> None:
        if not (0 <= self.pen_units <= self.close_units) or self.fail_window < 1 or self.accept_bars < 1:
            raise ValueError("invalid breakout policy")
        if self.reset_units <= 0 or self.retest_units < 0 or self.continuation_units <= 0:
            raise ValueError("invalid breakout policy")

    def key(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)

    @classmethod
    def from_params(cls, p: dict[str, Any]) -> "BreakoutPolicy":
        pol = cls(**{k: p[k] for k in cls.__dataclass_fields__ if k in p})
        pol.validate()
        return pol


def policy_description() -> dict[str, Any]:
    return {"version": CORE_VERSION, "policy": asdict(BreakoutPolicy()), "families": {k: list(v) for k, v in
            FAMILIES.items()}, "horizons_bars": list(HORIZON_BARS), "unit": "ATR(14) of 5-minute bars at the "
            "previous session's final close", "origin": "close of the event bar", "outcome_classes": list(
            OUTCOME_CLASSES), "segments": [list(s) for s in SEGMENTS]}


def canonical_hash(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


# ---------------------------------------------------------------------- event state machine


@dataclass(frozen=True)
class CrossingEvent:
    kind: str
    bar: int
    k: int                 # crossing episode number within the session (1 = first)
    confirm: str           # CLOSE / MARGINAL / WICK for CROSS, CLOSE for CLOSE_BREAK, FAILED for FAILED
    penetration_units: float
    close: float
    cross_bar: int         # bar of the episode's crossing
    break_bar: int         # bar of the episode's close breakout (-1 if none yet)


def scan_crossings(o: Sequence[float], h: Sequence[float], l: Sequence[float], c: Sequence[float], level: float,
                   orient: int, unit: float, policy: BreakoutPolicy = BreakoutPolicy()) -> list[CrossingEvent]:
    """Every crossing / close-breakout / failure event of one level in one session, in bar order.

    Bars are the session's bars in order (a partial live session is allowed); the result for bars
    0..j never changes when later bars arrive (causal by construction).
    """
    n = len(c)
    if n == 0 or not (unit > 0) or not math.isfinite(level):
        return []
    L = orient * level
    hi = [orient * x for x in (h if orient > 0 else l)]
    cl = [orient * x for x in c]
    armed = orient * o[0] <= L
    k = 0
    cross_bar = -1
    break_bar = -1
    failed = False
    out: list[CrossingEvent] = []
    for j in range(n):
        if armed and hi[j] > L + policy.pen_units * unit:
            k += 1
            armed = False
            cross_bar, break_bar, failed = j, -1, False
            conf = ("CLOSE" if cl[j] >= L + policy.close_units * unit else "MARGINAL" if cl[j] > L else "WICK")
            out.append(CrossingEvent(KIND_CROSS, j, k, conf, (hi[j] - L) / unit, float(c[j]), j, -1))
        if not armed and cross_bar >= 0:
            if break_bar < 0 and cl[j] >= L + policy.close_units * unit:
                break_bar = j
                out.append(CrossingEvent(KIND_CLOSE, j, k, "CLOSE", (hi[j] - L) / unit, float(c[j]), cross_bar, j))
            elif break_bar >= 0 and not failed and break_bar < j <= break_bar + policy.fail_window and cl[j] <= L:
                failed = True
                out.append(CrossingEvent(KIND_FAILED, j, k, "FAILED", (hi[j] - L) / unit, float(c[j]), cross_bar,
                                         break_bar))
        if not armed and cl[j] <= L - policy.reset_units * unit:
            armed = True
    return out


# ---------------------------------------------------------------------- path outcomes


def measure_path(h: Sequence[float], l: Sequence[float], c: Sequence[float], b: int, horizon: int, level: float,
                 orient: int, kind: str, unit: float, prev_range: float, n_session_bars: int = BARS_PER_SESSION,
                 policy: BreakoutPolicy = BreakoutPolicy()) -> dict[str, Any]:
    """Outcome of one event over `horizon` bars after bar b (origin = close of bar b).

    Returns {"complete": False, "reason": ...} when the horizon passes the session end or the bars
    are not yet available. q is the favourable orientation: the crossing direction for CROSS /
    CLOSE_BREAK, back inside the previous range for FAILED.
    """
    end = b + horizon
    if end > n_session_bars - 1:
        return {"complete": False, "reason": "INCOMPLETE_SESSION_END"}
    if end > len(c) - 1:
        return {"complete": False, "reason": "PENDING"}
    q = orient * favourable(kind)
    p0 = float(c[b])
    ph = np.asarray(h[b + 1:end + 1], dtype=float)
    pl = np.asarray(l[b + 1:end + 1], dtype=float)
    pc = np.asarray(c[b + 1:end + 1], dtype=float)
    qh = np.maximum(q * ph, q * pl)
    ql = np.minimum(q * ph, q * pl)
    qc = q * pc
    q0, qL = q * p0, q * level
    mfe = max(0.0, float(qh.max() - q0))
    mae = max(0.0, float(q0 - ql.min()))
    net = float(qc[-1] - q0)
    side_end = float(qc[-1] - qL)
    retest_hits = np.nonzero(ql - qL <= policy.retest_units * unit)[0]
    back = np.nonzero(qc - qL < 0)[0]
    reversal = side_end < 0
    continuation = (not reversal) and net >= policy.continuation_units * unit
    lo, hi_ = min(p0, float(pl.min())), max(p0, float(ph.max()))

    def touched(x: float) -> bool:
        return bool(lo <= x <= hi_)

    mid = level - orient * prev_range / 2
    opposite = level - orient * prev_range
    ext25 = level + orient * 0.25 * prev_range
    ext50 = level + orient * 0.50 * prev_range
    t_mfe = int(np.argmax(qh) + 1) if mfe > 0 else 0
    t_mae = int(np.argmin(ql) + 1) if mae > 0 else 0
    return {
        "complete": True, "reason": "COMPLETE", "horizon_bars": horizon, "start_price": p0,
        "end_price": float(pc[-1]),
        "outcome": "CONTINUATION" if continuation else "REVERSAL" if reversal else "CONSOLIDATION",
        "net_points": net, "net_pct": net / p0 * 100, "net_units": net / unit,
        "mfe_points": mfe, "mae_points": mae, "mfe_pct": mfe / p0 * 100, "mae_pct": mae / p0 * 100,
        "mfe_units": mfe / unit, "mae_units": mae / unit,
        "max_up_points": max(0.0, float(ph.max()) - p0), "max_down_points": max(0.0, p0 - float(pl.min())),
        "max_up_pct": max(0.0, float(ph.max()) - p0) / p0 * 100, "max_down_pct": max(0.0, p0 - float(pl.min())) / p0 * 100,
        "t_mfe_bars": t_mfe, "t_mae_bars": t_mae,
        "retest": bool(len(retest_hits)), "t_retest_bars": int(retest_hits[0] + 1) if len(retest_hits) else None,
        "retest_hold": bool(len(retest_hits)) and bool(qc[retest_hits[0]] - qL > 0),
        "crossed_back": bool(len(back)), "t_crossed_back_bars": int(back[0] + 1) if len(back) else None,
        "end_beyond_level": side_end > 0,
        "reached_mid": touched(mid), "reached_opposite": touched(opposite),
        "reached_ext25": touched(ext25), "reached_ext50": touched(ext50),
    }


def session_end_reason(b: int, horizon: int, n_session_bars: int = BARS_PER_SESSION) -> str | None:
    return "INCOMPLETE_SESSION_END" if b + horizon > n_session_bars - 1 else None


# ---------------------------------------------------------------------- volatility


def wilder_atr(h: Sequence[float], l: Sequence[float], c: Sequence[float], n: int = ATR_PERIOD) -> np.ndarray:
    """ATR(n) Wilder over a continuous bar series (identical to MarketFrame.atr)."""
    hi, lo, cl = (np.asarray(x, dtype=float) for x in (h, l, c))
    out = np.full(len(cl), np.nan)
    if len(cl) < n:
        return out
    pc = np.concatenate([[np.nan], cl[:-1]])
    tr = np.maximum(hi - lo, np.maximum(np.abs(hi - pc), np.abs(lo - pc)))
    tr[0] = hi[0] - lo[0]
    v = tr[:n].sum() / n
    out[n - 1] = v
    for i in range(n, len(tr)):
        v = v + (tr[i] - v) / n
        out[i] = v
    return out


def atr_model_log_range(atr_pct: float, slot: int, beta: Sequence[float], winsor: Sequence[float],
                        seasonal: Sequence[float]) -> float:
    """M3.4 ATR model: log(range/close) = b0 + b1 * clip(log ATR%) + b2 * seasonal[slot]."""
    x = float(np.clip(math.log(atr_pct), winsor[0], winsor[1]))
    return float(beta[0] + beta[1] * x + beta[2] * seasonal[slot])


def trailing_log_range(h: Sequence[float], l: Sequence[float], c_now: float, b: int, w: int) -> float:
    """M3.4 trailing range of bars b-w+1..b (same session), scaled 0.5*log(w/n) when fewer bars exist."""
    lo_i = max(0, b - w + 1)
    hh = max(h[lo_i:b + 1])
    ll = min(l[lo_i:b + 1])
    v = math.log((hh - ll) / c_now + 1e-9)
    n = b - lo_i + 1
    return v + 0.5 * math.log(w / n) if n < w else v


def percentile_from_grid(x: float, grid: Sequence[float], qs: Sequence[float]) -> float | None:
    """Empirical percentile (0-100) of x by linear interpolation in a quantile grid."""
    g = np.asarray(grid, dtype=float)
    if not len(g) or not math.isfinite(x) or not np.isfinite(g).all():
        return None
    return float(np.interp(x, g, np.asarray(qs, dtype=float)))


VOL_LEVEL_CUTS = (2.5, 20.0, 80.0, 97.5)
VOL_TREND_CUTS = (0.83, 1.20)
VOL_TREND_LAG = 12


def classify_vol_level(pct: float | None) -> str:
    if pct is None:
        return "UNAVAILABLE"
    a, b_, c_, d = VOL_LEVEL_CUTS
    if pct < a or pct > d:
        return "UNUSUAL"
    if pct < b_:
        return "LOW"
    if pct <= c_:
        return "NORMAL"
    return "ELEVATED"


def classify_vol_trend(ratio: float | None) -> str:
    if ratio is None or not math.isfinite(ratio):
        return "UNAVAILABLE"
    if ratio <= VOL_TREND_CUTS[0]:
        return "CONTRACTING"
    if ratio >= VOL_TREND_CUTS[1]:
        return "EXPANDING"
    return "STABLE"


def segment_of(slot: int) -> str:
    for name, a, b_ in SEGMENTS:
        if a <= slot < b_:
            return name
    return "OUTSIDE"


# ---------------------------------------------------------------------- event conditions


CONDITION_NAMES = ("OPEN_POSITION", "GAP", "PREV_DIRECTION", "PREV_RANGE", "VOL_REGIME", "VOL_TREND", "COMPRESSION",
                   "SEGMENT", "APPROACH", "CANDLE", "CONSECUTIVE", "CROSSING_NUMBER", "EARLY_RANGE",
                   "OPPOSITE_VISITED", "CONFIRMATION")
GAP_CUT_PCT = 0.25
STRONG_BODY_UNITS = 1.0


def tercile(x: float, cuts: Sequence[float], labels: tuple[str, str, str] = ("LOW", "NORMAL", "HIGH")) -> str:
    if x is None or not math.isfinite(x):
        return "UNAVAILABLE"
    return labels[int(np.searchsorted(np.asarray(cuts, dtype=float), x, side="right"))]


def event_conditions(*, o: Sequence[float], h: Sequence[float], l: Sequence[float], c: Sequence[float], b: int,
                     orient: int, kind: str, k: int, confirm: str, level: float, opposite_level: float, unit: float,
                     prev_close: float, prev_dir: int, prev_range: float, atr: Sequence[float],
                     atr_lag: float | None, cuts: dict[str, Any]) -> dict[str, str]:
    """Context of an event at the close of bar b (bars <= b only). `atr` holds the session's ATR values
    aligned with its bars; atr_lag is the ATR VOL_TREND_LAG bars earlier (may be in the previous session).
    `cuts` are the frozen discovery cut-offs from the evidence pack."""
    s_open = float(o[0])
    L = orient * level
    gap = orient * (s_open - prev_close) / prev_close * 100 if prev_close > 0 else float("nan")
    atr_b = float(atr[b])
    atr_pct = atr_b / float(c[b]) * 100 if atr_b > 0 else float("nan")
    vol_cuts = cuts.get("vol_regime_slot_terciles")
    vol = (tercile(math.log(atr_pct), vol_cuts[b]) if vol_cuts and math.isfinite(atr_pct) else "UNAVAILABLE")
    ratio = atr_b / atr_lag if atr_lag and atr_lag > 0 else None
    comp = "UNAVAILABLE"
    prof, cut = cuts.get("compression_profile"), cuts.get("compression_cut")
    if prof is not None and cut is not None:
        rel = trailing_log_range(h, l, float(c[b]), b, 12) - prof[b]
        comp = "YES" if rel <= cut else "NO"
    ref = float(c[b - 6]) if b >= 6 else s_open
    speed = orient * (float(c[b]) - ref) / unit
    body = orient * (float(c[b]) - float(o[b])) / unit
    run = 0
    for j in range(b, -1, -1):
        if orient * (float(c[j]) - float(o[j])) > 0:
            run += 1
        else:
            break
    if b >= 5:
        early = tercile((max(h[:6]) - min(l[:6])) / unit, cuts.get("early_range_terciles", ()),
                        ("NARROW", "NORMAL", "WIDE")) if cuts.get("early_range_terciles") else "UNAVAILABLE"
    else:
        early = "BEFORE_0945"
    if orient > 0:
        visited = any(float(l[j]) <= opposite_level for j in range(b + 1))
    else:
        visited = any(float(h[j]) >= opposite_level for j in range(b + 1))
    return {
        "OPEN_POSITION": "INSIDE" if orient * s_open <= L else "OUTSIDE",
        "GAP": ("UNAVAILABLE" if not math.isfinite(gap) else "TOWARD" if gap >= GAP_CUT_PCT
                else "AGAINST" if gap <= -GAP_CUT_PCT else "FLAT"),
        "PREV_DIRECTION": "ALIGNED" if prev_dir == orient else "OPPOSED" if prev_dir == -orient else "FLAT",
        "PREV_RANGE": tercile(prev_range / unit, cuts.get("prev_range_terciles", ()), ("NARROW", "NORMAL", "WIDE"))
        if cuts.get("prev_range_terciles") else "UNAVAILABLE",
        "VOL_REGIME": vol,
        "VOL_TREND": classify_vol_trend(ratio),
        "COMPRESSION": comp,
        "SEGMENT": segment_of(b),
        "APPROACH": tercile(speed, cuts.get("approach_terciles", ()), ("SLOW", "NORMAL", "FAST"))
        if cuts.get("approach_terciles") else "UNAVAILABLE",
        "CANDLE": "STRONG" if body >= STRONG_BODY_UNITS else "AGAINST" if body < 0 else "MODERATE",
        "CONSECUTIVE": "RUN3" if run >= 3 else "NO",
        "CROSSING_NUMBER": "FIRST" if k == 1 else "REPEATED",
        "EARLY_RANGE": early,
        "OPPOSITE_VISITED": "YES" if visited else "NO",
        "CONFIRMATION": confirm if kind == KIND_CROSS else kind,
    }


def condition_description() -> dict[str, str]:
    return {
        "OPEN_POSITION": "INSIDE: session opened at or inside the level (oriented); OUTSIDE: opened beyond it and "
                         "re-armed after a close back by reset_units*u",
        "GAP": f"oriented open-vs-previous-close gap: TOWARD >= +{GAP_CUT_PCT}%, AGAINST <= -{GAP_CUT_PCT}%",
        "PREV_DIRECTION": "previous session closed in the crossing direction (ALIGNED) or against it (OPPOSED)",
        "PREV_RANGE": "previous-session range in units u, discovery terciles NARROW / NORMAL / WIDE",
        "VOL_REGIME": "log ATR% at the event bar versus discovery terciles for the same time-of-day slot",
        "VOL_TREND": f"ATR / ATR {VOL_TREND_LAG} bars earlier: <= {VOL_TREND_CUTS[0]} CONTRACTING, >= "
                     f"{VOL_TREND_CUTS[1]} EXPANDING",
        "COMPRESSION": "trailing 12-bar log range minus its discovery time-of-day mean in the discovery bottom decile "
                       "(the M3.4 VC01 definition)",
        "SEGMENT": "time-of-day segment of the event bar (tod.nse.v1)",
        "APPROACH": "oriented close-to-close move over the 6 bars before the event (units u), discovery terciles "
                    "of real crossing events",
        "CANDLE": f"oriented body of the event bar: STRONG >= {STRONG_BODY_UNITS}u, AGAINST < 0",
        "CONSECUTIVE": "RUN3: at least 3 consecutive bars (ending at the event bar) closing in the crossing direction",
        "CROSSING_NUMBER": "FIRST crossing episode of the session or REPEATED",
        "EARLY_RANGE": "first-30-minute range in units u, discovery terciles (BEFORE_0945 if the event is earlier)",
        "OPPOSITE_VISITED": "the opposite previous-session level was traded earlier in the session",
        "CONFIRMATION": "crossing bar close: CLOSE / MARGINAL / WICK (other families: the family kind)",
    }


__all__ = ["BARS_PER_SESSION", "BreakoutPolicy", "CONDITION_NAMES", "CORE_VERSION", "CrossingEvent", "FAMILIES",
           "HORIZON_BARS", "HORIZON_LABELS", "KIND_CLOSE", "KIND_CROSS", "KIND_FAILED", "OUTCOME_CLASSES",
           "SEGMENTS", "VOL_LEVEL_CUTS", "VOL_TREND_CUTS", "VOL_TREND_LAG", "atr_model_log_range", "canonical_hash",
           "classify_vol_level", "classify_vol_trend", "condition_description", "event_conditions", "family_of",
           "favourable", "measure_path", "percentile_from_grid", "policy_description", "scan_crossings",
           "segment_of", "session_end_reason", "tercile", "trailing_log_range", "wilder_atr"]
