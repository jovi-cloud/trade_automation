"""Live analysis of completed NIFTY 5-minute bars against the frozen evidence pack.

Deterministic and causal: every value at bar b uses bars <= b (and earlier sessions) plus frozen pack
constants. No probability is invented: event context reports historical conditional frequencies with
their sample size and evidence class; volatility reports a range forecast with an uncertainty band
from historical residual quantiles, never a guaranteed boundary.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Sequence
from zoneinfo import ZoneInfo

import numpy as np

from . import core as K
from .evidence import EvidencePack

IST = ZoneInfo("Asia/Kolkata")
ANALYSIS_VERSION = "live_intelligence.analysis.m35.v1"
MIN_EVENT_N = 50          # below: LOW_SAMPLE
MIN_ANY_N = 20            # below: INSUFFICIENT_EVIDENCE
MIN_REGIME_CELL_N = 200   # residual-quantile cell must hold this many discovery samples, else ALL
ATR_WARMUP_BARS = 150
LONG_GAP_DAYS = 10
EVIDENCE_CLASSES = ("HISTORICAL_FREQUENCY", "LOW_SAMPLE", "INSUFFICIENT_EVIDENCE", "UNAVAILABLE")


@dataclass(frozen=True)
class Bar:
    ts: datetime
    day: date
    slot: int
    o: float
    h: float
    l: float
    c: float

    @property
    def end(self) -> datetime:
        return self.ts + timedelta(minutes=5)


def _get(item: Any, name: str) -> Any:
    return item.get(name) if isinstance(item, dict) else getattr(item, name, None)


def normalise_bars(items: Iterable[Any]) -> tuple[list[Bar], int]:
    """Completed 5-minute bars (timestamp = bar start) -> session-slot bars; returns (bars, rejected)."""
    out: dict[datetime, Bar] = {}
    rejected = 0
    for it in items:
        try:
            raw = _get(it, "timestamp")
            ts = raw if isinstance(raw, datetime) else datetime.fromisoformat(str(raw))
            ts = ts.replace(tzinfo=IST) if ts.tzinfo is None else ts.astimezone(IST)
            o, h, l, c = (float(_get(it, k)) for k in ("open", "high", "low", "close"))
        except (TypeError, ValueError):
            rejected += 1
            continue
        mins = ts.hour * 60 + ts.minute - K.SESSION_START_MINUTE
        if ts.second or mins % 5 or not (0 <= mins // 5 < K.BARS_PER_SESSION) or not all(
                math.isfinite(x) and x > 0 for x in (o, h, l, c)) or h < max(o, c) or l > min(o, c):
            rejected += 1
            continue
        out.setdefault(ts, Bar(ts, ts.date(), mins // 5, o, h, l, c))
    return [out[k] for k in sorted(out)], rejected


@dataclass
class Session:
    day: date
    bars: list[Bar]

    @property
    def complete(self) -> bool:
        return [b.slot for b in self.bars] == list(range(K.BARS_PER_SESSION))

    @property
    def contiguous(self) -> bool:
        return [b.slot for b in self.bars] == list(range(len(self.bars)))

    def arrays(self) -> tuple[list[float], list[float], list[float], list[float]]:
        return ([b.o for b in self.bars], [b.h for b in self.bars], [b.l for b in self.bars], [b.c for b in self.bars])


def group_sessions(bars: Sequence[Bar]) -> list[Session]:
    by: dict[date, list[Bar]] = {}
    for b in bars:
        by.setdefault(b.day, []).append(b)
    return [Session(d, by[d]) for d in sorted(by)]


@dataclass
class Levels:
    available: bool
    reason: str
    pdh: float | None = None
    pdl: float | None = None
    mid: float | None = None
    prev_range: float | None = None
    prev_close: float | None = None
    prev_dir: int = 0
    unit: float | None = None
    prev_day: str | None = None


def session_levels(sessions: list[Session], atr_by_ts: dict[datetime, float]) -> Levels:
    if len(sessions) < 2:
        return Levels(False, "NO_PREVIOUS_SESSION")
    cur, prev = sessions[-1], sessions[-2]
    if cur.day.weekday() >= 5:
        return Levels(False, "SPECIAL_WEEKEND_SESSION")
    if prev.day.weekday() >= 5:
        return Levels(False, "PREVIOUS_SPECIAL_WEEKEND")
    if (cur.day - prev.day).days > LONG_GAP_DAYS:
        return Levels(False, "LONG_DATA_GAP")
    if not prev.complete:
        return Levels(False, f"PREVIOUS_SESSION_INCOMPLETE ({len(prev.bars)}/75 bars)")
    u = atr_by_ts.get(prev.bars[-1].ts)
    if u is None or not math.isfinite(u) or u <= 0:
        return Levels(False, "NO_UNIT (ATR warm-up)")
    hi = max(b.h for b in prev.bars)
    lo = min(b.l for b in prev.bars)
    pd = prev.bars[-1].c - prev.bars[0].o
    return Levels(True, "ELIGIBLE", hi, lo, (hi + lo) / 2, hi - lo, prev.bars[-1].c, int(np.sign(pd)), float(u),
                  prev.day.isoformat())


# ---------------------------------------------------------------------- volatility


def _evidence_label(n: int) -> str:
    return "INSUFFICIENT_EVIDENCE" if n < MIN_ANY_N else "LOW_SAMPLE" if n < MIN_EVENT_N else "HISTORICAL_FREQUENCY"


def volatility_forecast(pack: EvidencePack, *, close: float, atr: float, slot: int) -> dict[str, Any]:
    vol = pack.volatility
    atr_pct = atr / close * 100
    terc = vol["vol_regime_slot_terciles"][slot]
    cell = K.tercile(math.log(atr_pct), terc)
    out: dict[str, Any] = {}
    for wname, w in vol["windows"].items():
        bars = int(w["bars"])
        if bars and slot + bars > K.BARS_PER_SESSION - 1:
            out[wname] = {"status": "BEYOND_SESSION_CLOSE", "window": wname}
            continue
        if not bars and slot >= K.BARS_PER_SESSION - 1:
            out[wname] = {"status": "SESSION_COMPLETE", "window": wname}
            continue
        logp = K.atr_model_log_range(atr_pct, slot, w["beta"], w["winsor"], w["seasonal"])
        rq_all = w["resid_quantiles"]["ALL"]
        rq_cell = w["resid_quantiles"].get(cell) or {}
        use_cell = cell if rq_cell.get("n", 0) >= MIN_REGIME_CELL_N else "ALL"
        rq = rq_cell if use_cell != "ALL" else rq_all
        rng = close * math.exp(logp)
        band = {q: close * math.exp(logp + rq[q]) for q in ("q10", "q25", "q50", "q75", "q90") if q in rq}
        amr = (w.get("abs_move_ratio") or {}).get("discovery") or {}
        cov = ((w.get("coverage") or {}).get(use_cell) or {}).get("HOLDOUT") or {}
        out[wname] = {
            "status": "OK", "window": wname, "bars": bars, "model": vol["model"],
            "range_points": rng, "range_pct": rng / close * 100,
            "range_q10_points": band.get("q10"), "range_q90_points": band.get("q90"),
            "range_q25_points": band.get("q25"), "range_q75_points": band.get("q75"),
            "range_median_points": band.get("q50"),
            "abs_move_points": rng * amr["q50"] if "q50" in amr else None,
            "abs_move_q80_points": rng * amr["q80"] if "q80" in amr else None,
            "abs_move_pct": rng * amr["q50"] / close * 100 if "q50" in amr else None,
            "log_forecast": logp, "interval_cell": use_cell, "analogue_n": int(rq.get("n", 0)),
            "holdout_coverage_80": cov.get("inside_80"), "holdout_coverage_50": cov.get("inside_50"),
            "evidence": (vol.get("hypotheses") or {}).get(wname, {}),
        }
    return {"atr": atr, "atr_pct": atr_pct, "vol_tercile": cell, "windows": out}


def volatility_regime(pack: EvidencePack, *, atr_pct: float, slot: int, atr_ratio: float | None,
                      session_range_pct: float | None, tercile_cell: str) -> dict[str, Any]:
    vol = pack.volatility
    pct = K.percentile_from_grid(math.log(atr_pct), vol["regime_grid_log_atr_pct"][slot], vol["grid_percentiles"])
    level = K.classify_vol_level(pct)
    trend = K.classify_vol_trend(atr_ratio)
    srs = vol["session_range_grid_log_pct"]
    cmp_all = cmp_reg = None
    if session_range_pct and session_range_pct > 0:
        lv = math.log(session_range_pct)
        cmp_all = K.percentile_from_grid(lv, srs["ALL"][slot], vol["grid_percentiles"])
        grid = (srs.get(tercile_cell) or [[]] * K.BARS_PER_SESSION)[slot]
        cmp_reg = K.percentile_from_grid(lv, grid, vol["grid_percentiles"]) if grid else None
    label = level if trend in ("STABLE", "UNAVAILABLE") else f"{level} / {trend}"
    if level == "UNUSUAL" and pct is not None:
        label = ("UNUSUAL (HIGH)" if pct > 50 else "UNUSUAL (LOW)") + ("" if trend in ("STABLE", "UNAVAILABLE")
                                                                         else f" / {trend}")
    return {"level": level, "trend": trend, "label": label, "atr_percentile": pct, "atr_ratio_12": atr_ratio,
            "session_range_pct": session_range_pct, "session_range_percentile_all": cmp_all,
            "session_range_percentile_same_regime": cmp_reg, "same_regime_cell": tercile_cell,
            "classification": "ATR% percentile for this time of day over 2015-2026 (cuts 2.5/20/80/97.5); trend = "
                              "ATR / ATR 12 bars earlier (<= 0.83 contracting, >= 1.20 expanding)"}


def volatility_conditions(pack: EvidencePack, *, sess: Session, atr: float) -> list[dict[str, Any]]:
    cuts = pack.breakouts["cuts"]
    o, h, l, c = sess.arrays()
    b = len(c) - 1
    adj = pack.volatility.get("condition_adjustments_60m") or {}
    found = []
    rel = K.trailing_log_range(h, l, c[b], b, 12) - cuts["compression_profile"][b]
    if rel <= cuts["compression_cut"]:
        found.append("COMPRESSION")
    if h[b] - l[b] >= 2.5 * atr:
        found.append("LARGE_CANDLE")
    out = []
    for name in found:
        a = adj.get(name) or {}
        pre, hold = (a.get("PRE_HOLDOUT") or {}), (a.get("HOLDOUT") or {})
        out.append({"condition": name,
                    "pre_holdout_mean_resid_log": pre.get("mean_resid_log"), "pre_holdout_n": pre.get("n"),
                    "holdout_mean_resid_log": hold.get("mean_resid_log"), "holdout_n": hold.get("n"),
                    "note": "realised minus forecast 60-minute log range after this condition (historical mean); "
                            "the forecast itself is not adjusted"})
    return out


# ---------------------------------------------------------------------- events


@dataclass
class LiveEvent:
    family: str
    level_name: str
    level_price: float
    orient: int
    kind: str
    slot: int
    ts: datetime
    day: date
    price: float
    k: int
    confirm: str
    penetration_units: float
    unit: float
    prev_range: float
    conditions: dict[str, str]
    input_fingerprint: str
    contexts: dict[int, dict[str, Any]] = field(default_factory=dict)

    @property
    def event_id(self) -> str:
        return "E-" + K.canonical_hash([self.day.isoformat(), self.family, self.slot, round(self.level_price, 4),
                                         self.k])[:20]

    @property
    def end(self) -> datetime:
        return self.ts + timedelta(minutes=5)


def detect_events(pack: EvidencePack, sess: Session, lv: Levels, atr_seq: Sequence[float],
                  atr_lag_fn) -> list[LiveEvent]:
    """All events so far in the (contiguous) current session; atr_seq aligned with its bars."""
    if not lv.available or not sess.contiguous or not sess.bars:
        return []
    o, h, l, c = sess.arrays()
    cuts = pack.breakouts["cuts"]
    pol = pack.policy
    out = []
    for name, L, orient, opp in (("PDH", lv.pdh, 1, lv.pdl), ("PDL", lv.pdl, -1, lv.pdh)):
        for ev in K.scan_crossings(o, h, l, c, L, orient, lv.unit, pol):
            b = ev.bar
            cond = K.event_conditions(o=o, h=h, l=l, c=c, b=b, orient=orient, kind=ev.kind, k=ev.k,
                                      confirm=ev.confirm, level=L, opposite_level=opp, unit=lv.unit,
                                      prev_close=lv.prev_close, prev_dir=lv.prev_dir, prev_range=lv.prev_range,
                                      atr=atr_seq, atr_lag=atr_lag_fn(b), cuts=cuts)
            fp = K.canonical_hash([[round(x, 4) for x in (o[j], h[j], l[j], c[j])] for j in range(b + 1)]
                                  + [lv.pdh, lv.pdl, lv.unit])
            out.append(LiveEvent(K.family_of(name, ev.kind), name, L, orient, ev.kind, b, sess.bars[b].ts, sess.day,
                                 ev.close, ev.k, ev.confirm, ev.penetration_units, lv.unit, lv.prev_range, cond, fp))
    out.sort(key=lambda e: (e.slot, e.family))
    return out


def _cell_summary(cell: dict[str, Any], unit: float) -> dict[str, Any]:
    if not cell or not cell.get("n"):
        return {"n": 0}
    oc, fl, d = cell.get("outcome") or {}, cell.get("flags") or {}, cell.get("dist") or {}

    def fr(src, k):
        x = src.get(k) or {}
        return {"frequency": x.get("p"), "ci95": x.get("ci95"), "k": x.get("k")}

    def pts(name):
        x = d.get(name)
        return None if not x else {k: v * unit for k, v in x.items()}

    return {"n": cell["n"], "sessions": cell.get("sessions"), "n_incomplete": cell.get("n_incomplete"),
            "continuation": fr(oc, "CONTINUATION"), "reversal": fr(oc, "REVERSAL"),
            "consolidation": fr(oc, "CONSOLIDATION"), "retest": fr(fl, "retest"),
            "retest_hold": fr(fl, "retest_hold"), "failure_crossed_back": fr(fl, "crossed_back"),
            "reached_mid": fr(fl, "reached_mid"), "reached_opposite": fr(fl, "reached_opposite"),
            "reached_ext25": fr(fl, "reached_ext25"), "reached_ext50": fr(fl, "reached_ext50"),
            "net_pct": d.get("net_pct"), "mfe_pct": d.get("mfe_pct"), "mae_pct": d.get("mae_pct"),
            "net_points_at_current_unit": pts("net_units"), "mfe_points_at_current_unit": pts("mfe_units"),
            "mae_points_at_current_unit": pts("mae_units"), "times_median_bars": cell.get("times_median_bars"),
            "placebo_expected": cell.get("placebo_expected"), "gross_mean_pct": cell.get("gross_mean_pct"),
            "net_mean_pct_after_round_trip_cost": cell.get("net_mean_pct_after_round_trip_cost")}


def event_context(pack: EvidencePack, ev: LiveEvent, horizon: int) -> dict[str, Any]:
    bo = pack.breakouts
    cells = (bo["conditional"].get(ev.family) or {}).get(str(horizon)) or {}
    base = cells.get("PERIOD=ALL") or {}
    n = int(base.get("n") or 0)
    if not cells:
        return {"horizon_bars": horizon, "evidence_class": "UNAVAILABLE", "n": 0}
    matched = []
    for name in K.CONDITION_NAMES:
        val = ev.conditions.get(name)
        cell = cells.get(f"{name}={val}")
        if cell and cell.get("n"):
            s = _cell_summary(cell, ev.unit)
            matched.append({"condition": name, "value": val, "n": s["n"],
                            "continuation": s["continuation"]["frequency"], "reversal": s["reversal"]["frequency"],
                            "retest": s["retest"]["frequency"], "evidence_class": _evidence_label(s["n"])})
    scen = [sc for sc in bo.get("scenarios", []) if sc["family"] == ev.family and int(sc["horizon"]) == horizon
            and all(ev.conditions.get(k) == v for k, v in sc["where"].items())]
    calib = ((bo.get("calibration") or {}).get("families", {}).get(ev.family) or {}).get(str(horizon)) or {}
    return {"horizon_bars": horizon, "horizon": K.HORIZON_LABELS.get(horizon, f"{horizon} bars"),
            "evidence_class": _evidence_label(n), "n": n, "family": _cell_summary(base, ev.unit),
            "conditions": matched, "scenario_hypotheses": scen,
            "hypotheses": (bo.get("evidence", {}).get(ev.family) or {}).get(str(horizon), {}),
            "calibration": {k: {"status": v.get("status"), "pre_holdout_frequency": v.get("pre_holdout_frequency"),
                                "holdout_frequency": v.get("holdout_frequency")} for k, v in calib.items()},
            "session_end_reason": K.session_end_reason(ev.slot, horizon),
            "wording": "historical conditional frequency (not a calibrated probability; not a trading signal)"}


def level_status(lv: Levels, sess: Session) -> dict[str, Any]:
    if not lv.available or not sess.bars:
        return {"available": False, "reason": lv.reason}
    c = sess.bars[-1].c
    hi = max(b.h for b in sess.bars)
    lo = min(b.l for b in sess.bars)

    def one(L, orient):
        d = c - L
        pos = "ABOVE" if d > 0 else "BELOW" if d < 0 else "AT"
        return {"level": L, "distance_points": d, "distance_pct": d / c * 100, "distance_units": d / lv.unit,
                "position": pos, "traded_beyond_today": (hi > L) if orient > 0 else (lo < L)}

    return {"available": True, "reason": "ELIGIBLE", "pdh": one(lv.pdh, 1), "pdl": one(lv.pdl, -1),
            "mid": lv.mid, "prev_range": lv.prev_range, "unit_atr": lv.unit, "prev_day": lv.prev_day,
            "open_position": ("ABOVE_PDH" if sess.bars[0].o > lv.pdh else "BELOW_PDL" if sess.bars[0].o < lv.pdl
                              else "INSIDE")}


# ---------------------------------------------------------------------- full analysis


@dataclass
class Analysis:
    status: str
    reason: str
    as_of: str | None = None
    session_day: str | None = None
    slot: int | None = None
    bars_used: int = 0
    bars_rejected: int = 0
    current_session_bars: int = 0
    levels: dict[str, Any] = field(default_factory=dict)
    forecast: dict[str, Any] = field(default_factory=dict)
    regime: dict[str, Any] = field(default_factory=dict)
    vol_conditions: list[dict[str, Any]] = field(default_factory=list)
    events: list[LiveEvent] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    sessions: list[Session] = field(default_factory=list, repr=False)
    atr_by_ts: dict[datetime, float] = field(default_factory=dict, repr=False)


def analyse(pack: EvidencePack, items: Iterable[Any]) -> Analysis:
    bars, rejected = normalise_bars(items)
    if not bars:
        return Analysis("UNAVAILABLE", "NO_COMPLETED_5M_BARS", bars_rejected=rejected)
    atr = K.wilder_atr([b.h for b in bars], [b.l for b in bars], [b.c for b in bars])
    atr_by_ts = {b.ts: float(a) for b, a in zip(bars, atr) if math.isfinite(a)}
    idx_of = {b.ts: i for i, b in enumerate(bars)}
    sessions = group_sessions(bars)
    cur = sessions[-1]
    last = cur.bars[-1]
    an = Analysis("OK", "OK", last.end.isoformat(), cur.day.isoformat(), last.slot, len(bars), rejected,
                  len(cur.bars), sessions=sessions, atr_by_ts=atr_by_ts)
    if len(bars) < ATR_WARMUP_BARS:
        an.warnings.append(f"ATR warm-up: only {len(bars)} bars available (research ATR uses a long continuous series)")
        an.status, an.reason = "DEGRADED", "ATR_WARMUP"
    if not cur.contiguous:
        an.warnings.append("current session has missing 5-minute bars: event detection disabled for this session")
    a_last = atr_by_ts.get(last.ts)
    lv = session_levels(sessions, atr_by_ts)
    an.levels = level_status(lv, cur)
    if a_last is None:
        an.status, an.reason = "DEGRADED", "ATR_UNAVAILABLE"
        return an
    i_last = idx_of[last.ts]
    lag = atr[i_last - K.VOL_TREND_LAG] if i_last >= K.VOL_TREND_LAG else float("nan")
    ratio = a_last / lag if math.isfinite(lag) and lag > 0 else None
    an.forecast = volatility_forecast(pack, close=last.c, atr=a_last, slot=last.slot)
    srs = (max(b.h for b in cur.bars) - min(b.l for b in cur.bars)) / cur.bars[0].o * 100
    an.regime = volatility_regime(pack, atr_pct=a_last / last.c * 100, slot=last.slot, atr_ratio=ratio,
                                  session_range_pct=srs, tercile_cell=an.forecast["vol_tercile"])
    an.vol_conditions = volatility_conditions(pack, sess=cur, atr=a_last)
    atr_seq = [atr_by_ts.get(b.ts, float("nan")) for b in cur.bars]

    def atr_lag_fn(b: int) -> float | None:
        i = idx_of[cur.bars[b].ts] - K.VOL_TREND_LAG
        return float(atr[i]) if i >= 0 and math.isfinite(atr[i]) else None

    an.events = detect_events(pack, cur, lv, atr_seq, atr_lag_fn)
    for ev in an.events:
        for hz in K.HORIZON_BARS:
            ev.contexts[hz] = event_context(pack, ev, hz)
    if not lv.available:
        an.warnings.append(f"PDH/PDL unavailable: {lv.reason}")
    return an


def resolve_event_outcome(sessions: list[Session], ev_day: str, slot: int, horizon: int, level: float, orient: int,
                          kind: str, unit: float, prev_range: float, policy: K.BreakoutPolicy) -> dict[str, Any]:
    sess = next((s for s in sessions if s.day.isoformat() == ev_day), None)
    if sess is None:
        return {"complete": False, "reason": "BARS_NOT_LOADED"}
    if not sess.contiguous:
        return {"complete": False, "reason": "DATA_GAP"}
    _o, h, l, c = sess.arrays()
    res = K.measure_path(h, l, c, slot, horizon, level, orient, kind, unit, prev_range, K.BARS_PER_SESSION, policy)
    if not res["complete"] and res["reason"] == "PENDING" and sessions[-1].day.isoformat() != ev_day:
        return {"complete": False, "reason": "DATA_GAP"}
    return res


def resolve_forecast_outcome(sessions: list[Session], day: str, slot: int, bars: int) -> dict[str, Any]:
    sess = next((s for s in sessions if s.day.isoformat() == day), None)
    if sess is None:
        return {"complete": False, "reason": "BARS_NOT_LOADED"}
    by = {b.slot: b for b in sess.bars}
    end = slot + bars if bars else K.BARS_PER_SESSION - 1
    need = list(range(slot, end + 1))
    if not all(j in by for j in need):
        if sessions[-1].day.isoformat() == day and max(by) < end:
            return {"complete": False, "reason": "PENDING"}
        return {"complete": False, "reason": "DATA_GAP"}
    c0 = by[slot].c
    hi = max(by[j].h for j in need[1:])
    lo = min(by[j].l for j in need[1:])
    rng = max(hi - lo, 1e-4 * c0)
    return {"complete": True, "reason": "COMPLETE", "realised_range_points": rng, "realised_log": math.log(rng / c0),
            "abs_move_points": abs(by[end].c - c0)}


__all__ = ["ANALYSIS_VERSION", "Analysis", "Bar", "EVIDENCE_CLASSES", "LiveEvent", "Levels", "Session", "analyse",
           "detect_events", "event_context", "group_sessions", "level_status", "normalise_bars",
           "resolve_event_outcome", "resolve_forecast_outcome", "session_levels", "volatility_forecast",
           "volatility_regime"]
