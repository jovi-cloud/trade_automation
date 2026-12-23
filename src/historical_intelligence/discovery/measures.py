"""Reusable measurement services for M3.3: event (trade-like) outcomes and relation samples.

Event rules (measures.m33.v1, extending outcomes.v2):
* Decision at the close of bar (s, b) from causal features; entry at the OPEN of bar (s, b+1).
* Exits: TIME (close of bar b+H, same session; windows past the session close are TRUNCATED and
  excluded), CLOSE (close of the session's last bar), NEXT_OPEN / NEXT_CLOSE (open / close of the
  next session in the data: overnight holds), BRACKET (ATR stop and target from the decision bar,
  maximum holding bars, forced exit at the session close; if stop and target are both touched in
  one bar the stop is assumed first; a bar opening beyond the stop fills at that open).
* Single position: an event whose entry bar is not after the previous kept trade's exit bar is
  excluded (OVERLAPPING_WINDOW), so trades never overlap and no bar is counted twice.
* Events before the ATR warm-up (no ATR at the decision bar) are excluded (NO_ATR_AT_SETUP), as in
  outcomes.v2.
* Gross trade return % = trade direction x (exit / entry - 1) x 100; net = owner-approved per-order
  cost model applied to the entry and exit order values (cost_model.ApprovedCostModel).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .frame import MarketFrame

MEASURE_VERSION = "measures.m33.v1"
EXIT_TIME, EXIT_CLOSE, EXIT_NEXT_OPEN, EXIT_NEXT_CLOSE, EXIT_BRACKET = (
    "TIME", "CLOSE", "NEXT_OPEN", "NEXT_CLOSE", "BRACKET")


@dataclass(frozen=True)
class ExitSpec:
    kind: str = EXIT_TIME
    horizon: int = 6
    stop_atr: float | None = None
    target_atr: float | None = None

    def label(self) -> str:
        if self.kind == EXIT_TIME:
            return f"{self.horizon} bars"
        if self.kind == EXIT_BRACKET:
            return f"stop {self.stop_atr} ATR / target {self.target_atr} ATR / max {self.horizon} bars"
        return self.kind.lower().replace("_", " ")


@dataclass
class EventDef:
    """Decision bars (mask) with the condition's natural direction d (+1/-1) at each bar."""

    mask: np.ndarray
    direction: np.ndarray
    exit: ExitSpec
    stop_level: np.ndarray | None = None
    note: str = ""


@dataclass
class RelationDef:
    """Observations of a causal predictor x and a later outcome y (or y alone against mu0)."""

    y: np.ndarray
    session: np.ndarray
    x: np.ndarray | None = None
    mu0: float = 0.0
    se: str = "CLUSTER_SESSION"
    x_label: str = ""
    y_label: str = ""
    unit: str = "bar"
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class Trades:
    session: np.ndarray
    entry_i: np.ndarray
    exit_i: np.ndarray
    natural: np.ndarray
    trade_dir: np.ndarray
    entry: np.ndarray
    exit: np.ndarray
    gross: np.ndarray
    net: np.ndarray
    mfe: np.ndarray
    mae: np.ndarray
    reason: np.ndarray
    excluded: dict[str, int]
    candidates: int

    def __len__(self) -> int:
        return len(self.session)

    def subset(self, m: np.ndarray) -> "Trades":
        f = {k: getattr(self, k)[m] for k in ("session", "entry_i", "exit_i", "natural", "trade_dir", "entry", "exit",
                                              "gross", "net", "mfe", "mae", "reason")}
        return Trades(**f, excluded=self.excluded, candidates=self.candidates)

    @property
    def oriented(self) -> np.ndarray:
        """Gross return % in the condition's natural direction (before the hypothesis sign)."""
        return self.gross * self.trade_dir * self.natural


def _exit_index(frame: MarketFrame, s: np.ndarray, b: np.ndarray, ex: ExitSpec) -> tuple[np.ndarray, np.ndarray]:
    B, S = frame.B, frame.S
    if ex.kind == EXIT_TIME:
        eb = b + ex.horizon
        ok = eb <= B - 1
        return s * B + np.minimum(eb, B - 1), ok
    if ex.kind == EXIT_CLOSE:
        return s * B + (B - 1), b <= B - 2
    if ex.kind in (EXIT_NEXT_OPEN, EXIT_NEXT_CLOSE):
        ok = (s + 1 <= S - 1) & (b <= B - 2)
        sn = np.minimum(s + 1, S - 1)
        return sn * B + (0 if ex.kind == EXIT_NEXT_OPEN else B - 1), ok
    raise ValueError(ex.kind)


def measure_events(frame: MarketFrame, ev: EventDef, sign: int, cost_model, *,
                   session_range: tuple[int, int] | None = None) -> Trades:
    """Trades for an event definition traded in direction sign x natural direction."""
    B = frame.B
    fl = frame.flat
    o, h, lo, c = fl["o"], fl["h"], fl["l"], fl["c"]
    atr = frame.atr.ravel()
    mask = np.asarray(ev.mask, dtype=bool).copy()
    mask[:, B - 1] = False  # no entry bar in the same session
    if session_range is not None:
        keep = np.zeros(frame.S, dtype=bool)
        keep[session_range[0]:session_range[1]] = True
        mask &= keep[:, None]
    nat = np.broadcast_to(np.asarray(ev.direction), mask.shape)
    s_idx, b_idx = np.nonzero(mask)
    order = np.argsort(s_idx * B + b_idx, kind="stable")
    s_idx, b_idx = s_idx[order], b_idx[order]
    candidates = len(s_idx)
    excluded = {"TRUNCATED_WINDOW": 0, "OVERLAPPING_WINDOW": 0, "NO_ATR_AT_SETUP": 0, "ZERO_DIRECTION": 0}
    rows = []
    last_exit = -1
    stop_lvl = None if ev.stop_level is None else np.asarray(ev.stop_level).ravel()
    if ev.exit.kind != EXIT_BRACKET:
        pre_ei, pre_ok = _exit_index(frame, s_idx, b_idx, ev.exit)
        pre_ei, pre_ok = pre_ei.tolist(), pre_ok.tolist()
    for k, (s, b) in enumerate(zip(s_idx.tolist(), b_idx.tolist())):
        i = s * B + b
        d_nat = int(nat[s, b])
        if d_nat == 0:
            excluded["ZERO_DIRECTION"] += 1
            continue
        td = sign * d_nat
        entry_i = i + 1
        a = atr[i]
        if not np.isfinite(a) or a <= 0:
            excluded["NO_ATR_AT_SETUP"] += 1
            continue
        if entry_i <= last_exit:
            excluded["OVERLAPPING_WINDOW"] += 1
            continue
        entry = o[entry_i]
        reason = ev.exit.kind
        if ev.exit.kind == EXIT_BRACKET:
            stop = entry - td * ev.exit.stop_atr * a
            if stop_lvl is not None and np.isfinite(stop_lvl[i]):
                stop = stop_lvl[i]
            target = entry + td * ev.exit.target_atr * a if ev.exit.target_atr else None
            last_bar = min(b + ev.exit.horizon, B - 1)
            exit_i, exit_px, reason = s * B + last_bar, c[s * B + last_bar], "TIME_EXIT"
            for j in range(entry_i, s * B + last_bar + 1):
                hit_stop = lo[j] <= stop if td > 0 else h[j] >= stop
                hit_tgt = target is not None and (h[j] >= target if td > 0 else lo[j] <= target)
                if hit_stop:
                    gap_through = o[j] < stop if td > 0 else o[j] > stop
                    exit_i, exit_px, reason = j, (o[j] if gap_through else stop), "STOP"
                    break
                if hit_tgt:
                    exit_i, exit_px, reason = j, target, "TARGET"
                    break
        else:
            if not pre_ok[k]:
                excluded["TRUNCATED_WINDOW"] += 1
                continue
            exit_i = int(pre_ei[k])
            exit_px = o[exit_i] if ev.exit.kind == EXIT_NEXT_OPEN else c[exit_i]
        last_exit = exit_i
        span_end = exit_i if ev.exit.kind != EXIT_NEXT_OPEN else exit_i - 1
        hi = max(h[entry_i:span_end + 1].max(), exit_px)
        lw = min(lo[entry_i:span_end + 1].min(), exit_px)
        mfe = ((hi - entry) if td > 0 else (entry - lw)) / entry * 100
        mae = ((entry - lw) if td > 0 else (hi - entry)) / entry * 100
        gross = td * (exit_px / entry - 1) * 100
        net = cost_model.net_return_pct(float(entry), float(exit_px), td)
        rows.append((s, entry_i, exit_i, d_nat, td, entry, exit_px, gross, net, max(0.0, mfe), max(0.0, mae), reason))
    cols = list(zip(*rows)) if rows else [[] for _ in range(12)]
    as_f = lambda k: np.asarray(cols[k], dtype=float)  # noqa: E731
    as_i = lambda k: np.asarray(cols[k], dtype=int)  # noqa: E731
    return Trades(as_i(0), as_i(1), as_i(2), as_i(3), as_i(4), as_f(5), as_f(6), as_f(7), as_f(8), as_f(9),
                  as_f(10), np.asarray(cols[11], dtype=object), excluded, candidates)


def trade_metrics(net: np.ndarray, sessions: np.ndarray, n_sessions: int, sessions_per_year: float = 246.0
                  ) -> dict[str, Any]:
    """Economic summary of a sequence of net trade returns (% of a fixed notional per trade)."""
    net = np.asarray(net, dtype=float)
    n = len(net)
    if n == 0:
        return {"trades": 0}
    eq = np.cumsum(net)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    dd = float((peak - eq).max())
    losses, run = 0, 0
    for v in net:
        run = run + 1 if v <= 0 else 0
        losses = max(losses, run)
    wins, loss_sum = net[net > 0].sum(), -net[net <= 0].sum()
    return {"trades": n, "mean_net_pct": float(net.mean()), "median_net_pct": float(np.median(net)),
            "win_rate": float((net > 0).mean()), "total_net_pct": float(eq[-1]),
            "profit_factor": (float(wins / loss_sum) if loss_sum > 0 else None),
            "max_drawdown_pct": dd, "max_consecutive_losses": losses,
            "trades_per_year": float(n / max(1, n_sessions) * sessions_per_year),
            "best_pct": float(net.max()), "worst_pct": float(net.min()),
            "sessions_with_trades": int(len(np.unique(sessions)))}


__all__ = ["EXIT_BRACKET", "EXIT_CLOSE", "EXIT_NEXT_CLOSE", "EXIT_NEXT_OPEN", "EXIT_TIME", "EventDef", "ExitSpec",
           "MEASURE_VERSION", "RelationDef", "Trades", "measure_events", "trade_metrics"]
