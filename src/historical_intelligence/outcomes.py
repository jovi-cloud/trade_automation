"""Outcome measurement and descriptive statistics for detected setups (pipeline stages 2 and 3).

Calculation rules (all deterministic):

* No look-ahead. A setup is defined at the CLOSE of bar t from candles[0..t]. Candles after t are
  read only to measure the outcome.
* Entry reference = OPEN of bar t+1, which must be in the same session as t; otherwise the event is
  excluded (NO_ENTRY_BAR).
* Forward window = bars t+1 .. t+H (H = horizon in bars), never crossing the session close. A window
  that the session (or the data) ends before H bars is TRUNCATED and excluded by default.
* ATR(14, Wilder) at bar t scales the favourable / adverse thresholds:
  favourable level = entry + d * favourable_atr * ATR_t, adverse level = entry - d * adverse_atr * ATR_t.
* MFE % = max favourable excursion over the window from entry: LONG (max high - entry) / entry * 100,
  SHORT (entry - min low) / entry * 100; floored at 0.
* MAE % = max adverse excursion: LONG (entry - min low) / entry * 100, SHORT (max high - entry) / entry
  * 100; floored at 0 and reported as a positive number.
* Forward return % = d * (close of the last window bar / entry - 1) * 100 (gross).
* Net forward return %: with a `cost_model` (owner-approved per-order costs, see cost_model.py) the
  net return is computed per trade from the entry and exit order values; otherwise gross -
  2 * (cost_bps + slippage_bps) / 100 when BOTH flat costs are supplied. Without either, net is
  unavailable (never assumed zero).
* Non-overlapping samples (outcomes.v2): within one pattern, direction and horizon, an event whose
  entry bar falls inside the window of the previously kept event is excluded (OVERLAPPING_WINDOW),
  so the outcomes used for statistics never share bars and are not double counted.
* Time to favourable / adverse = 1-based bar count from the entry bar to the first bar whose
  high/low reaches the level; None when not reached.
* Result: SUCCESS if the favourable level is reached before the adverse level; FAILURE if the adverse
  level is reached first or both are reached in the same bar (conservative); NEITHER otherwise.
* Percentiles use linear interpolation between closest ranks (Hyndman-Fan type 7).
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import asdict, dataclass
from statistics import mean, median, pstdev
from typing import Any, Iterable, Sequence

from . import analytics as an
from .models import Candle, HistoricalLabError
from .patterns import SetupEvent

RESULT_SUCCESS = "SUCCESS"
RESULT_FAILURE = "FAILURE"
RESULT_NEITHER = "NEITHER"
EXCLUDE_NO_ENTRY = "NO_ENTRY_BAR"
EXCLUDE_NO_ATR = "NO_ATR_AT_SETUP"
EXCLUDE_TRUNCATED = "TRUNCATED_WINDOW"
EXCLUDE_OVERLAP = "OVERLAPPING_WINDOW"
NET_UNAVAILABLE = "NET_UNAVAILABLE_COSTS_UNKNOWN"
OUTCOME_METHOD_VERSION = "outcomes.v2"


@dataclass(frozen=True)
class OutcomeConfig:
    horizons: tuple[int, ...] = (6, 12)
    favourable_atr: float = 1.0
    adverse_atr: float = 1.0
    atr_period: int = 14
    cost_bps: float | None = None
    slippage_bps: float | None = None
    exclude_truncated: bool = True
    cost_model: Any = None
    non_overlapping: bool = True
    method_version: str = OUTCOME_METHOD_VERSION

    def validate(self) -> None:
        if not self.horizons or any(h < 1 for h in self.horizons):
            raise HistoricalLabError("horizons must be positive bar counts")
        if self.favourable_atr <= 0 or self.adverse_atr <= 0:
            raise HistoricalLabError("ATR thresholds must be positive")
        for v in (self.cost_bps, self.slippage_bps):
            if v is not None and v < 0:
                raise HistoricalLabError("cost and slippage must be non-negative")
        if self.cost_model is not None:
            if self.cost_bps is not None or self.slippage_bps is not None:
                raise HistoricalLabError("use either the cost model or flat bps costs, not both")
            self.cost_model.validate()

    @property
    def costs_known(self) -> bool:
        return self.cost_model is not None or (self.cost_bps is not None and self.slippage_bps is not None)

    @property
    def round_trip_pct(self) -> float | None:
        if self.cost_model is not None:
            return self.cost_model.describe()["round_trip_cost_pct_at_flat_exit"]
        return 2 * (self.cost_bps + self.slippage_bps) / 100.0 if self.costs_known else None

    def net_return_pct(self, entry: float, exit_price: float, direction: int, gross_pct: float) -> float | None:
        if self.cost_model is not None:
            return self.cost_model.net_return_pct(entry, exit_price, direction)
        rt = self.round_trip_pct
        return None if rt is None else gross_pct - rt

    def cost_assumptions(self) -> dict[str, Any]:
        if self.cost_model is not None:
            return {"model": "APPROVED_PER_ORDER", **self.cost_model.describe(),
                    "round_trip_pct": self.round_trip_pct, "known": True}
        return {"model": "FLAT_BPS", "cost_bps_per_side": self.cost_bps, "slippage_bps_per_side": self.slippage_bps,
                "round_trip_pct": self.round_trip_pct, "known": self.costs_known}


@dataclass(frozen=True)
class Outcome:
    pattern_id: str
    direction: int
    setup_index: int
    setup_ts: str
    session: str
    horizon: int
    entry_index: int
    entry_ts: str
    entry_price: float
    exit_ts: str
    bars_observed: int
    atr_at_setup: float
    mfe_pct: float
    mae_pct: float
    forward_return_pct: float
    net_forward_return_pct: float | None
    bars_to_favourable: int | None
    bars_to_adverse: int | None
    result: str


def measure_outcome(c: Sequence[Candle], event: SetupEvent, horizon: int, config: OutcomeConfig,
                    atr: Sequence[float | None]) -> Outcome | str:
    """Outcome for one event and horizon, or the exclusion reason."""
    t = event.index
    d = event.direction
    if t + 1 >= len(c) or c[t + 1].session_date != c[t].session_date:
        return EXCLUDE_NO_ENTRY
    a = atr[t]
    if a is None or a <= 0:
        return EXCLUDE_NO_ATR
    entry_i = t + 1
    entry = c[entry_i].open
    fav_level = entry + d * config.favourable_atr * a
    adv_level = entry - d * config.adverse_atr * a
    end = entry_i
    to_fav = to_adv = None
    hi, lo = c[entry_i].high, c[entry_i].low
    for j in range(entry_i, min(len(c), t + horizon + 1)):
        if c[j].session_date != c[t].session_date:
            break
        end = j
        bar = c[j]
        hi, lo = max(hi, bar.high), min(lo, bar.low)
        k = j - entry_i + 1
        if to_fav is None and (bar.high >= fav_level if d > 0 else bar.low <= fav_level):
            to_fav = k
        if to_adv is None and (bar.low <= adv_level if d > 0 else bar.high >= adv_level):
            to_adv = k
    observed = end - entry_i + 1
    if observed < horizon and config.exclude_truncated:
        return EXCLUDE_TRUNCATED
    mfe = max(0.0, ((hi - entry) if d > 0 else (entry - lo)) / entry * 100)
    mae = max(0.0, ((entry - lo) if d > 0 else (hi - entry)) / entry * 100)
    fwd = d * (c[end].close / entry - 1) * 100
    net = config.net_return_pct(entry, c[end].close, d, fwd)
    if to_adv is not None and (to_fav is None or to_adv <= to_fav):
        result = RESULT_FAILURE
    elif to_fav is not None:
        result = RESULT_SUCCESS
    else:
        result = RESULT_NEITHER
    return Outcome(event.pattern_id, d, t, c[t].timestamp.isoformat(), c[t].session_date.isoformat(), horizon,
                   entry_i, c[entry_i].timestamp.isoformat(), round(entry, 6), c[end].timestamp.isoformat(), observed,
                   round(a, 6), round(mfe, 6), round(mae, 6), round(fwd, 6),
                   None if net is None else round(net, 6), to_fav, to_adv, result)


def measure_all(c: Sequence[Candle], events: Iterable[SetupEvent], config: OutcomeConfig
                ) -> tuple[dict[int, list[Outcome]], dict[int, Counter]]:
    """Per horizon: outcomes and exclusion counts."""
    config.validate()
    atr = an.atr(c, config.atr_period)
    events = list(events)
    outcomes: dict[int, list[Outcome]] = {h: [] for h in config.horizons}
    excluded: dict[int, Counter] = {h: Counter() for h in config.horizons}
    events.sort(key=lambda e: (e.index, e.direction))
    for h in config.horizons:
        last_exit: dict[int, str] = {}
        for ev in events:
            res = measure_outcome(c, ev, h, config, atr)
            if isinstance(res, str):
                excluded[h][res] += 1
                continue
            if config.non_overlapping:
                prev = last_exit.get(res.direction)
                if prev is not None and res.entry_ts <= prev:
                    excluded[h][EXCLUDE_OVERLAP] += 1
                    continue
                last_exit[res.direction] = res.exit_ts
            outcomes[h].append(res)
    return outcomes, excluded


# ---------------------------------------------------------------------- statistics


def percentile(sorted_values: Sequence[float], q: float) -> float | None:
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    pos = (len(sorted_values) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    return float(sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo))


def distribution(values: Iterable[float | None]) -> dict[str, Any]:
    v = sorted(x for x in values if x is not None)
    if not v:
        return {"n": 0}
    r = lambda x: None if x is None else round(x, 6)  # noqa: E731
    return {"n": len(v), "mean": r(mean(v)), "median": r(median(v)), "stdev": r(pstdev(v)) if len(v) > 1 else 0.0,
            "min": r(v[0]), "p10": r(percentile(v, 0.10)), "p25": r(percentile(v, 0.25)),
            "p75": r(percentile(v, 0.75)), "p90": r(percentile(v, 0.90)), "max": r(v[-1])}


def summarise(outcomes: Sequence[Outcome], *, costs_known: bool,
              excluded: Counter | None = None) -> dict[str, Any]:
    """Descriptive summary. Counts only; no probability or forecast is derived."""
    results = Counter(o.result for o in outcomes)
    return {
        "sample_count": len(outcomes),
        "session_count": len({o.session for o in outcomes}),
        "first_occurrence": min((o.setup_ts for o in outcomes), default=None),
        "last_occurrence": max((o.setup_ts for o in outcomes), default=None),
        "success_count": results.get(RESULT_SUCCESS, 0),
        "failure_count": results.get(RESULT_FAILURE, 0),
        "neither_count": results.get(RESULT_NEITHER, 0),
        "mfe_pct": distribution(o.mfe_pct for o in outcomes),
        "mae_pct": distribution(o.mae_pct for o in outcomes),
        "forward_return_pct": distribution(o.forward_return_pct for o in outcomes),
        "net_forward_return_pct": (distribution(o.net_forward_return_pct for o in outcomes)
                                   if costs_known else NET_UNAVAILABLE),
        "bars_to_favourable": distribution(o.bars_to_favourable for o in outcomes),
        "bars_to_adverse": distribution(o.bars_to_adverse for o in outcomes),
        "excluded": dict(sorted((excluded or Counter()).items())),
    }


def outcome_to_dict(o: Outcome) -> dict[str, Any]:
    return asdict(o)


__all__ = ["EXCLUDE_NO_ATR", "EXCLUDE_NO_ENTRY", "EXCLUDE_OVERLAP", "EXCLUDE_TRUNCATED", "NET_UNAVAILABLE",
           "OUTCOME_METHOD_VERSION", "Outcome", "OutcomeConfig",
           "RESULT_FAILURE", "RESULT_NEITHER", "RESULT_SUCCESS", "distribution", "measure_all", "measure_outcome",
           "percentile", "summarise"]
