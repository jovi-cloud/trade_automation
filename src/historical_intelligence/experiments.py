"""Hypothesis and experiment framework for M3 (research only; never connected to execution).

Simulation rules (documented, deterministic):
* A signal is evaluated at the CLOSE of bar t using only candles[0..t].
* Entry is at the OPEN of bar t+1, which must belong to the same session.
* Stop/target are ATR multiples measured at bar t. If one bar touches both the
  stop and the target, the stop is assumed to fill first (conservative).
* Trades exit at the time limit or at the session's last bar close; no trade is
  held across sessions; trades never overlap.
* Gross returns exclude costs. Net returns exist only when BOTH cost and slippage
  assumptions are supplied; otherwise net is reported as unavailable.
* Parameters are fixed by the researcher. The engine performs no optimisation, so
  in-sample / out-of-sample and walk-forward splits evaluate stability of fixed
  parameters rather than an optimise-and-report loop on one sample.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, field
from statistics import mean, median, pstdev
from typing import Any, Sequence

from . import analytics as an
from .models import ENGINE_VERSION, Candle, HistoricalLabError

RULE_TREND_CONTINUATION = "TREND_CONTINUATION"
RULE_BREAKOUT = "BREAKOUT"
RULE_MEAN_REVERSION = "MEAN_REVERSION"
RULE_MOMENTUM_EXHAUSTION = "MOMENTUM_EXHAUSTION"
RULE_TIME_OF_DAY = "TIME_OF_DAY"
ENTRY_RULES = (RULE_TREND_CONTINUATION, RULE_BREAKOUT, RULE_MEAN_REVERSION, RULE_MOMENTUM_EXHAUSTION,
               RULE_TIME_OF_DAY)

RULE_DESCRIPTIONS = {
    RULE_TREND_CONTINUATION: "Enter with the confirmed swing structure (UPTREND long / DOWNTREND short) when the "
                             "rolling return over `lookback` bars agrees in sign.",
    RULE_BREAKOUT: "Enter in the direction of a close through the latest confirmed swing high/low.",
    RULE_MEAN_REVERSION: "Fade a close more than `z` standard deviations from its `lookback`-bar mean.",
    RULE_MOMENTUM_EXHAUSTION: "Fade a persistent move (>= `p_min` same-direction closes) whose momentum is decelerating.",
    RULE_TIME_OF_DAY: "Enter `direction` at the close of the bar opening at `entry_time` each session.",
}

SPLIT_NONE = "NONE"
SPLIT_IS_OOS = "IS_OOS"
SPLIT_WALK_FORWARD = "WALK_FORWARD"
NET_UNAVAILABLE = "NET_UNAVAILABLE_COSTS_UNKNOWN"
MIN_SAMPLE = 30


@dataclass(frozen=True)
class ExperimentSpec:
    title: str
    hypothesis: str
    entry_rule: str
    research_question: str = ""
    rule_params: dict[str, Any] = field(default_factory=dict)
    stop_atr: float | None = 1.5
    target_atr: float | None = 2.0
    max_hold_bars: int = 12
    cost_bps: float | None = None
    slippage_bps: float | None = None
    period_start: str | None = None
    period_end: str | None = None
    split: str = SPLIT_NONE
    is_fraction: float = 0.7
    walk_forward_folds: int = 4
    regime_filter: str | None = None

    def validate(self) -> None:
        if not self.title.strip() or not self.hypothesis.strip():
            raise HistoricalLabError("title and hypothesis are required")
        if self.entry_rule not in ENTRY_RULES:
            raise HistoricalLabError(f"unknown entry rule {self.entry_rule!r}")
        if self.max_hold_bars < 1:
            raise HistoricalLabError("max_hold_bars must be >= 1")
        for v in (self.stop_atr, self.target_atr):
            if v is not None and v <= 0:
                raise HistoricalLabError("ATR multiples must be positive")
        for v in (self.cost_bps, self.slippage_bps):
            if v is not None and v < 0:
                raise HistoricalLabError("cost and slippage must be non-negative")
        if self.split not in (SPLIT_NONE, SPLIT_IS_OOS, SPLIT_WALK_FORWARD):
            raise HistoricalLabError(f"unknown split {self.split!r}")
        if not 0.3 <= self.is_fraction <= 0.9:
            raise HistoricalLabError("is_fraction must be between 0.3 and 0.9")
        if not 2 <= self.walk_forward_folds <= 10:
            raise HistoricalLabError("walk_forward_folds must be between 2 and 10")

    def canonical(self) -> str:
        return json.dumps(asdict(self), sort_keys=True, default=str)


@dataclass(frozen=True)
class Trade:
    signal_ts: str
    entry_ts: str
    exit_ts: str
    direction: int
    entry: float
    exit: float
    exit_reason: str
    gross_pct: float
    net_pct: float | None
    regime: str | None
    session: str


def _signals(c: Sequence[Candle], spec: ExperimentSpec) -> list[int]:
    p = spec.rule_params
    n = len(c)
    sig = [0] * n
    rule = spec.entry_rule
    if rule == RULE_TREND_CONTINUATION:
        lb = int(p.get("lookback", 12))
        struct = an.structure_series(c)
        rr = an.rolling_return(c, lb)
        for t in range(n):
            if rr[t] is None:
                continue
            if struct[t] == "UPTREND" and rr[t] > 0:
                sig[t] = 1
            elif struct[t] == "DOWNTREND" and rr[t] < 0:
                sig[t] = -1
    elif rule == RULE_BREAKOUT:
        for ev in an.breakouts(c, fail_window=1):
            sig[ev.index] = 1 if ev.direction == "UP" else -1   # entry uses only the crossing at t
    elif rule == RULE_MEAN_REVERSION:
        lb = int(p.get("lookback", 20))
        z = float(p.get("z", 2.0))
        for t in range(lb, n):
            win = [x.close for x in c[t - lb + 1: t + 1]]
            sd = pstdev(win)
            if sd > 0:
                score = (c[t].close - mean(win)) / sd
                sig[t] = -1 if score > z else (1 if score < -z else 0)
    elif rule == RULE_MOMENTUM_EXHAUSTION:
        p_min = int(p.get("p_min", 6))
        pers = an.trend_persistence(c)
        ex = an.momentum_exhaustion(c, p_min=p_min, n=int(p.get("lookback", 12)))
        for t in range(n):
            if ex[t]:
                sig[t] = -1 if pers[t] > 0 else 1
    elif rule == RULE_TIME_OF_DAY:
        at = str(p.get("entry_time", "10:00"))
        d = 1 if str(p.get("direction", "LONG")).upper() == "LONG" else -1
        for t in range(n):
            if c[t].timestamp.strftime("%H:%M") == at:
                sig[t] = d
    return sig


def simulate(c: Sequence[Candle], spec: ExperimentSpec) -> tuple[list[Trade], int]:
    """Returns (trades, observation_count) where observations are bars with a signal."""
    sig = _signals(c, spec)
    atr = an.atr(c)
    regimes = an.vol_regime(c)
    cost_known = spec.cost_bps is not None and spec.slippage_bps is not None
    round_trip_pct = (2 * (spec.cost_bps + spec.slippage_bps) / 100.0) if cost_known else None
    trades: list[Trade] = []
    observations = sum(1 for s in sig if s)
    t = 0
    n = len(c)
    while t < n - 1:
        d = sig[t]
        if not d or c[t + 1].session_date != c[t].session_date or atr[t] is None:
            t += 1
            continue
        if spec.regime_filter and regimes[t] != spec.regime_filter:
            t += 1
            continue
        entry_i = t + 1
        entry = c[entry_i].open
        stop = entry - d * spec.stop_atr * atr[t] if spec.stop_atr else None
        target = entry + d * spec.target_atr * atr[t] if spec.target_atr else None
        exit_price = None
        reason = ""
        j = entry_i
        while True:
            bar = c[j]
            hit_stop = stop is not None and (bar.low <= stop if d > 0 else bar.high >= stop)
            hit_target = target is not None and (bar.high >= target if d > 0 else bar.low <= target)
            if hit_stop:
                exit_price, reason = stop, ("STOP_AND_TARGET_SAME_BAR_STOP_ASSUMED" if hit_target else "STOP")
                if (d > 0 and bar.open < stop) or (d < 0 and bar.open > stop):
                    exit_price, reason = bar.open, "STOP_GAP_AT_OPEN"
                break
            if hit_target:
                exit_price, reason = target, "TARGET"
                if (d > 0 and bar.open > target) or (d < 0 and bar.open < target):
                    exit_price = bar.open
                break
            last_of_session = j + 1 >= n or c[j + 1].session_date != bar.session_date
            if j - entry_i + 1 >= spec.max_hold_bars:
                exit_price, reason = bar.close, "TIME_EXIT"
                break
            if last_of_session:
                exit_price, reason = bar.close, "SESSION_END"
                break
            j += 1
        gross = (exit_price / entry - 1) * d * 100
        trades.append(Trade(c[t].timestamp.isoformat(), c[entry_i].timestamp.isoformat(), c[j].timestamp.isoformat(),
                            d, round(entry, 4), round(exit_price, 4), reason, round(gross, 6),
                            None if round_trip_pct is None else round(gross - round_trip_pct, 6),
                            regimes[t], c[t].session_date.isoformat()))
        t = j + 1
    return trades, observations


def statistics(returns: Sequence[float], *, planned_rr: float | None = None) -> dict[str, Any]:
    n = len(returns)
    out: dict[str, Any] = {"sample_size": n, "planned_risk_reward": planned_rr}
    if n == 0:
        out.update({"win_rate": None, "average_return_pct": None, "median_return_pct": None,
                    "max_drawdown_pct_points": None, "profit_factor": None, "expectancy_pct": None,
                    "realised_risk_reward": None, "sample_warning": "NO_TRADES"})
        return out
    wins = [r for r in returns if r > 0]
    losses = [r for r in returns if r < 0]
    equity = peak = dd = 0.0
    for r in returns:
        equity += r
        peak = max(peak, equity)
        dd = max(dd, peak - equity)
    wr = len(wins) / n
    avg_win = mean(wins) if wins else 0.0
    avg_loss = mean(losses) if losses else 0.0
    out.update({
        "win_rate": round(wr, 4),
        "average_return_pct": round(mean(returns), 6),
        "median_return_pct": round(median(returns), 6),
        "max_drawdown_pct_points": round(dd, 6),
        "profit_factor": round(sum(wins) / abs(sum(losses)), 4) if losses else None,
        "expectancy_pct": round(wr * avg_win + (1 - wr) * avg_loss, 6),
        "realised_risk_reward": round(avg_win / abs(avg_loss), 4) if wins and losses else None,
        "sample_warning": None if n >= MIN_SAMPLE else f"INSUFFICIENT_SAMPLE (< {MIN_SAMPLE})",
    })
    if n >= MIN_SAMPLE:
        sd = pstdev(returns) * math.sqrt(n / (n - 1))
        out["descriptive_t_statistic"] = round(mean(returns) / (sd / math.sqrt(n)), 3) if sd > 0 else None
        out["significance"] = ("NOT_CLAIMED: descriptive only; trades may be autocorrelated and no "
                               "multiple-testing adjustment is applied")
    else:
        out["significance"] = "NOT_TESTED: sample too small"
    return out


def _stats_block(trades: Sequence[Trade], spec: ExperimentSpec) -> dict[str, Any]:
    rr = (spec.target_atr / spec.stop_atr) if spec.stop_atr and spec.target_atr else None
    gross = statistics([t.gross_pct for t in trades], planned_rr=rr)
    if trades and all(t.net_pct is not None for t in trades):
        net: Any = statistics([t.net_pct for t in trades], planned_rr=rr)
    else:
        net = NET_UNAVAILABLE if spec.cost_bps is None or spec.slippage_bps is None else statistics([], planned_rr=rr)
    return {"gross": gross, "net": net}


def _split_sessions(sessions: list[str], spec: ExperimentSpec) -> list[dict[str, Any]]:
    if spec.split == SPLIT_IS_OOS:
        k = max(1, int(len(sessions) * spec.is_fraction))
        return [{"name": "IN_SAMPLE", "sessions": sessions[:k]}, {"name": "OUT_OF_SAMPLE", "sessions": sessions[k:]}]
    if spec.split == SPLIT_WALK_FORWARD:
        blocks = spec.walk_forward_folds + 1
        size = max(1, len(sessions) // blocks)
        folds = []
        for i in range(spec.walk_forward_folds):
            train = sessions[: size * (i + 1)]
            test = sessions[size * (i + 1): size * (i + 2)] if i < spec.walk_forward_folds - 1 else sessions[size * (i + 1):]
            folds.append({"name": f"FOLD_{i + 1}_TRAIN", "sessions": train})
            folds.append({"name": f"FOLD_{i + 1}_TEST", "sessions": test})
        return folds
    return []


@dataclass(frozen=True)
class ExperimentResult:
    spec: ExperimentSpec
    dataset_id: str
    dataset_partition: str
    content_hash: str
    quality_report_hash: str
    engine_version: str
    period: tuple[str | None, str | None]
    observation_count: int
    trades: tuple[Trade, ...]
    overall: dict[str, Any]
    by_regime: dict[str, Any]
    splits: tuple[dict[str, Any], ...]
    limitations: tuple[str, ...]
    reproducibility_hash: str
    result_hash: str

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True, default=str)


def reproducibility_hash(spec: ExperimentSpec, content_hash: str, quality_report_hash: str) -> str:
    material = "|".join((spec.canonical(), content_hash, quality_report_hash, ENGINE_VERSION))
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def run_experiment(c: Sequence[Candle], spec: ExperimentSpec, *, dataset_id: str, partition: str, content_hash: str,
                   quality_report_hash: str, limitations: Sequence[str] = ()) -> ExperimentResult:
    spec.validate()
    trades, observations = simulate(c, spec)
    by_regime: dict[str, Any] = {}
    for label in sorted({t.regime or "UNCLASSIFIED" for t in trades}):
        by_regime[label] = _stats_block([t for t in trades if (t.regime or "UNCLASSIFIED") == label], spec)
    sessions = sorted({x.session_date.isoformat() for x in c})
    splits = []
    for part in _split_sessions(sessions, spec):
        ss = set(part["sessions"])
        sub = [t for t in trades if t.session in ss]
        splits.append({"name": part["name"], "first_session": part["sessions"][0] if part["sessions"] else None,
                       "last_session": part["sessions"][-1] if part["sessions"] else None,
                       "session_count": len(ss), **_stats_block(sub, spec)})
    lim = list(limitations)
    lim.append("Fixed parameters; no optimisation performed. Results are descriptive, not predictive.")
    if spec.cost_bps is None or spec.slippage_bps is None:
        lim.append("Costs and/or slippage unknown: only gross results are available; net is not reported.")
    if len(trades) < MIN_SAMPLE:
        lim.append(f"Sample of {len(trades)} trades is below {MIN_SAMPLE}; statistics are not reliable.")
    lim.append("Fills assume the next bar open and ATR stop/target levels; real fills may differ.")
    result_material = json.dumps([asdict(t) for t in trades], sort_keys=True)
    return ExperimentResult(
        spec=spec, dataset_id=dataset_id, dataset_partition=partition, content_hash=content_hash,
        quality_report_hash=quality_report_hash, engine_version=ENGINE_VERSION,
        period=(c[0].timestamp.isoformat() if c else None, c[-1].timestamp.isoformat() if c else None),
        observation_count=observations, trades=tuple(trades), overall=_stats_block(trades, spec),
        by_regime=by_regime, splits=tuple(splits), limitations=tuple(lim),
        reproducibility_hash=reproducibility_hash(spec, content_hash, quality_report_hash),
        result_hash=hashlib.sha256(result_material.encode("utf-8")).hexdigest(),
    )


def spec_from_json(text: str) -> ExperimentSpec:
    return ExperimentSpec(**json.loads(text))
