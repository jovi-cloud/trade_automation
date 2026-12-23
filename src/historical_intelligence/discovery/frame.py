"""Session x bar market frame and the causal feature library for M3.3 discovery research.

Layout: complete regular NSE sessions only (75 five-minute bars, 09:15-15:25 bar-open IST). Every
price array has shape (sessions, 75); a bar is addressed by (s, b) or by the flat index s*75+b.
Sessions with a different bar count are excluded and counted (none in the genuine clean data).

Causality rule (enforced by tests): a feature value at (s, b) uses only candles up to and including
the CLOSE of bar (s, b) and completed earlier sessions. Session-level "prior" features at session s
use sessions < s only. Hypothetical decisions are made at the close of bar (s, b); entries happen at
the open of bar (s, b+1).

All parameters are fixed constants of FEATURE_VERSION; changing any of them is a new version.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Sequence

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from ..definitions import TimeOfDayDefinition
from ..models import Candle, HistoricalLabError

FRAME_VERSION = "frame.m33.v1"
FEATURE_VERSION = "features.m33.v1"
BARS_PER_SESSION = 75
SESSION_START_MIN = 9 * 60 + 15

FEATURE_PARAMETERS: dict[str, Any] = {
    "atr_period": 14, "atr_method": "Wilder, continuous true range (same as analytics.atr)",
    "daily_vol_window_sessions": 20, "vol_rank_window_sessions": 250,
    "vol_regime_cuts": [1 / 3, 2 / 3], "trend_window_sessions": 10, "trend_er_threshold": 0.3,
    "memory_window_sessions": 20, "opening_range_bars": [1, 3, 6, 12],
    "swing_pivot_bars_each_side": 3, "round_number_step": 100,
    "segments": "OPENING 09:15-09:45, MORNING 09:45-11:30, MIDDAY 11:30-14:30, CLOSING 14:30-15:30 (tod.nse.v1)",
}
VOL_REGIMES = ("LOW", "MID", "HIGH")
TREND_REGIMES = ("TREND_UP", "CHOPPY", "TREND_DOWN")
UNKNOWN = "UNKNOWN"


def bar_of_time(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return (int(h) * 60 + int(m) - SESSION_START_MIN) // 5


def _nan(shape) -> np.ndarray:
    return np.full(shape, np.nan)


@dataclass
class MarketFrame:
    """Immutable-by-convention arrays for complete sessions."""

    dates: tuple[date, ...]
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray  # noqa: E741
    c: np.ndarray
    excluded_sessions: dict[str, str] = field(default_factory=dict)
    _cache: dict[str, Any] = field(default_factory=dict, repr=False)

    # ------------------------------------------------------------------ construction

    @classmethod
    def from_candles(cls, candles: Sequence[Candle]) -> "MarketFrame":
        by: dict[date, list[Candle]] = {}
        for k in candles:
            by.setdefault(k.session_date, []).append(k)
        dates, rows, excluded = [], [], {}
        for d in sorted(by):
            bars = sorted(by[d], key=lambda k: k.timestamp)
            slots = [(k.timestamp.hour * 60 + k.timestamp.minute - SESSION_START_MIN) // 5 for k in bars]
            if len(bars) != BARS_PER_SESSION or slots != list(range(BARS_PER_SESSION)):
                excluded[d.isoformat()] = f"INCOMPLETE_SESSION ({len(bars)} bars)"
                continue
            dates.append(d)
            rows.append([(k.open, k.high, k.low, k.close) for k in bars])
        if len(dates) < 2:
            raise HistoricalLabError("discovery frame needs at least two complete sessions")
        a = np.asarray(rows, dtype=float)
        return cls(tuple(dates), a[:, :, 0], a[:, :, 1], a[:, :, 2], a[:, :, 3], excluded)

    def head(self, n: int) -> "MarketFrame":
        """A frame of the first n sessions only (later data is not visible to anything using it)."""
        return MarketFrame(self.dates[:n], self.o[:n].copy(), self.h[:n].copy(), self.l[:n].copy(), self.c[:n].copy(),
                           dict(self.excluded_sessions))

    @property
    def S(self) -> int:
        return self.o.shape[0]

    @property
    def B(self) -> int:
        return self.o.shape[1]

    def session_iso(self) -> list[str]:
        return [d.isoformat() for d in self.dates]

    def content_hash(self) -> str:
        h = hashlib.sha256()
        h.update(json.dumps(self.session_iso()).encode())
        for a in (self.o, self.h, self.l, self.c):
            h.update(np.ascontiguousarray(np.round(a, 6)).tobytes())
        return h.hexdigest()

    def describe(self) -> dict[str, Any]:
        return {"frame_version": FRAME_VERSION, "feature_version": FEATURE_VERSION, "sessions": self.S,
                "bars_per_session": self.B, "candles": self.S * self.B, "first_session": self.dates[0].isoformat(),
                "last_session": self.dates[-1].isoformat(), "excluded_sessions": dict(self.excluded_sessions),
                "feature_parameters": FEATURE_PARAMETERS, "content_hash": self.content_hash()}

    def _get(self, key: str, fn):
        if key not in self._cache:
            self._cache[key] = fn()
        return self._cache[key]

    # ------------------------------------------------------------------ calendar

    @property
    def weekday(self) -> np.ndarray:
        return self._get("weekday", lambda: np.array([d.weekday() for d in self.dates]))

    @property
    def year(self) -> np.ndarray:
        return self._get("year", lambda: np.array([d.year for d in self.dates]))

    @property
    def month(self) -> np.ndarray:
        return self._get("month", lambda: np.array([d.month for d in self.dates]))

    @property
    def gap_days(self) -> np.ndarray:
        """Calendar days since the previous session in the data (NaN for the first)."""
        def f():
            g = _nan(self.S)
            g[1:] = [(b - a).days for a, b in zip(self.dates, self.dates[1:])]
            return g
        return self._get("gap_days", f)

    def month_position(self) -> tuple[np.ndarray, np.ndarray]:
        """(sessions since month start, sessions until month end) from the session list.

        The trading schedule is published in advance, so the position is known before the session;
        before 2024 it is derived from the data and is unverified against an official calendar.
        """
        def f():
            first = np.zeros(self.S, dtype=int)
            last = np.zeros(self.S, dtype=int)
            keys = [(d.year, d.month) for d in self.dates]
            i = 0
            while i < self.S:
                j = i
                while j < self.S and keys[j] == keys[i]:
                    j += 1
                for k in range(i, j):
                    first[k], last[k] = k - i, j - 1 - k
                i = j
            # The final month in the data may be incomplete: its "until end" is unknown.
            last[[k for k in range(self.S) if keys[k] == keys[-1]]] = -1
            return first, last
        return self._get("month_pos", f)

    # ------------------------------------------------------------------ bar features

    @property
    def flat(self) -> dict[str, np.ndarray]:
        return self._get("flat", lambda: {k: getattr(self, k).ravel() for k in ("o", "h", "l", "c")})

    @property
    def atr(self) -> np.ndarray:
        """ATR(14) Wilder over the continuous series (identical to analytics.atr)."""
        def f():
            fl = self.flat
            hi, lo, cl = fl["h"], fl["l"], fl["c"]
            pc = np.concatenate([[np.nan], cl[:-1]])
            tr = np.maximum(hi - lo, np.maximum(np.abs(hi - pc), np.abs(lo - pc)))
            tr[0] = hi[0] - lo[0]
            n = FEATURE_PARAMETERS["atr_period"]
            out = _nan(tr.shape)
            v = tr[:n].sum() / n
            out[n - 1] = v
            for i in range(n, len(tr)):
                v = v + (tr[i] - v) / n
                out[i] = v
            return out.reshape(self.S, self.B)
        return self._get("atr", f)

    @property
    def atr_pct(self) -> np.ndarray:
        return self._get("atr_pct", lambda: self.atr / self.c * 100)

    @property
    def ret(self) -> np.ndarray:
        """Bar return %: close / previous close (bar 0: close / open) - 1."""
        def f():
            r = _nan(self.c.shape)
            r[:, 1:] = (self.c[:, 1:] / self.c[:, :-1] - 1) * 100
            r[:, 0] = (self.c[:, 0] / self.o[:, 0] - 1) * 100
            return r
        return self._get("ret", f)

    @property
    def body(self) -> np.ndarray:
        return self.c - self.o

    @property
    def rng(self) -> np.ndarray:
        return self.h - self.l

    @property
    def upper_wick(self) -> np.ndarray:
        return self.h - np.maximum(self.o, self.c)

    @property
    def lower_wick(self) -> np.ndarray:
        return np.minimum(self.o, self.c) - self.l

    def ret_k(self, k: int) -> np.ndarray:
        """Return % from close of bar b-k to close of bar b, same session (NaN otherwise)."""
        def f():
            r = _nan(self.c.shape)
            r[:, k:] = (self.c[:, k:] / self.c[:, :-k] - 1) * 100
            return r
        return self._get(f"ret_k{k}", f)

    def move_atr(self, k: int) -> np.ndarray:
        """k-bar close-to-close move in ATR units (signed)."""
        return self._get(f"move_atr{k}", lambda: (self.c - self._shift(self.c, k)) / self.atr)

    def _shift(self, a: np.ndarray, k: int) -> np.ndarray:
        out = _nan(a.shape)
        out[:, k:] = a[:, :-k]
        return out

    def window_high(self, k: int) -> np.ndarray:
        """Max high over bars b-k+1..b (same session)."""
        def f():
            out = _nan(self.h.shape)
            out[:, k - 1:] = sliding_window_view(self.h, k, axis=1).max(axis=2)
            return out
        return self._get(f"whigh{k}", f)

    def window_low(self, k: int) -> np.ndarray:
        def f():
            out = _nan(self.l.shape)
            out[:, k - 1:] = sliding_window_view(self.l, k, axis=1).min(axis=2)
            return out
        return self._get(f"wlow{k}", f)

    def window_range_atr(self, k: int) -> np.ndarray:
        return self._get(f"wr_atr{k}", lambda: (self.window_high(k) - self.window_low(k)) / self.atr)

    def mean_abs_ret(self, k: int) -> np.ndarray:
        def f():
            out = _nan(self.c.shape)
            out[:, k - 1:] = sliding_window_view(np.abs(self.ret), k, axis=1).mean(axis=2)
            return out
        return self._get(f"mar{k}", f)

    def streak(self) -> tuple[np.ndarray, np.ndarray]:
        """Consecutive bullish (close > open) and bearish bars ending at b, within the session."""
        def f():
            up = np.zeros(self.c.shape, dtype=int)
            dn = np.zeros(self.c.shape, dtype=int)
            bull, bear = self.c > self.o, self.c < self.o
            for b in range(self.B):
                prev_u = up[:, b - 1] if b else 0
                prev_d = dn[:, b - 1] if b else 0
                up[:, b] = np.where(bull[:, b], prev_u + 1, 0)
                dn[:, b] = np.where(bear[:, b], prev_d + 1, 0)
            return up, dn
        return self._get("streak", f)

    @property
    def session_high_incl(self) -> np.ndarray:
        return self._get("shi", lambda: np.maximum.accumulate(self.h, axis=1))

    @property
    def session_low_incl(self) -> np.ndarray:
        return self._get("sli", lambda: np.minimum.accumulate(self.l, axis=1))

    @property
    def session_high_prior(self) -> np.ndarray:
        """Session high over bars < b (NaN at b=0)."""
        return self._get("shp", lambda: self._shift(self.session_high_incl, 1))

    @property
    def session_low_prior(self) -> np.ndarray:
        return self._get("slp", lambda: self._shift(self.session_low_incl, 1))

    def opening_range(self, k: int) -> tuple[np.ndarray, np.ndarray]:
        """(high, low) of the first k bars per session; known from the close of bar k-1."""
        return self._get(f"or{k}", lambda: (self.h[:, :k].max(axis=1), self.l[:, :k].min(axis=1)))

    def swing_levels(self) -> tuple[np.ndarray, np.ndarray]:
        """Most recent confirmed intraday swing high / low known at (s, b).

        A pivot at bar p (high greater than the 3 bars each side) is confirmed at the close of bar
        p+3, so it becomes usable from bar p+3; NaN until a pivot is confirmed in the session.
        """
        def f():
            k = FEATURE_PARAMETERS["swing_pivot_bars_each_side"]
            sh, sl = _nan(self.h.shape), _nan(self.l.shape)
            for s in range(self.S):
                hi, lo = self.h[s], self.l[s]
                last_h = last_l = np.nan
                for b in range(self.B):
                    p = b - k
                    if p - k >= 0:
                        win_h = np.concatenate([hi[p - k:p], hi[p + 1:p + k + 1]])
                        win_l = np.concatenate([lo[p - k:p], lo[p + 1:p + k + 1]])
                        if hi[p] > win_h.max():
                            last_h = hi[p]
                        if lo[p] < win_l.min():
                            last_l = lo[p]
                    sh[s, b], sl[s, b] = last_h, last_l
            return sh, sl
        return self._get("swings", f)

    def segments(self, tod: TimeOfDayDefinition = TimeOfDayDefinition()) -> np.ndarray:
        def f():
            seg = np.empty(self.B, dtype=object)
            for name, start, end in tod.segments:
                seg[bar_of_time(start):bar_of_time(end)] = name
            return seg
        return self._get("segments", f)

    # ------------------------------------------------------------------ session features

    @property
    def s_open(self) -> np.ndarray:
        return self.o[:, 0]

    @property
    def s_close(self) -> np.ndarray:
        return self.c[:, -1]

    @property
    def s_high(self) -> np.ndarray:
        return self.h.max(axis=1)

    @property
    def s_low(self) -> np.ndarray:
        return self.l.min(axis=1)

    def prev(self, a: np.ndarray, k: int = 1) -> np.ndarray:
        out = _nan(a.shape)
        out[k:] = a[:-k]
        return out

    @property
    def gap_pct(self) -> np.ndarray:
        return self._get("gap", lambda: (self.s_open / self.prev(self.s_close) - 1) * 100)

    @property
    def s_ret_oc(self) -> np.ndarray:
        return (self.s_close / self.s_open - 1) * 100

    @property
    def s_ret_cc(self) -> np.ndarray:
        return (self.s_close / self.prev(self.s_close) - 1) * 100

    @property
    def s_range_pct(self) -> np.ndarray:
        return (self.s_high - self.s_low) / self.s_open * 100

    @property
    def daily_rv(self) -> np.ndarray:
        """Per-session standard deviation of intraday bar returns % (bars 1..74)."""
        return self._get("rv", lambda: np.std(self.ret[:, 1:], axis=1))

    def trailing_mean(self, a: np.ndarray, n: int) -> np.ndarray:
        """Mean of a over sessions s-n..s-1 (excludes s)."""
        out = _nan(a.shape)
        cs = np.concatenate([[0.0], np.cumsum(a)])
        for s in range(n, len(a)):
            out[s] = (cs[s] - cs[s - n]) / n
        return out

    def trailing_rank(self, a: np.ndarray, n: int) -> np.ndarray:
        """Fraction of the previous n values (s-n..s-1) below a[s]; NaN when unavailable."""
        out = _nan(a.shape)
        for s in range(n, len(a)):
            hist = a[s - n:s]
            if np.isnan(a[s]) or np.isnan(hist).any():
                continue
            out[s] = float(np.mean(hist < a[s]))
        return out

    @property
    def vol_rank(self) -> np.ndarray:
        """Rank of the prior 20-session mean volatility within the prior 250 such values (causal)."""
        def f():
            p = FEATURE_PARAMETERS
            rv20 = self.trailing_mean(self.daily_rv, p["daily_vol_window_sessions"])
            return self.trailing_rank(rv20, p["vol_rank_window_sessions"])
        return self._get("vol_rank", f)

    @property
    def vol_regime(self) -> np.ndarray:
        def f():
            lo, hi = FEATURE_PARAMETERS["vol_regime_cuts"]
            vr = self.vol_rank
            out = np.array([UNKNOWN] * self.S, dtype=object)
            out[vr < lo] = "LOW"
            out[(vr >= lo) & (vr <= hi)] = "MID"
            out[vr > hi] = "HIGH"
            return out
        return self._get("vol_regime", f)

    @property
    def trend_er(self) -> np.ndarray:
        """Signed efficiency ratio of the previous 10 session closes (sessions s-11..s-1)."""
        def f():
            n = FEATURE_PARAMETERS["trend_window_sessions"]
            cl = self.s_close
            out = _nan(self.S)
            for s in range(n + 1, self.S):
                seg = cl[s - n - 1:s]
                path = np.abs(np.diff(seg)).sum()
                out[s] = (seg[-1] - seg[0]) / path if path > 0 else 0.0
            return out
        return self._get("trend_er", f)

    @property
    def trend_regime(self) -> np.ndarray:
        def f():
            thr = FEATURE_PARAMETERS["trend_er_threshold"]
            er = self.trend_er
            out = np.array([UNKNOWN] * self.S, dtype=object)
            out[er >= thr] = "TREND_UP"
            out[er <= -thr] = "TREND_DOWN"
            out[(er > -thr) & (er < thr)] = "CHOPPY"
            return out
        return self._get("trend_regime", f)

    @property
    def session_ac1(self) -> np.ndarray:
        """Lag-1 autocorrelation of bar returns within each session (bars 1..74)."""
        def f():
            r = self.ret[:, 1:]
            x, y = r[:, :-1], r[:, 1:]
            xm, ym = x - x.mean(axis=1, keepdims=True), y - y.mean(axis=1, keepdims=True)
            den = np.sqrt((xm ** 2).sum(axis=1) * (ym ** 2).sum(axis=1))
            return np.where(den > 0, (xm * ym).sum(axis=1) / np.where(den > 0, den, 1), np.nan)
        return self._get("ac1", f)

    @property
    def memory_prior(self) -> np.ndarray:
        """Mean within-session lag-1 autocorrelation over the previous 20 sessions."""
        return self._get("mem", lambda: self.trailing_mean(self.session_ac1,
                                                           FEATURE_PARAMETERS["memory_window_sessions"]))

    def bar_level(self, session_values: np.ndarray) -> np.ndarray:
        """Broadcast a per-session value to every bar of the session."""
        return np.repeat(np.asarray(session_values)[:, None], self.B, axis=1)


__all__ = ["BARS_PER_SESSION", "FEATURE_PARAMETERS", "FEATURE_VERSION", "FRAME_VERSION", "MarketFrame",
           "TREND_REGIMES", "UNKNOWN", "VOL_REGIMES", "bar_of_time"]
