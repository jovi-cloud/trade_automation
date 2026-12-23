"""Live intelligence service: analysis of completed bars, append-only recording and evaluation.

Read-only with respect to trading: it never touches orders, positions, risk configuration, the engine
journal or broker state; its only write target is its own append-only SQLite store. Forecasts are
recorded only for fresh bars (a stale bar's "forecast" would be retrospective); events found late
(for example when the UI starts mid-session) are recorded with their detection latency and excluded
from live performance figures.
"""

from __future__ import annotations

import json
import threading
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from . import analysis as A
from . import core as K
from .evidence import EvidencePack, EvidenceUnavailable, load_pack
from .store import LiveIntelligenceStore, dumps

SERVICE_VERSION = "live_intelligence.service.m35.v1"
SOURCE_LIVE = "LIVE"
SOURCE_REPLAY = "HISTORICAL_REPLAY"
FRESH_WINDOW_S = 600.0
LATE_AFTER_S = 600.0
LIVE_STORE_RELATIVE = Path("live_intelligence") / "live_intelligence.sqlite"
TERMINAL = ("COMPLETE", "INCOMPLETE_SESSION_END", "DATA_GAP", "UNRESOLVABLE_BARS_UNAVAILABLE")


def _utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


class LiveIntelligenceService:
    def __init__(self, *, pack_path: str | Path, store_path: str | Path | None = None, source: str = SOURCE_LIVE,
                 clock: Callable[[], datetime] | None = None, fresh_window_s: float = FRESH_WINDOW_S,
                 late_after_s: float = LATE_AFTER_S) -> None:
        self.pack_path = Path(pack_path)
        self.store = LiveIntelligenceStore(store_path) if store_path else None
        self.source = source
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.fresh_window_s = fresh_window_s
        self.late_after_s = late_after_s
        self._pack: EvidencePack | None = None
        self._pack_mtime: float | None = None
        self._pack_error: str | None = None
        self._lock = threading.Lock()
        self._last_key: tuple | None = None
        self._last_snapshot: dict[str, Any] | None = None

    # ------------------------------------------------------------------ evidence

    def pack(self) -> EvidencePack | None:
        try:
            mtime = self.pack_path.stat().st_mtime
        except OSError:
            self._pack, self._pack_error = None, f"evidence pack not found: {self.pack_path.name}"
            return None
        if self._pack is None or mtime != self._pack_mtime:
            try:
                self._pack, self._pack_error = load_pack(self.pack_path), None
            except EvidenceUnavailable as exc:
                self._pack, self._pack_error = None, str(exc)
            self._pack_mtime = mtime
        return self._pack

    # ------------------------------------------------------------------ main entry

    def update(self, bars: Iterable[Any]) -> dict[str, Any]:
        items = list(bars)
        key = (len(items), str(getattr(items[-1], "timestamp", "")) if items else "",
               str(getattr(items[-1], "close", "")) if items else "")
        with self._lock:
            if key == self._last_key and self._last_snapshot is not None:
                return self._last_snapshot
            pack = self.pack()
            if pack is None:
                snap = {"status": "UNAVAILABLE", "reason": self._pack_error or "evidence pack unavailable",
                        "source": self.source, "events": [], "persistence": self._persistence({})}
                self._last_key, self._last_snapshot = key, snap
                return snap
            an = A.analyse(pack, items)
            write = {}
            if self.store is not None and an.sessions:
                try:
                    write = self._record(pack, an)
                except Exception as exc:  # noqa: BLE001 - persistence must never break analysis
                    write = {"error": f"{type(exc).__name__}: {exc}"}
            snap = self._snapshot(pack, an, write)
            self._last_key, self._last_snapshot = key, snap
            return snap

    # ------------------------------------------------------------------ recording

    def _record(self, pack: EvidencePack, an: A.Analysis) -> dict[str, Any]:
        now = self.clock()
        cur = an.sessions[-1]
        last = cur.bars[-1]
        age = (now - last.end).total_seconds()
        res: dict[str, Any] = {"forecasts": 0, "events": 0, "event_forecasts": 0, "outcomes": 0,
                               "forecast_outcomes": 0, "fresh": age <= self.fresh_window_s, "bar_age_s": age}
        prov = pack.provenance()
        if res["fresh"] and an.forecast and an.status == "OK":
            rows = []
            for wname, f in an.forecast["windows"].items():
                if f.get("status") != "OK":
                    continue
                rows.append({"forecast_id": "F-" + K.canonical_hash([self.source, last.ts.isoformat(), wname,
                                                                     prov["pack_hash"]])[:20],
                             "recorded_at": _utc(now), "source": self.source, "bar_ts": last.ts.isoformat(),
                             "session_day": cur.day.isoformat(), "slot": last.slot, "window": wname,
                             "horizon_bars": f["bars"], "close": last.c, "atr": an.forecast["atr"],
                             "regime_level": an.regime.get("level"), "regime_trend": an.regime.get("trend"),
                             "vol_tercile": an.forecast["vol_tercile"], "log_forecast": f["log_forecast"],
                             "range_points": f["range_points"], "q10_points": f["range_q10_points"],
                             "q90_points": f["range_q90_points"], "q25_points": f["range_q25_points"],
                             "q75_points": f["range_q75_points"], "abs_move_points": f["abs_move_points"],
                             "analogue_n": f["analogue_n"], "interval_cell": f["interval_cell"],
                             "evidence_json": dumps(f.get("evidence")), "method_version": A.ANALYSIS_VERSION,
                             "pack_hash": prov["pack_hash"], "evidence_run": prov["m35_run_id"]})
            res["forecasts"] = self.store.add_forecasts(rows)
        ev_rows, fc_rows = [], []
        for ev in an.events:
            lat = (now - ev.end).total_seconds()
            ev_rows.append({"event_id": ev.event_id, "recorded_at": _utc(now), "source": self.source,
                            "event_ts": ev.ts.isoformat(), "session_day": ev.day.isoformat(), "slot": ev.slot,
                            "family": ev.family, "kind": ev.kind, "level_name": ev.level_name,
                            "level_price": ev.level_price, "orient": ev.orient, "price": ev.price,
                            "crossing_number": ev.k, "confirmation": ev.confirm,
                            "penetration_units": ev.penetration_units, "unit_points": ev.unit,
                            "prev_range_points": ev.prev_range, "conditions_json": dumps(ev.conditions),
                            "input_fingerprint": ev.input_fingerprint, "detection_latency_s": max(0.0, lat),
                            "late_detection": int(lat > self.late_after_s), "method_version": K.CORE_VERSION,
                            "pack_hash": prov["pack_hash"], "evidence_run": prov["m35_run_id"]})
            for hz, ctx in ev.contexts.items():
                fc_rows.append({"event_id": ev.event_id, "horizon_bars": hz, "recorded_at": _utc(now),
                                "sample_size": int(ctx.get("n") or 0), "evidence_class": ctx.get("evidence_class"),
                                "outcome_distribution_json": dumps(ctx), "method_version": A.ANALYSIS_VERSION,
                                "pack_hash": prov["pack_hash"]})
        res["events"] = self.store.add_events(ev_rows)
        res["event_forecasts"] = self.store.add_event_forecasts(fc_rows)
        res["outcomes"] = self._resolve_events(pack, an, now)
        res["forecast_outcomes"] = self._resolve_forecasts(an, now)
        return res

    def _resolve_events(self, pack: EvidencePack, an: A.Analysis, now: datetime) -> int:
        first_day = an.sessions[0].day.isoformat()
        rows = []
        for r in self.store.pending_event_horizons(K.HORIZON_BARS):
            if r["source"] != self.source:
                continue
            out = A.resolve_event_outcome(an.sessions, r["session_day"], r["slot"], r["h"], r["level_price"],
                                          r["orient"], r["kind"], r["unit_points"], r["prev_range_points"],
                                          pack.policy)
            reason = out.get("reason")
            if reason == "BARS_NOT_LOADED" and r["session_day"] < first_day:
                reason = "UNRESOLVABLE_BARS_UNAVAILABLE"
            if reason not in TERMINAL:
                continue
            ev_dist = json.loads(r["dist"]) if r.get("dist") else {}
            rows.append({"event_id": r["event_id"], "horizon_bars": r["h"], "recorded_at": _utc(now),
                         "status": reason, "outcome_class": out.get("outcome"), "measures_json": dumps(out),
                         "evaluation_json": dumps(evaluate_event(ev_dist, out))})
        return self.store.add_event_outcomes(rows)

    def _resolve_forecasts(self, an: A.Analysis, now: datetime) -> int:
        first_day = an.sessions[0].day.isoformat()
        rows = []
        for r in self.store.pending_forecasts():
            if r["source"] != self.source:
                continue
            out = A.resolve_forecast_outcome(an.sessions, r["session_day"], r["slot"], r["horizon_bars"])
            reason = out["reason"]
            if reason == "BARS_NOT_LOADED" and r["session_day"] < first_day:
                reason = "UNRESOLVABLE_BARS_UNAVAILABLE"
            if reason not in TERMINAL:
                continue
            row = {"forecast_id": r["forecast_id"], "recorded_at": _utc(now), "status": reason}
            if out.get("complete"):
                rr = out["realised_range_points"]
                row |= {"realised_range_points": rr, "realised_log": out["realised_log"],
                        "error_log": out["realised_log"] - r["log_forecast"],
                        "inside_80": int(r["q10_points"] is not None and r["q10_points"] <= rr <= r["q90_points"]),
                        "inside_50": int(r["q25_points"] is not None and r["q25_points"] <= rr <= r["q75_points"]),
                        "abs_move_points": out["abs_move_points"]}
            rows.append(row)
        return self.store.add_forecast_outcomes(rows)

    # ------------------------------------------------------------------ snapshot

    def _persistence(self, write: dict[str, Any]) -> dict[str, Any]:
        if self.store is None:
            return {"enabled": False}
        try:
            counts = self.store.counts()
        except Exception as exc:  # noqa: BLE001
            counts = {"error": type(exc).__name__}
        return {"enabled": True, "store": self.store.path.name, "counts": counts, "last_write": write}

    def _snapshot(self, pack: EvidencePack, an: A.Analysis, write: dict[str, Any]) -> dict[str, Any]:
        outcomes = {}
        store_ok = self.store is not None and bool(write) and "error" not in write
        if store_ok and an.events:
            ids = tuple(e.event_id for e in an.events)
            q = ",".join("?" for _ in ids)
            try:
                for r in self.store.query(f"SELECT event_id, horizon_bars, status, outcome_class, measures_json "
                                          f"FROM event_outcomes WHERE event_id IN ({q})", ids):
                    outcomes[(r["event_id"], r["horizon_bars"])] = {
                        "status": r["status"], "outcome": r["outcome_class"],
                        "measures": json.loads(r["measures_json"])}
            except Exception:  # noqa: BLE001 - outcome display is optional
                outcomes = {}
        try:
            perf = self.performance() if store_ok else {}
        except Exception:  # noqa: BLE001
            perf = {}
        events = []
        for ev in an.events:
            events.append({"event_id": ev.event_id, "family": ev.family, "kind": ev.kind, "level_name": ev.level_name,
                           "level_price": ev.level_price, "price": ev.price, "slot": ev.slot,
                           "event_ts": ev.ts.isoformat(), "time": ev.end.strftime("%H:%M"), "crossing_number": ev.k,
                           "confirmation": ev.confirm, "penetration_units": ev.penetration_units,
                           "conditions": ev.conditions, "contexts": {str(h): c for h, c in ev.contexts.items()},
                           "outcomes": {str(h): outcomes.get((ev.event_id, h)) for h in K.HORIZON_BARS}})
        return {"status": an.status, "reason": an.reason, "source": self.source, "as_of": an.as_of,
                "session_day": an.session_day, "slot": an.slot, "bars_used": an.bars_used,
                "bars_rejected": an.bars_rejected, "current_session_bars": an.current_session_bars,
                "levels": an.levels, "forecast": an.forecast, "regime": an.regime,
                "vol_conditions": an.vol_conditions, "events": events, "warnings": an.warnings,
                "pack": pack.provenance(), "persistence": self._persistence(write),
                "research": research_summary(pack), "performance": perf,
                "versions": {"core": K.CORE_VERSION, "analysis": A.ANALYSIS_VERSION, "service": SERVICE_VERSION}}

    def performance(self) -> dict[str, Any]:
        return performance_report(self.store, self.source) if self.store is not None else {}


# ---------------------------------------------------------------------- evaluation


_RESEARCH_CACHE: dict[str, list[dict[str, Any]]] = {}


def research_summary(pack: EvidencePack) -> list[dict[str, Any]]:
    """Per family x horizon: historical frequencies, placebo expectation and hypothesis statuses."""
    if pack.content_hash in _RESEARCH_CACHE:
        return _RESEARCH_CACHE[pack.content_hash]
    bo = pack.breakouts
    rows = []
    for fam in K.FAMILIES:
        for h in K.HORIZON_BARS:
            cell = ((bo["conditional"].get(fam) or {}).get(str(h)) or {}).get("PERIOD=ALL") or {}
            oc = cell.get("outcome") or {}
            ev = (bo.get("evidence", {}).get(fam) or {}).get(str(h)) or {}
            pe = cell.get("placebo_expected") or {}
            rows.append({"family": fam, "horizon": K.HORIZON_LABELS[h], "n": cell.get("n", 0),
                         "continuation": (oc.get("CONTINUATION") or {}).get("p"),
                         "reversal": (oc.get("REVERSAL") or {}).get("p"),
                         "placebo_continuation": pe.get("CONTINUATION"),
                         "status_continuation": (ev.get("CONTINUATION") or {}).get("status"),
                         "status_net": (ev.get("NET_UNITS") or {}).get("status"),
                         "status_trade_net": (ev.get("TRADE_NET") or {}).get("status"),
                         "net_mean_after_cost_pct": cell.get("net_mean_pct_after_round_trip_cost")})
    _RESEARCH_CACHE[pack.content_hash] = rows
    return rows


def evaluate_event(dist: dict[str, Any], out: dict[str, Any]) -> dict[str, Any]:
    """Brier scores of the recorded historical frequencies against the realised outcome."""
    if not out.get("complete"):
        return {"evaluated": False, "reason": out.get("reason")}
    fam = dist.get("family") or {}
    res: dict[str, Any] = {"evaluated": True, "evidence_class": dist.get("evidence_class")}
    for key, realised in (("continuation", out["outcome"] == "CONTINUATION"),
                          ("reversal", out["outcome"] == "REVERSAL"),
                          ("retest", bool(out.get("retest"))),
                          ("failure_crossed_back", bool(out.get("crossed_back")))):
        p = (fam.get(key) or {}).get("frequency")
        res[key] = {"recorded_frequency": p, "realised": int(realised),
                    "brier": None if p is None else (p - float(realised)) ** 2}
    mfe = fam.get("mfe_points_at_current_unit") or {}
    if mfe.get("q10") is not None:
        res["mfe_inside_q10_q90"] = bool(mfe["q10"] <= out["mfe_points"] <= mfe["q90"])
    return res


def performance_report(store: LiveIntelligenceStore, source: str | None = None) -> dict[str, Any]:
    """Calibration / performance by event type, horizon, regime, time of day and scenario."""
    where = "WHERE e.source = ?" if source else ""
    args = (source,) if source else ()
    rows = store.query("SELECT e.family, e.late_detection, e.conditions_json, o.horizon_bars, o.status, "
                       "o.outcome_class, o.evaluation_json FROM event_outcomes o JOIN event_records e "
                       f"USING (event_id) {where}", args)
    groups: dict[str, dict[str, dict[str, list[float]]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    excluded_late = 0
    for r in rows:
        if r["status"] != "COMPLETE":
            continue
        if r["late_detection"]:
            excluded_late += 1
            continue
        ev = json.loads(r["evaluation_json"])
        cond = json.loads(r["conditions_json"])
        h = K.HORIZON_LABELS.get(r["horizon_bars"], str(r["horizon_bars"]))
        keys = {"family": f"{r['family']} {h}", "regime": f"{cond.get('VOL_REGIME')} {h}",
                "time_of_day": f"{cond.get('SEGMENT')} {h}", "scenario": f"{r['family']} {cond.get('OPEN_POSITION')}/"
                f"{cond.get('CROSSING_NUMBER')} {h}"}
        for dim, k in keys.items():
            g = groups[dim][k]
            c = ev.get("continuation") or {}
            g["realised_continuation"].append(c.get("realised", 0))
            if c.get("recorded_frequency") is not None:
                g["recorded_frequency"].append(c["recorded_frequency"])
                g["brier"].append(c["brier"])
    summary = {dim: {k: {"n": len(g["realised_continuation"]),
                         "realised_continuation_rate": sum(g["realised_continuation"]) / len(g["realised_continuation"]),
                         "mean_recorded_frequency": (sum(g["recorded_frequency"]) / len(g["recorded_frequency"])
                                                     if g["recorded_frequency"] else None),
                         "brier": sum(g["brier"]) / len(g["brier"]) if g["brier"] else None}
                     for k, g in sorted(d.items())} for dim, d in groups.items()}
    frows = store.query("SELECT f.window, f.regime_level, o.status, o.inside_80, o.inside_50, o.error_log FROM "
                        "forecast_outcomes o JOIN forecast_records f USING (forecast_id)"
                        + (" WHERE f.source = ?" if source else ""), args)
    fsum: dict[str, dict[str, Any]] = {}
    for dim in ("window", "regime_level"):
        acc: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in frows:
            if r["status"] == "COMPLETE":
                acc[str(r[dim])].append(r)
        fsum[dim] = {k: {"n": len(v), "coverage_80": sum(x["inside_80"] for x in v) / len(v),
                         "coverage_50": sum(x["inside_50"] for x in v) / len(v),
                         "mean_error_log": sum(x["error_log"] for x in v) / len(v)} for k, v in sorted(acc.items())}
    return {"events": summary, "events_excluded_late_detection": excluded_late,
            "event_outcomes_total": len(rows), "forecasts": fsum, "forecast_outcomes_total": len(frows),
            "note": "Live evaluation accumulates from the first recorded session; it is not forward validation of the "
                    "historical research until a pre-registered minimum sample exists."}


__all__ = ["LiveIntelligenceService", "SERVICE_VERSION", "SOURCE_LIVE", "SOURCE_REPLAY", "evaluate_event",
           "performance_report"]
