"""QORVEX M3.7: continuous price-action intelligence (price_action.m37.v1). Research stage; NOT ACTIVATED.

Interprets each completed 5-minute candle as additional evidence in the contest between buying and selling
pressure, as far as it can be inferred from OHLC alone. Everything here is PRICE-ACTION-DERIVED: OHLC does not
reveal aggressive buying or selling, order flow or volume, and nothing in this module claims otherwise.

Per completed bar (u = ATR(14) of 5-minute bars at the previous session's final close; pc = previous close in
the session, the session open for the first bar; mid = (high + low) / 2; "session high/low so far" excludes the
current bar), six buying and six mirrored selling components, each >= 0 and in units of u:

    component       buying side                                   selling side
    PROGRESS        max(c - pc, 0)                                max(pc - c, 0)
    CLOSE_LOCATION  2 * max(c - mid, 0)                           2 * max(mid - c, 0)
    WICK_REJECTION  lower wick: min(o, c) - l (sellers rejected)  upper wick: h - max(o, c) (buyers rejected)
    RECOVERY        c - prev_low if l < prev_low < c              prev_high - c if h > prev_high > c
    EXTENSION       max(c - session_high_so_far, 0)               max(session_low_so_far - c, 0)
    DEFENCE         max(l - prev_low, 0) if c >= pc               max(prev_high - h, 0) if c <= pc

Raw bar evidence is the equal-weight sum of each side (weights fixed a priori, not fitted). Amplitudes are
bias-corrected exponentially weighted averages of the raw evidence (half-life HALF_LIFE_BARS), reset at every
session open, so they remember the sequence but let old evidence fade. BUY and SELL amplitudes are computed
independently and never normalised against each other: both can be high (volatile contest) or both low (quiet).

Calibration (frozen, from DISCOVERY sessions only, never fitted to outcomes): each amplitude is reported in u
and as its percentile within the discovery distribution of that same amplitude; state thresholds are
quantiles of |BUY - SELL| on discovery bars. A percentile is a position in the historical distribution, not a
probability of anything.

Narrative states: NEUTRAL, BULLISH, BEARISH, TRANSITIONING. A directional state is entered only when the net
amplitude reaches the entry threshold with the dominant side at or above its discovery median; it is left only
through TRANSITIONING (when net falls below the exit threshold, or when the opposite side's raw evidence has
outweighed it for CONTRADICTION_BARS consecutive bars), so a single opposite candle can never reverse the
interpretation in one step, and an interpretation cannot survive repeated contradiction.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from .core import canonical_hash, wilder_atr

PRICE_ACTION_VERSION = "price_action.m37.v1"
BARS_PER_SESSION = 75
SESSION_START_MINUTE = 9 * 60 + 15
HALF_LIFE_BARS = 3.0
DECAY = 0.5 ** (1.0 / HALF_LIFE_BARS)
CONTRADICTION_BARS = 3
NEUTRAL_RETURN_BARS = 3
WEAKENING_BARS = 2
COMPONENTS = ("PROGRESS", "CLOSE_LOCATION", "WICK_REJECTION", "RECOVERY", "EXTENSION", "DEFENCE")

NEUTRAL, BULLISH, BEARISH, TRANSITIONING = "NEUTRAL", "BULLISH", "BEARISH", "TRANSITIONING"
STATES = (NEUTRAL, BULLISH, BEARISH, TRANSITIONING)
STATE_DIR = {NEUTRAL: 0, BULLISH: 1, BEARISH: -1, TRANSITIONING: 0}
CONVICTIONS = ("WEAK", "MODERATE", "STRONG")
BANDS = ((50, "LOW"), (80, "MODERATE"), (95, "HIGH"), (101, "EXTREME"))

# event codes (bit flags)
EV_UP_EXTENSION = 1
EV_DOWN_EXTENSION = 2
EV_REJECTED_ADVANCE = 4
EV_REJECTED_DECLINE = 8
EV_RECOVERY_UP = 16
EV_RECOVERY_DOWN = 32
EV_WEAKENING = 64
EV_STRENGTHENING = 128
EV_INDECISION = 256
EVENTS = {EV_UP_EXTENSION: "UP_EXTENSION", EV_DOWN_EXTENSION: "DOWN_EXTENSION",
          EV_REJECTED_ADVANCE: "REJECTED_ADVANCE", EV_REJECTED_DECLINE: "REJECTED_DECLINE",
          EV_RECOVERY_UP: "RECOVERY_UP", EV_RECOVERY_DOWN: "RECOVERY_DOWN", EV_WEAKENING: "WEAKENING",
          EV_STRENGTHENING: "STRENGTHENING", EV_INDECISION: "INDECISION"}
_EV_TEXT = {
    "UP_EXTENSION": "buyers extended to a new session high close",
    "DOWN_EXTENSION": "sellers extended to a new session low close",
    "REJECTED_ADVANCE": "an advance to a new session high was rejected and closed back below it",
    "REJECTED_DECLINE": "a decline to a new session low was rejected and closed back above it",
    "RECOVERY_UP": "buyers recovered a break of the previous candle's low",
    "RECOVERY_DOWN": "sellers reversed a break of the previous candle's high",
    "WEAKENING": "the dominant side's pressure weakened for consecutive candles",
    "STRENGTHENING": "the dominant side's pressure strengthened for consecutive candles",
    "INDECISION": "both sides were quiet and the candle body was small (indecision)",
}
BUY_SIDE_EVENTS = EV_UP_EXTENSION | EV_REJECTED_DECLINE | EV_RECOVERY_UP
SELL_SIDE_EVENTS = EV_DOWN_EXTENSION | EV_REJECTED_ADVANCE | EV_RECOVERY_DOWN
MILESTONE_EVENTS = EV_REJECTED_ADVANCE | EV_REJECTED_DECLINE | EV_RECOVERY_UP | EV_RECOVERY_DOWN | EV_WEAKENING

PRICE_ACTION_PACK_SCHEMA = "qorvex.price_action_evidence.v1"
PRICE_ACTION_PACK_RELATIVE = Path("data/historical_intelligence/live_evidence/qorvex_price_action_evidence_v2.json")


def bar_close_time(b: int) -> str:
    m = SESSION_START_MINUTE + 5 * (b + 1)
    return f"{m // 60:02d}:{m % 60:02d}"


@dataclass(frozen=True)
class PressureCalibration:
    """Frozen discovery-distribution calibration (101-point quantile grids and |net| thresholds)."""
    buy_grid: tuple[float, ...]
    sell_grid: tuple[float, ...]
    net_entry: float
    net_exit: float
    conviction_cuts: tuple[float, float]
    half_life_bars: float = HALF_LIFE_BARS
    sample: str = "DISCOVERY eligible sessions"

    def validate(self) -> None:
        if not self.half_life_bars > 0:
            raise ValueError("half_life_bars must be positive")
        if len(self.buy_grid) != 101 or len(self.sell_grid) != 101:
            raise ValueError("quantile grids need 101 points")
        if not 0 < self.net_exit < self.net_entry:
            raise ValueError("need 0 < net_exit < net_entry")
        if not self.conviction_cuts[0] <= self.conviction_cuts[1]:
            raise ValueError("conviction cuts must be ordered")

    def percentile(self, value: float, side: str) -> int:
        grid = self.buy_grid if side == "BUY" else self.sell_grid
        return int(np.searchsorted(np.asarray(grid), value, side="right")) - 1 if value >= grid[0] else 0

    def describe(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "PressureCalibration":
        return cls(buy_grid=tuple(float(x) for x in d["buy_grid"]), sell_grid=tuple(float(x) for x in d["sell_grid"]),
                   net_entry=float(d["net_entry"]), net_exit=float(d["net_exit"]),
                   conviction_cuts=(float(d["conviction_cuts"][0]), float(d["conviction_cuts"][1])),
                   half_life_bars=float(d.get("half_life_bars", HALF_LIFE_BARS)), sample=d.get("sample", "DISCOVERY eligible sessions"))


def band(pct: int | None) -> str | None:
    if pct is None:
        return None
    return next(name for top, name in BANDS if pct < top)


def bar_components(o: float, h: float, l: float, c: float, pc: float, prev_h: float | None, prev_l: float | None,
                   s_hi: float | None, s_lo: float | None, u: float) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """(buying components, selling components) of one completed bar, each >= 0, in u (order = COMPONENTS)."""
    mid = (h + l) / 2.0
    bp = max(c - pc, 0.0)
    sp = max(pc - c, 0.0)
    bc = 2.0 * max(c - mid, 0.0)
    sc = 2.0 * max(mid - c, 0.0)
    bw = min(o, c) - l
    sw = h - max(o, c)
    br = sr = be = se = bd = sd = 0.0
    if prev_l is not None and l < prev_l < c:
        br = c - prev_l
    if prev_h is not None and h > prev_h > c:
        sr = prev_h - c
    if s_hi is not None:
        be = max(c - s_hi, 0.0)
        se = max(s_lo - c, 0.0)
    if prev_l is not None and c >= pc:
        bd = max(l - prev_l, 0.0)
    if prev_h is not None and c <= pc:
        sd = max(prev_h - h, 0.0)
    return ((bp / u, bc / u, bw / u, br / u, be / u, bd / u), (sp / u, sc / u, sw / u, sr / u, se / u, sd / u))


@dataclass
class PressureState:
    """Numbers and codes after one bar (text is produced on demand by PressureNarrator.explain())."""
    bar: int
    time: str
    status: str
    buy_raw: float
    sell_raw: float
    buy_amp: float
    sell_amp: float
    buy_pct: int | None
    sell_pct: int | None
    net: float
    net_change: float
    state: str
    prev_state: str
    direction: int
    conviction: str | None
    transition_from: str | None
    events: int
    bars_in_state: int
    buy_parts: tuple[float, ...] = ()
    sell_parts: tuple[float, ...] = ()

    @property
    def event_names(self) -> tuple[str, ...]:
        return tuple(n for k, n in EVENTS.items() if self.events & k)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["event_names"] = list(self.event_names)
        d["buy_band"], d["sell_band"] = band(self.buy_pct), band(self.sell_pct)
        return d


def _valid_bar(o, h, l, c) -> bool:  # noqa: E741
    vals = (o, h, l, c)
    if any(v is None for v in vals):
        return False
    try:
        o, h, l, c = (float(v) for v in vals)  # noqa: E741
    except (TypeError, ValueError):
        return False
    if not all(math.isfinite(v) for v in (o, h, l, c)):
        return False
    return h >= max(o, c) and l <= min(o, c) and h >= l


class PressureNarrator:
    """Persistent, deterministic, candle-by-candle interpreter for ONE session (reset at every session open).

    update() must be fed completed bars in order; a bar index already processed is ignored (idempotent
    re-delivery), an invalid candle is rejected without changing state, a skipped index is flagged as a gap.
    With calibration=None only amplitudes are produced (used to build the calibration) and the state stays
    NEUTRAL.
    """

    def __init__(self, unit: float, calibration: PressureCalibration | None = None,
                 half_life_bars: float = HALF_LIFE_BARS) -> None:
        self.unit = float(unit) if unit is not None else float("nan")
        self.cal = calibration
        if calibration is not None:
            calibration.validate()
            half_life_bars = calibration.half_life_bars
        if not half_life_bars > 0:
            raise ValueError("half_life_bars must be positive")
        self.decay = 0.5 ** (1.0 / half_life_bars)
        self.history: list[PressureState] = []
        self.milestones: list[tuple[int, str, str]] = []
        self.rejected: list[tuple[int | None, str]] = []
        self.gaps: list[int] = []
        self._last_bar = -1
        self._open = None
        self._pc = self._ph = self._pl = None
        self._shi = self._slo = None
        self._bn = self._sn = self._den = 0.0
        self._state, self._from = NEUTRAL, None
        self._in_state = 0
        self._contra = 0
        self._neutral_run = 0
        self._entry_bar = -1
        self._entry_close = float("nan")
        self._entry_hi = self._entry_lo = float("nan")
        self._support = 0
        self._contradict = 0
        self._dom_hist: list[float] = []

    @property
    def unit_ok(self) -> bool:
        return math.isfinite(self.unit) and self.unit > 0

    @property
    def last(self) -> PressureState | None:
        return self.history[-1] if self.history else None

    def update(self, bar: int, o: float, h: float, l: float, c: float) -> PressureState | None:  # noqa: E741
        """Assess one newly completed bar; returns the new state, or None when the bar was not accepted."""
        if bar is None or bar < 0 or bar >= BARS_PER_SESSION:
            self.rejected.append((bar, "bar index outside the session"))
            return None
        if bar <= self._last_bar:
            return None
        if not _valid_bar(o, h, l, c):
            self.rejected.append((bar, "invalid or missing OHLC"))
            return None
        if not self.unit_ok:
            self.rejected.append((bar, "unit (previous-session ATR) unavailable"))
            return None
        o, h, l, c = float(o), float(h), float(l), float(c)  # noqa: E741
        if bar != self._last_bar + 1:
            self.gaps.append(bar)
        if self._open is None:
            self._open = o
            self._pc = o
        bcomp, scomp = bar_components(o, h, l, c, self._pc, self._ph, self._pl, self._shi, self._slo, self.unit)
        braw, sraw = sum(bcomp), sum(scomp)
        k = self.decay
        self._bn = k * self._bn + braw
        self._sn = k * self._sn + sraw
        self._den = k * self._den + 1.0
        bamp, samp = self._bn / self._den, self._sn / self._den
        net = bamp - samp
        prev = self.history[-1] if self.history else None
        ev = 0
        if self._shi is not None:
            if c > self._shi:
                ev |= EV_UP_EXTENSION
            if c < self._slo:
                ev |= EV_DOWN_EXTENSION
            if h > self._shi and c < self._shi:
                ev |= EV_REJECTED_ADVANCE
            if l < self._slo and c > self._slo:
                ev |= EV_REJECTED_DECLINE
        if bcomp[3] > 0:
            ev |= EV_RECOVERY_UP
        if scomp[3] > 0:
            ev |= EV_RECOVERY_DOWN
        st = self._advance(bar, net, braw, sraw, bamp, samp, c, h, l, ev)
        ev = st[1]
        state, conv = st[0], st[2]
        bpct = self.cal.percentile(bamp, "BUY") if self.cal else None
        spct = self.cal.percentile(samp, "SELL") if self.cal else None
        rng = h - l
        if bpct is not None and bpct < 50 and spct < 50 and (rng <= 0 or abs(c - o) / rng < 0.3):
            ev |= EV_INDECISION
        s = PressureState(bar=bar, time=bar_close_time(bar), status="OK" if bar == self._last_bar + 1 else "GAP",
                          buy_raw=braw, sell_raw=sraw, buy_amp=bamp, sell_amp=samp, buy_pct=bpct, sell_pct=spct,
                          net=net, net_change=net - (prev.net if prev else 0.0), state=state,
                          prev_state=prev.state if prev else NEUTRAL, direction=STATE_DIR[state], conviction=conv,
                          transition_from=self._from if state == TRANSITIONING else None, events=ev,
                          bars_in_state=self._in_state, buy_parts=bcomp, sell_parts=scomp)
        self.history.append(s)
        for k in (EV_REJECTED_ADVANCE, EV_REJECTED_DECLINE, EV_RECOVERY_UP, EV_RECOVERY_DOWN, EV_WEAKENING):
            if ev & k and (k != EV_WEAKENING or not (prev and prev.events & EV_WEAKENING)):
                self.milestones.append((bar, "EVENT", EVENTS[k]))
        self._pc, self._ph, self._pl = c, h, l
        self._shi = h if self._shi is None else max(self._shi, h)
        self._slo = l if self._slo is None else min(self._slo, l)
        self._last_bar = bar
        return s

    def _advance(self, bar, net, braw, sraw, bamp, samp, c, h, l, ev):  # noqa: E741
        cal = self.cal
        old = self._state
        if cal is None:
            self._in_state += 1
            return NEUTRAL, ev, None
        bmed, smed = cal.buy_grid[50], cal.sell_grid[50]
        new, frm = old, self._from
        d = STATE_DIR[old]
        if old in (BULLISH, BEARISH):
            against = sraw > braw if d > 0 else braw > sraw
            self._contra = self._contra + 1 if against else 0
            if d * net < cal.net_exit:
                new, frm, why = TRANSITIONING, old, "net pressure fell below the exit threshold"
            elif self._contra >= CONTRADICTION_BARS:
                new, frm, why = TRANSITIONING, old, f"opposing evidence outweighed it for {self._contra} candles"
        elif old == TRANSITIONING:
            self._neutral_run = self._neutral_run + 1 if abs(net) < cal.net_exit else 0
            if net >= cal.net_entry and bamp >= bmed:
                new = BULLISH
            elif net <= -cal.net_entry and samp >= smed:
                new = BEARISH
            elif self._neutral_run >= NEUTRAL_RETURN_BARS:
                new, frm = NEUTRAL, None
        else:
            if net >= cal.net_entry and bamp >= bmed:
                new = BULLISH
            elif net <= -cal.net_entry and samp >= smed:
                new = BEARISH
        if new != old:
            self._in_state = 1
            self._contra = 0
            self._neutral_run = 0
            if new in (BULLISH, BEARISH):
                frm = None
                self._entry_bar, self._entry_close = bar, c
                self._entry_hi, self._entry_lo = h, l
                self._support = self._contradict = 0
                self._dom_hist = []
                kind = ("RECOVERED" if old == TRANSITIONING and self._from == new else "ESTABLISHED")
                self.milestones.append((bar, kind, new))
            elif new == TRANSITIONING:
                self.milestones.append((bar, "WEAKENED", old))
            else:
                self.milestones.append((bar, "NEUTRAL", NEUTRAL))
            self._state, self._from = new, frm
        else:
            self._in_state += 1
        conv = None
        if new in (BULLISH, BEARISH):
            dd = STATE_DIR[new]
            self._entry_hi, self._entry_lo = max(self._entry_hi, h), min(self._entry_lo, l)
            if ev & (BUY_SIDE_EVENTS if dd > 0 else SELL_SIDE_EVENTS):
                self._support += 1
            if ev & (SELL_SIDE_EVENTS if dd > 0 else BUY_SIDE_EVENTS):
                self._contradict += 1
            dom = bamp if dd > 0 else samp
            self._dom_hist.append(dom)
            hist = self._dom_hist
            if len(hist) > WEAKENING_BARS:
                tail = hist[-(WEAKENING_BARS + 1):]
                if all(tail[i + 1] < tail[i] for i in range(WEAKENING_BARS)):
                    ev |= EV_WEAKENING
                elif all(tail[i + 1] > tail[i] for i in range(WEAKENING_BARS)):
                    ev |= EV_STRENGTHENING
            a = abs(net)
            conv = CONVICTIONS[0] if a < cal.conviction_cuts[0] else (
                CONVICTIONS[1] if a < cal.conviction_cuts[1] else CONVICTIONS[2])
        return new, ev, conv

    # ------------------------------------------------------------------ explanation (on demand)

    def explain(self) -> dict[str, Any]:
        """Structured evidence and deterministic narrative for the latest state (built only from history)."""
        s = self.last
        if s is None:
            return {"version": PRICE_ACTION_VERSION, "status": "NO_DATA", "narrative": "No completed candle yet."}
        side = {1: "buyers", -1: "sellers"}
        word = {BULLISH: "bullish", BEARISH: "bearish"}
        story = []
        for b, kind, what in self.milestones[-6:]:
            t = bar_close_time(b)
            if kind == "ESTABLISHED":
                story.append(f"At {t} {side[STATE_DIR[what]]} established {'upward' if what == BULLISH else 'downward'} "
                             f"control (net pressure reached the entry threshold).")
            elif kind == "RECOVERED":
                story.append(f"At {t} {side[STATE_DIR[what]]} regained control and the {word[what]} interpretation "
                             "was restored.")
            elif kind == "WEAKENED":
                story.append(f"At {t} the {word[what]} interpretation lost credibility and moved to TRANSITIONING.")
            elif kind == "NEUTRAL":
                story.append(f"At {t} neither side kept an advantage; the interpretation returned to NEUTRAL.")
            else:
                story.append(f"At {t} {_EV_TEXT[what]}.")
        supporting: list[str] = []
        contradicting: list[str] = []
        d = s.direction
        if d:
            supporting.append(f"{s.bars_in_state} candle(s) in the {word[s.state]} state since "
                              f"{bar_close_time(self._entry_bar)}; {self._support} supporting event(s)")
            move = d * (self._pc - self._entry_close) / self.unit
            (supporting if move >= 0 else contradicting).append(
                f"price {'progressed' if move >= 0 else 'gave back'} {abs(move):.2f}u since the interpretation began")
            if self._contradict:
                contradicting.append(f"{self._contradict} opposing event(s) since {bar_close_time(self._entry_bar)}")
            if self._contra:
                contradicting.append(f"opposing evidence outweighed it in the last {self._contra} candle(s)")
        own = BUY_SIDE_EVENTS if d > 0 else SELL_SIDE_EVENTS
        for n in s.event_names:
            if n == "STRENGTHENING" or (d and EVENTS_BY_NAME[n] & own):
                supporting.append(_EV_TEXT[n])
            elif d or n == "INDECISION":
                contradicting.append(_EV_TEXT[n])
        if s.state == BULLISH:
            inval = (f"a 5-minute close below {self._entry_lo:.2f} (lowest price since the interpretation began), "
                     f"net pressure below {self.cal.net_exit:.2f}u, or selling evidence outweighing buying for "
                     f"{CONTRADICTION_BARS} consecutive candles")
        elif s.state == BEARISH:
            inval = (f"a 5-minute close above {self._entry_hi:.2f} (highest price since the interpretation began), "
                     f"net pressure above -{self.cal.net_exit:.2f}u, or buying evidence outweighing selling for "
                     f"{CONTRADICTION_BARS} consecutive candles")
        elif self.cal is not None:
            inval = (f"a directional interpretation needs net pressure beyond +/-{self.cal.net_entry:.2f}u with the "
                     "dominant side at or above its historical median")
        else:
            inval = "calibration unavailable: amplitudes only"
        if s.state != s.prev_state:
            changed = f"State changed from {s.prev_state} to {s.state} on the {s.time} candle."
        elif s.event_names:
            changed = f"The {s.time} candle added: " + "; ".join(_EV_TEXT[n] for n in s.event_names) + "."
        else:
            changed = f"The {s.time} candle did not change the interpretation."
        lead = (f"BUY amplitude {s.buy_amp:.2f}u ({_pct(s.buy_pct)}), SELL amplitude {s.sell_amp:.2f}u "
                f"({_pct(s.sell_pct)}).")
        if s.state in (BULLISH, BEARISH):
            now = f"Current interpretation: {s.state} ({s.conviction} conviction, price-action-derived)."
        elif s.state == TRANSITIONING:
            lean = "buyers" if s.net > 0 else "sellers" if s.net < 0 else "neither side"
            now = (f"Current interpretation: TRANSITIONING from {s.transition_from}; {lean} hold the slight edge "
                   "but confirmation is still developing.")
        else:
            now = "Current interpretation: NEUTRAL; no side has a sustained price-action advantage."
        return {"version": PRICE_ACTION_VERSION, "bar": s.bar, "time": s.time, "status": s.status,
                "state": s.state, "conviction": s.conviction, "direction": s.direction,
                "buy_amplitude_u": round(s.buy_amp, 4), "sell_amplitude_u": round(s.sell_amp, 4),
                "buy_percentile": s.buy_pct, "sell_percentile": s.sell_pct, "buy_band": band(s.buy_pct),
                "sell_band": band(s.sell_pct), "net_u": round(s.net, 4), "net_change_u": round(s.net_change, 4),
                "events": list(s.event_names), "supporting": supporting, "contradicting": contradicting,
                "invalidation": inval, "what_changed": changed,
                "narrative": " ".join(story + [changed, now, lead]),
                "wording": "price-action-derived pressure from OHLC only; percentiles are historical positions, "
                           "not probabilities"}


EVENTS_BY_NAME = {v: k for k, v in EVENTS.items()}


def _pct(p: int | None) -> str:
    return "uncalibrated" if p is None else f"{p}th percentile of history, {band(p)}"


def unit_from_history(h: Sequence[float], l: Sequence[float], c: Sequence[float]) -> float:  # noqa: E741
    """u for the next session: ATR(14) of the prior sessions' continuous 5-minute bars at their final close."""
    a = wilder_atr(h, l, c)
    return float(a[-1]) if a.size and np.isfinite(a[-1]) else float("nan")


def run_session(o: Sequence[float], h: Sequence[float], l: Sequence[float], c: Sequence[float],  # noqa: E741
                unit: float, calibration: PressureCalibration | None,
                half_life_bars: float = HALF_LIFE_BARS) -> PressureNarrator:
    nar = PressureNarrator(unit, calibration, half_life_bars)
    for b in range(min(len(c), BARS_PER_SESSION)):
        nar.update(b, o[b], h[b], l[b], c[b])
    return nar


def build_calibration(buy_amps: np.ndarray, sell_amps: np.ndarray, entry_q: float = 0.70,
                      exit_q: float = 0.40, half_life_bars: float = HALF_LIFE_BARS) -> PressureCalibration:
    """Frozen calibration from amplitude samples (pass the DISCOVERY sample only)."""
    b = np.asarray(buy_amps, dtype=float)
    s = np.asarray(sell_amps, dtype=float)
    ok = np.isfinite(b) & np.isfinite(s)
    b, s = b[ok], s[ok]
    a = np.abs(b - s)
    qs = np.linspace(0, 1, 101)
    ent, ext = float(np.quantile(a, entry_q)), float(np.quantile(a, exit_q))
    hi = a[a >= ext]
    cuts = (float(np.quantile(hi, 1 / 3)), float(np.quantile(hi, 2 / 3)))
    return PressureCalibration(buy_grid=tuple(float(x) for x in np.quantile(b, qs)),
                               sell_grid=tuple(float(x) for x in np.quantile(s, qs)),
                               net_entry=ent, net_exit=ext, conviction_cuts=cuts, half_life_bars=half_life_bars)


def load_price_action_pack(path: str | Path) -> dict[str, Any]:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if d.get("schema") != PRICE_ACTION_PACK_SCHEMA:
        raise ValueError(f"unexpected pack schema {d.get('schema')!r}")
    body = {k: v for k, v in d.items() if k != "content_hash"}
    if canonical_hash(body) != d.get("content_hash"):
        raise ValueError("price-action evidence pack content hash mismatch")
    return d


__all__ = ["BARS_PER_SESSION", "BEARISH", "BULLISH", "COMPONENTS", "CONVICTIONS", "DECAY", "EVENTS", "NEUTRAL",
           "PRICE_ACTION_PACK_RELATIVE", "PRICE_ACTION_PACK_SCHEMA", "PRICE_ACTION_VERSION", "PressureCalibration",
           "PressureNarrator", "PressureState", "STATES", "TRANSITIONING", "band", "bar_close_time", "bar_components",
           "build_calibration", "load_price_action_pack", "run_session", "unit_from_history"]
