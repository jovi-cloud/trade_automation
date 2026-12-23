"""Display text for live intelligence snapshots (pure formatting, no new numbers).

Every frequency is labelled as a historical conditional frequency with its sample size; ranges are
labelled as forecasts with an uncertainty band, never as boundaries. When the snapshot does not hold a
value, the text says UNAVAILABLE instead of inventing one.
"""

from __future__ import annotations

from typing import Any

from . import core as K

FREQ_WORDING = "historical frequency"
RANGE_NOTE = "forecast range with 80% historical band - not a boundary"
WINDOW_LABELS = {"15m": "Next 15m range", "30m": "Next 30m range", "60m": "Next 60m range", "REST": "Rest of session"}


def _num(v: Any, nd: int = 0) -> str:
    if v is None:
        return "-"
    return f"{v:,.{nd}f}"


def _pct(p: Any) -> str:
    return "-" if p is None else f"{p * 100:.0f}%"


def available(snap: dict[str, Any] | None) -> bool:
    return bool(snap) and snap.get("status") in ("OK", "DEGRADED")


def headline(snap: dict[str, Any] | None) -> tuple[str, str]:
    if not snap:
        return "LIVE INTELLIGENCE: UNAVAILABLE", "NEUTRAL"
    st = snap.get("status")
    if st == "OK":
        return f"LIVE INTELLIGENCE · as of {str(snap.get('as_of', ''))[11:16]} IST · evidence " \
               f"{(snap.get('pack') or {}).get('pack_hash', '')[:10]}", "OK"
    return f"LIVE INTELLIGENCE: {st} ({snap.get('reason')})", "AMBER" if st == "DEGRADED" else "NEUTRAL"


def regime_text(snap: dict[str, Any] | None) -> tuple[str, str]:
    if not available(snap) or not snap.get("regime"):
        return "UNAVAILABLE", "NEUTRAL"
    r = snap["regime"]
    pct = r.get("atr_percentile")
    kind = {"LOW": "NEUTRAL", "NORMAL": "OK", "ELEVATED": "AMBER", "UNUSUAL": "CRITICAL"}.get(r.get("level"), "NEUTRAL")
    return f"{r.get('label')} (ATR pctl {pct:.0f})" if pct is not None else str(r.get("label")), kind


def window_text(snap: dict[str, Any] | None, window: str) -> str:
    if not available(snap) or not snap.get("forecast"):
        return "UNAVAILABLE"
    w = (snap["forecast"].get("windows") or {}).get(window) or {}
    if w.get("status") != "OK":
        return {"BEYOND_SESSION_CLOSE": "n/a (window passes session close)",
                "SESSION_COMPLETE": "n/a (session complete)"}.get(w.get("status"), "UNAVAILABLE")
    return (f"~{_num(w['range_points'])} pts ({w['range_pct']:.2f}%) · band {_num(w.get('range_q10_points'))}-"
            f"{_num(w.get('range_q90_points'))} · abs move ~{_num(w.get('abs_move_points'))}")


def level_text(snap: dict[str, Any] | None) -> str:
    if not available(snap):
        return "UNAVAILABLE"
    lv = snap.get("levels") or {}
    if not lv.get("available"):
        return f"UNAVAILABLE ({lv.get('reason')})"
    h, l_ = lv["pdh"], lv["pdl"]
    return (f"PDH {_num(h['level'], 1)} ({h['distance_points']:+,.0f} pts) · PDL {_num(l_['level'], 1)} "
            f"({l_['distance_points']:+,.0f} pts)")


def last_event(snap: dict[str, Any] | None) -> dict[str, Any] | None:
    if not available(snap):
        return None
    ev = snap.get("events") or []
    return ev[-1] if ev else None


def event_text(snap: dict[str, Any] | None) -> str:
    if not available(snap):
        return "UNAVAILABLE"
    lv = snap.get("levels") or {}
    if not lv.get("available"):
        return "PDH/PDL unavailable"
    ev = last_event(snap)
    if ev is None:
        return "No PDH/PDL crossing this session"
    return f"{ev['family'].replace('_', ' ')} at {ev['time']} ({ev['confirmation']}, crossing #{ev['crossing_number']})"


def context_text(ev: dict[str, Any] | None, horizon: int = 12) -> str:
    if ev is None:
        return "-"
    c = (ev.get("contexts") or {}).get(str(horizon)) or {}
    if not c or c.get("evidence_class") in ("UNAVAILABLE", None):
        return "UNAVAILABLE"
    if c["evidence_class"] == "INSUFFICIENT_EVIDENCE":
        return f"INSUFFICIENT_EVIDENCE (n={c.get('n', 0)})"
    if c.get("session_end_reason"):
        return f"{K.HORIZON_LABELS.get(horizon)}: n/a (horizon passes session close)"
    f = c.get("family") or {}
    return (f"{K.HORIZON_LABELS.get(horizon)}: continuation {_pct((f.get('continuation') or {}).get('frequency'))} · "
            f"reversal {_pct((f.get('reversal') or {}).get('frequency'))} · retest "
            f"{_pct((f.get('retest') or {}).get('frequency'))} ({FREQ_WORDING}, n={c['n']:,}"
            f"{', LOW_SAMPLE' if c['evidence_class'] == 'LOW_SAMPLE' else ''})")


def horizon_rows(ev: dict[str, Any]) -> list[list[str]]:
    """Rows: horizon, evidence, n, continuation, reversal, consolidation, retest, failure, MFE med, MAE med, actual."""
    rows = []
    for h in K.HORIZON_BARS:
        c = (ev.get("contexts") or {}).get(str(h)) or {}
        f = c.get("family") or {}
        mfe = (f.get("mfe_points_at_current_unit") or {})
        mae = (f.get("mae_points_at_current_unit") or {})
        oc = (ev.get("outcomes") or {}).get(str(h))
        actual = "pending" if not oc else (oc.get("outcome") or oc.get("status"))
        if c.get("session_end_reason"):
            actual = "INCOMPLETE (session end)"
        rows.append([K.HORIZON_LABELS[h], str(c.get("evidence_class", "UNAVAILABLE")), f"{c.get('n', 0):,}",
                     _pct((f.get("continuation") or {}).get("frequency")),
                     _pct((f.get("reversal") or {}).get("frequency")),
                     _pct((f.get("consolidation") or {}).get("frequency")),
                     _pct((f.get("retest") or {}).get("frequency")),
                     _pct((f.get("failure_crossed_back") or {}).get("frequency")),
                     _num(mfe.get("q50")), _num(mae.get("q50")), str(actual)])
    return rows


HORIZON_HEADERS = ["Horizon", "Evidence", "n", "Continuation", "Reversal", "Consolidation", "Retest", "Crossed back",
                   "MFE med (pts)", "MAE med (pts)", "Actual"]


def condition_rows(ev: dict[str, Any], horizon: int = 12) -> list[list[str]]:
    c = (ev.get("contexts") or {}).get(str(horizon)) or {}
    return [[m["condition"], str(m["value"]), f"{m['n']:,}", _pct(m.get("continuation")), _pct(m.get("reversal")),
             _pct(m.get("retest")), m["evidence_class"]] for m in c.get("conditions", [])]


CONDITION_HEADERS = ["Condition", "Live value", "n", "Continuation", "Reversal", "Retest", "Evidence"]


def forecast_rows(snap: dict[str, Any] | None) -> list[list[str]]:
    if not available(snap) or not snap.get("forecast"):
        return []
    rows = []
    for wname, w in (snap["forecast"].get("windows") or {}).items():
        if w.get("status") != "OK":
            rows.append([WINDOW_LABELS.get(wname, wname), w.get("status", "-"), "-", "-", "-", "-", "-", "-"])
            continue
        ev = w.get("evidence") or {}
        status = (ev.get("vs_seasonal") or {}).get("status") or "-"
        cov = w.get("holdout_coverage_80")
        rows.append([WINDOW_LABELS.get(wname, wname), f"{_num(w['range_points'])} ({w['range_pct']:.2f}%)",
                     f"{_num(w.get('range_q10_points'))}-{_num(w.get('range_q90_points'))}",
                     _num(w.get("abs_move_points")), f"{w['analogue_n']:,} ({w['interval_cell']})",
                     "-" if cov is None else f"{cov * 100:.0f}%", status, w.get("model", "-")])
    return rows


FORECAST_HEADERS = ["Window", "Expected range", "80% band (pts)", "Abs move (pts)", "Analogue n (cell)",
                    "Holdout 80% coverage", "Evidence (M3.4)", "Model"]


__all__ = ["CONDITION_HEADERS", "FORECAST_HEADERS", "FREQ_WORDING", "HORIZON_HEADERS", "RANGE_NOTE", "WINDOW_LABELS",
           "available", "condition_rows", "context_text", "event_text", "forecast_rows", "headline", "horizon_rows",
           "last_event", "level_text", "regime_text", "window_text"]
