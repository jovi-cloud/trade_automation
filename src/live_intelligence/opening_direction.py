"""Opening-direction bias engine (opening_direction.m36.v1): deterministic, explainable, offline.

Reads the completed 5-minute bars of one NSE session (09:15-15:30, 75 bars, bar b closes at
09:20 + 5b) and maintains a directional bias with explicit, versioned transition rules. Shared
verbatim by the M3.6 research replay and any future live integration; it performs no I/O, places no
orders and never changes trading decisions.

Units: u = ATR(14) Wilder of 5-minute bars at the previous session's final close (points). The
session open O is the open of bar 0. D_b = (close_b - O) / u.

States: UNCONFIRMED, PROVISIONAL_BULLISH / _BEARISH, CONFIRMED_BULLISH / _BEARISH, FINAL_BULLISH / _BEARISH.

Rules evaluated at the close of bar b, using bars 0..b only:
  PROVISIONAL  before a lock and up to the lock deadline: |D_b| >= prov_disp gives PROVISIONAL in the sign of
               D_b, otherwise UNCONFIRMED. Provisional bias may change freely; it is not a commitment.
  CONFIRMED    earliest_bar <= b <= lock_deadline_bar - hold_bars, direction d = sign(D_b), and
               d * D_b >= conf_disp (per volatility regime when regime_conf is set), path efficiency
               |close_b - O| / sum|close_i - close_{i-1}| (close_{-1} = O) >= min_eff, and, when require_break:
               b >= 1: close_b beyond every earlier high (bullish) / low (bearish) of the session;
               b == 0: close location (close - low) / (high - low) >= first_bar_clv (bullish) or <= 1 - first_bar_clv.
  FINAL        hold_bars == 0: the confirming bar locks at once. Otherwise each following bar must keep
               d * D >= conf_disp; at confirmation bar + hold_bars the bias locks. A failed hold is an invalid
               confirmation and the search continues (the same bar may confirm afresh).
  NO BIAS      no lock by lock_deadline_bar: UNCONFIRMED for the rest of the session (no forced direction).
  REVERSAL     only when allow_reversal, at most once, at bars after the lock and up to rev_cutoff_bar: the close
               moved >= rev_disp u against the lock-bar close, is on the opposite side of O, and (when
               rev_beyond_range) beyond the session low (bullish lock) / high (bearish lock) known at the lock bar.
               The bias becomes FINAL in the opposite direction and never changes again. A single opposite candle
               cannot trigger it unless it meets all of these conditions.
Decisions are never rewritten: the result for bars 0..b is identical whether or not later bars exist.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from .core import canonical_hash, wilder_atr

OPENING_DIRECTION_VERSION = "opening_direction.m36.v1"
BARS_PER_SESSION = 75
SESSION_START_MINUTE = 9 * 60 + 15
HORIZONS: tuple[tuple[str, int], ...] = (("NOON", 32), ("13:00", 44), ("CLOSE", 74))
HORIZON_BAR = dict(HORIZONS)
REGIMES = ("LOW", "NORMAL", "HIGH")

UNCONFIRMED = "UNCONFIRMED"
PROVISIONAL_BULLISH = "PROVISIONAL_BULLISH"
PROVISIONAL_BEARISH = "PROVISIONAL_BEARISH"
CONFIRMED_BULLISH = "CONFIRMED_BULLISH"
CONFIRMED_BEARISH = "CONFIRMED_BEARISH"
FINAL_BULLISH = "FINAL_BULLISH"
FINAL_BEARISH = "FINAL_BEARISH"
STATES = (UNCONFIRMED, PROVISIONAL_BULLISH, PROVISIONAL_BEARISH, CONFIRMED_BULLISH, CONFIRMED_BEARISH,
          FINAL_BULLISH, FINAL_BEARISH)
_PROV = {1: PROVISIONAL_BULLISH, -1: PROVISIONAL_BEARISH}
_CONF = {1: CONFIRMED_BULLISH, -1: CONFIRMED_BEARISH}
_FINAL = {1: FINAL_BULLISH, -1: FINAL_BEARISH}
_WORD = {1: "bullish", -1: "bearish", 0: "none"}

OPENING_PACK_SCHEMA = "qorvex.opening_direction_evidence.v1"
OPENING_PACK_RELATIVE = Path("data/historical_intelligence/live_evidence/qorvex_opening_direction_evidence_v1.json")


def bar_close_time(b: int) -> str:
    m = SESSION_START_MINUTE + 5 * (b + 1)
    return f"{m // 60:02d}:{m % 60:02d}"


@dataclass(frozen=True)
class BiasPolicy:
    name: str = "G"
    conf_disp: float = 1.5
    require_break: bool = True
    first_bar_clv: float = 0.7
    min_eff: float = 0.0
    earliest_bar: int = 0
    lock_deadline_bar: int = 11
    hold_bars: int = 0
    prov_disp: float = 0.25
    allow_reversal: bool = False
    rev_disp: float = 2.0
    rev_beyond_range: bool = True
    rev_cutoff_bar: int | None = None
    regime_conf: tuple[float, float, float] | None = None

    def validate(self) -> None:
        if not 0 <= self.earliest_bar <= self.lock_deadline_bar - self.hold_bars:
            raise ValueError("earliest_bar must not exceed lock_deadline_bar - hold_bars")
        if self.lock_deadline_bar >= BARS_PER_SESSION - 1 or self.hold_bars < 0:
            raise ValueError("invalid lock deadline / hold")
        if self.conf_disp <= 0 or self.rev_disp <= 0 or self.prov_disp < 0:
            raise ValueError("thresholds must be positive")
        if self.regime_conf is not None and (len(self.regime_conf) != 3 or min(self.regime_conf) <= 0):
            raise ValueError("regime_conf needs three positive values (LOW, NORMAL, HIGH)")

    def conf_for(self, regime: str | None) -> float:
        if self.regime_conf is None or regime not in REGIMES:
            return self.conf_disp
        return float(self.regime_conf[REGIMES.index(regime)])

    def cutoff(self) -> int:
        return BARS_PER_SESSION - 1 if self.rev_cutoff_bar is None else int(self.rev_cutoff_bar)

    def describe(self) -> dict[str, Any]:
        d = asdict(self)
        d["regime_conf"] = None if self.regime_conf is None else [float(x) for x in self.regime_conf]
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "BiasPolicy":
        kw = dict(d)
        if kw.get("regime_conf") is not None:
            kw["regime_conf"] = tuple(float(x) for x in kw["regime_conf"])
        return cls(**kw)


@dataclass(frozen=True)
class SessionContext:
    unit: float
    prev_close: float | None = None
    pdh: float | None = None
    pdl: float | None = None
    regime: str | None = None


@dataclass
class BiasResult:
    version: str
    policy: str
    bars_seen: int
    state: str
    current_direction: int
    initial_direction: int
    initial_bar: int | None
    confirm_bar: int | None
    lock_bar: int | None
    lock_direction: int
    lock_reason: str | None
    reversal_allowed: bool
    reversal_used: bool
    reversal_bar: int | None
    reversal_reason: str | None
    window_closed: bool
    evidence_class: str
    supporting: list[str] = field(default_factory=list)
    contradicting: list[str] = field(default_factory=list)
    invalidation: str | None = None
    transitions: list[dict[str, Any]] = field(default_factory=list)
    lock_metrics: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def regime_of(unit: float, prev_close: float, cuts: Sequence[float] | None) -> str | None:
    """Tercile of log(u as % of the previous close) against frozen discovery cut points."""
    if cuts is None or not prev_close or not unit or unit <= 0:
        return None
    x = math.log(unit / prev_close * 100)
    return REGIMES[0] if x < cuts[0] else (REGIMES[1] if x < cuts[1] else REGIMES[2])


def context_from_history(prev_h: Sequence[float], prev_l: Sequence[float], prev_c: Sequence[float],
                         prev_session_bars: int = BARS_PER_SESSION,
                         regime_cuts: Sequence[float] | None = None) -> SessionContext:
    """Session context from completed earlier bars (oldest first; the last prev_session_bars are the previous
    session). Needs at least ATR period bars; several sessions make u match the full-history value."""
    atr = wilder_atr(prev_h, prev_l, prev_c)
    u = float(atr[-1]) if len(atr) and np.isfinite(atr[-1]) else float("nan")
    ph, pl = prev_h[-prev_session_bars:], prev_l[-prev_session_bars:]
    pc = float(prev_c[-1])
    return SessionContext(unit=u, prev_close=pc, pdh=float(max(ph)), pdl=float(min(pl)),
                          regime=regime_of(u, pc, regime_cuts))


def evaluate_session(o: Sequence[float], h: Sequence[float], l: Sequence[float], c: Sequence[float],  # noqa: E741
                     ctx: SessionContext, policy: BiasPolicy) -> BiasResult:
    """Bias after the completed bars given (bars 0..len-1 of the current session)."""
    n = min(len(c), BARS_PER_SESSION)
    pol = policy
    u = float(ctx.unit)
    thr = pol.conf_for(ctx.regime)
    hold = pol.hold_bars
    deadline = pol.lock_deadline_bar
    res = BiasResult(version=OPENING_DIRECTION_VERSION, policy=pol.name, bars_seen=n, state=UNCONFIRMED,
                     current_direction=0, initial_direction=0, initial_bar=None, confirm_bar=None, lock_bar=None,
                     lock_direction=0, lock_reason=None, reversal_allowed=pol.allow_reversal, reversal_used=False,
                     reversal_bar=None, reversal_reason=None, window_closed=False, evidence_class="NO_DATA")
    if n == 0 or not (u > 0) or not math.isfinite(u):
        res.evidence_class = "NO_DATA" if n == 0 else "UNIT_UNAVAILABLE"
        return res
    O = float(o[0])
    state = UNCONFIRMED
    pend_dir, pend_bar = 0, -1
    lock_dir, lock_bar = 0, -1
    lock_close = lock_hi = lock_lo = float("nan")
    hi_prev, lo_prev = -math.inf, math.inf
    path, prev_c = 0.0, O

    def move(b: int, new: str, reason: str) -> None:
        nonlocal state
        if new != state:
            res.transitions.append({"bar": b, "time": bar_close_time(b), "from": state, "to": new, "reason": reason})
            state = new

    for b in range(n):
        cb, hb, lb = float(c[b]), float(h[b]), float(l[b])
        path += abs(cb - prev_c)
        prev_c = cb
        D = (cb - O) / u
        eff = abs(cb - O) / path if path > 0 else 0.0
        if lock_dir == 0:
            if pend_dir != 0:
                if pend_dir * D < thr:
                    move(b, _PROV[1] if D >= pol.prov_disp else _PROV[-1] if D <= -pol.prov_disp else UNCONFIRMED,
                         f"invalid confirmation: close {D:+.2f}u from open no longer meets {thr:.2f}u")
                    pend_dir, pend_bar = 0, -1
                elif b == pend_bar + hold:
                    lock_dir, lock_bar = pend_dir, b
                    res.lock_reason = (f"{_WORD[lock_dir]} confirmation at {bar_close_time(res.confirm_bar)} held "
                                       f"{hold} bar(s); close {D:+.2f}u from open")
                    move(b, _FINAL[lock_dir], res.lock_reason)
                    pend_dir, pend_bar = 0, -1
            if lock_dir == 0 and pend_dir == 0 and pol.earliest_bar <= b <= deadline - hold:
                d = 1 if D > 0 else (-1 if D < 0 else 0)
                ok = d != 0 and d * D >= thr and eff >= pol.min_eff
                why = f"close {D:+.2f}u from open (threshold {thr:.2f}u), path efficiency {eff:.2f}"
                if ok and pol.require_break:
                    if b == 0:
                        clv = (cb - lb) / (hb - lb) if hb > lb else 0.5
                        ok = clv >= pol.first_bar_clv if d > 0 else clv <= 1 - pol.first_bar_clv
                        why += f", first-candle close location {clv:.2f}"
                    else:
                        ok = cb > hi_prev if d > 0 else cb < lo_prev
                        why += (f", close beyond the session {'high' if d > 0 else 'low'} so far "
                                f"{hi_prev if d > 0 else lo_prev:.2f}")
                if ok:
                    res.confirm_bar = b
                    res.lock_metrics = {"disp_u": round(D, 4), "efficiency": round(eff, 4)}
                    if hold == 0:
                        lock_dir, lock_bar = d, b
                        res.lock_reason = f"{_WORD[d]} confirmed and locked: {why}"
                        move(b, _FINAL[d], res.lock_reason)
                    else:
                        pend_dir, pend_bar = d, b
                        move(b, _CONF[d], f"{_WORD[d]} confirmation: {why}; hold {hold} bar(s) before lock")
            if lock_dir == 0 and pend_dir == 0:
                if b > deadline:
                    if not res.window_closed:
                        res.window_closed = True
                        res.transitions.append({"bar": b, "time": bar_close_time(b), "from": state,
                                                "to": UNCONFIRMED, "reason": f"no confirmation by "
                                                f"{bar_close_time(deadline)}: no reliable bias for this session"})
                        state = UNCONFIRMED
                else:
                    pdir = 1 if D >= pol.prov_disp else (-1 if D <= -pol.prov_disp else 0)
                    move(b, _PROV[pdir] if pdir else UNCONFIRMED,
                         f"close {D:+.2f}u from open" + ("" if pdir else f" (inside +/-{pol.prov_disp}u)"))
            if lock_dir != 0 and lock_bar == b:
                lock_close = cb
                lock_hi, lock_lo = max(hi_prev, hb), min(lo_prev, lb)
        elif pol.allow_reversal and not res.reversal_used and lock_bar < b <= pol.cutoff():
            against = -lock_dir * (cb - lock_close) / u
            ok = against >= pol.rev_disp and (-lock_dir) * D > 0
            if ok and pol.rev_beyond_range:
                ok = cb < lock_lo if lock_dir > 0 else cb > lock_hi
            if ok:
                old = lock_dir
                lock_dir = -lock_dir
                res.reversal_used, res.reversal_bar = True, b
                res.reversal_reason = (f"{_WORD[old]} bias invalidated: close {against:.2f}u against the lock close "
                                       f"(threshold {pol.rev_disp}u), on the {_WORD[-old]} side of the open"
                                       + (f", beyond the session {'low' if old > 0 else 'high'} at lock "
                                          f"{lock_lo if old > 0 else lock_hi:.2f}" if pol.rev_beyond_range else ""))
                move(b, _FINAL[lock_dir], res.reversal_reason + "; reversal allowance used")
        if res.initial_direction == 0:
            sd = lock_dir if lock_dir else pend_dir
            if not sd and state in (PROVISIONAL_BULLISH, PROVISIONAL_BEARISH):
                sd = 1 if state == PROVISIONAL_BULLISH else -1
            if sd:
                res.initial_direction, res.initial_bar = sd, b
        hi_prev, lo_prev = max(hi_prev, hb), min(lo_prev, lb)

    res.state = state
    res.current_direction = lock_dir if lock_dir else 0
    if lock_bar >= 0:
        res.lock_bar = lock_bar
        res.lock_direction = lock_dir if not res.reversal_used else -lock_dir
    _explain(res, o, h, l, c, n, O, u, pol, lock_close, lock_hi, lock_lo)
    return res


def _explain(res: BiasResult, o, h, l, c, n, O, u, pol, lock_close, lock_hi, lock_lo) -> None:  # noqa: E741
    d = res.current_direction
    cl = float(c[n - 1])
    if res.lock_bar is None:
        res.evidence_class = "NO_RELIABLE_BIAS" if res.window_closed else (
            "CONFIRMING" if res.state in (CONFIRMED_BULLISH, CONFIRMED_BEARISH) else "AWAITING_CONFIRMATION")
    elif res.reversal_used:
        res.evidence_class = "REVERSED"
    else:
        res.evidence_class = "LOCKED_EARLY" if res.lock_bar <= 2 else "LOCKED"
    look = d if d else (1 if res.state.endswith("BULLISH") else (-1 if res.state.endswith("BEARISH") else 0))
    if look == 0:
        res.supporting.append(f"close {(cl - O) / u:+.2f}u from the open; no direction meets the rules yet")
        return
    first_dir = 1 if float(c[0]) > float(o[0]) else (-1 if float(c[0]) < float(o[0]) else 0)
    if first_dir == look:
        res.supporting.append(f"first candle {_WORD[look]} (body {(float(c[0]) - float(o[0])) / u:+.2f}u)")
    elif first_dir:
        res.contradicting.append(f"first candle {_WORD[first_dir]} (body {(float(c[0]) - float(o[0])) / u:+.2f}u)")
    res.supporting.append(f"latest close {(cl - O) / u:+.2f}u from the open")
    if res.lock_reason:
        res.supporting.append(res.lock_reason)
    against = [b for b in range(n) if (float(c[b]) - float(o[b])) * look < 0]
    if against:
        res.contradicting.append(f"{len(against)} of {n} candles closed {_WORD[-look]}")
    ext = max(float(x) for x in h[:n]) if look > 0 else min(float(x) for x in l[:n])
    retr = (ext - cl) * look / u
    if retr > 0:
        res.contradicting.append(f"retraced {retr:.2f}u from the session {'high' if look > 0 else 'low'}")
    if (cl - O) * look < 0:
        res.contradicting.append("price is back on the other side of the open")
    if res.lock_bar is not None and d and pol.allow_reversal and not res.reversal_used:
        if res.bars_seen - 1 < pol.cutoff():
            lvl = min(lock_lo, lock_close - pol.rev_disp * u, O) if d > 0 else max(lock_hi, lock_close + pol.rev_disp * u, O)
            if not pol.rev_beyond_range:
                lvl = min(lock_close - pol.rev_disp * u, O) if d > 0 else max(lock_close + pol.rev_disp * u, O)
            res.invalidation = (f"one reversal allowed until {bar_close_time(pol.cutoff())}: a 5-minute close "
                                f"{'below' if d > 0 else 'above'} about {lvl:.2f} reverses the bias once")
        else:
            res.invalidation = "reversal window closed; bias held for the session"
    elif res.lock_bar is not None:
        res.invalidation = ("reversal allowance used; bias held for the session" if res.reversal_used
                            else "no reversal permitted by this policy; bias held for the session")


def replay_session(o, h, l, c, ctx: SessionContext, policy: BiasPolicy) -> list[BiasResult]:  # noqa: E741
    """Snapshot after every completed bar, each computed only from the bars available at that moment."""
    return [evaluate_session(o[:b + 1], h[:b + 1], l[:b + 1], c[:b + 1], ctx, policy) for b in range(len(c))]


def load_opening_pack(path: str | Path) -> dict[str, Any]:
    """Load and verify a frozen opening-direction evidence pack (content hash over everything else)."""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if d.get("schema") != OPENING_PACK_SCHEMA:
        raise ValueError(f"unexpected pack schema {d.get('schema')!r}")
    want = d.get("content_hash")
    body = {k: v for k, v in d.items() if k != "content_hash"}
    if canonical_hash(body) != want:
        raise ValueError("opening evidence pack content hash mismatch")
    return d


__all__ = ["BARS_PER_SESSION", "BiasPolicy", "BiasResult", "CONFIRMED_BEARISH", "CONFIRMED_BULLISH",
           "FINAL_BEARISH", "FINAL_BULLISH", "HORIZONS", "HORIZON_BAR", "OPENING_DIRECTION_VERSION",
           "OPENING_PACK_RELATIVE", "OPENING_PACK_SCHEMA", "PROVISIONAL_BEARISH", "PROVISIONAL_BULLISH", "REGIMES",
           "STATES", "SessionContext", "UNCONFIRMED", "bar_close_time", "context_from_history", "evaluate_session",
           "load_opening_pack", "regime_of", "replay_session"]
