"""QORVEX M3.5: post-crossing PDH / PDL behaviour, conditional scenarios, live volatility evidence and
the frozen live evidence pack.

Research only, on the registered genuine NIFTY 50 5-minute dataset (source CSV hashed, never modified).
Reads the M3.4 report JSON (frozen volatility model + statuses) and opens the M3.2/M3.3/M3.4 stores
read-only for before/after counts. Writes only: the separate M3.5 store
data/historical_intelligence/historical_m35_research.sqlite, the M3.5 report JSON, the live evidence pack
data/historical_intelligence/live_evidence/qorvex_live_evidence_v1.json (never overwritten with different
content), and generated markdown under docs/research/. The historical replay of the live service runs in a
temporary directory. No broker, PostgreSQL, engine, collector, risk-configuration or execution access.

Usage:
    .venv\\Scripts\\python.exe scripts\\run_m3_5_research.py              # full run (idempotent)
    .venv\\Scripts\\python.exe scripts\\run_m3_5_research.py --no-repro   # skip the verification re-run
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.desk_ops.historical_evidence import read_gate  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled  # noqa: E402
from src.historical_intelligence.cost_model import ApprovedCostModel  # noqa: E402
from src.historical_intelligence.discovery import breakouts as BO  # noqa: E402
from src.historical_intelligence.discovery import volatility as Vm  # noqa: E402
from src.historical_intelligence.discovery.engine import DISCOVERY_ENGINE_VERSION, DiscoveryEngine  # noqa: E402
from src.historical_intelligence.discovery.evaluation import DiscoveryValidationConfig, Periods  # noqa: E402
from src.historical_intelligence.discovery.frame import MarketFrame  # noqa: E402
from src.historical_intelligence.discovery.hypotheses import DOMAINS  # noqa: E402
from src.historical_intelligence.discovery.library import Context  # noqa: E402
from src.historical_intelligence.discovery.m35 import (  # noqa: E402
    M35_LIMITATIONS,
    M35_PROGRAM_VERSION,
    M35Program,
    build_live_evidence_pack,
)
from src.historical_intelligence.discovery.store import DiscoveryStore  # noqa: E402
from src.historical_intelligence.permissions import HISTORICAL_CSV_SOURCE_ID, evaluate_permission  # noqa: E402
from src.historical_intelligence.service import DEFAULT_DB_PATH, HistoricalIntelligenceService  # noqa: E402
from src.live_intelligence import core as K  # noqa: E402
from src.live_intelligence.evidence import PACK_RELATIVE, load_pack  # noqa: E402
from src.live_intelligence.service import SOURCE_REPLAY, LiveIntelligenceService  # noqa: E402

CSV_PATH = REPO / "research" / "candidate_datasets" / "NIFTY 50_5minute.csv"
DATASET_ID = "NIFTY50_5M_HISTORICAL_CSV:v0001"
EXPECTED = {"file_sha256": "48c3a7b0044fa1158696d7efdc7b6762d4ffb1f562244226fa71819facc67362",
            "content_hash": "2d7f55fc42630414b5dda3c6ab19d4be274696123ee40328cf2146a3a355325f",
            "clean_candles": 203175, "sessions": 2709}
M34_RUN = "D-24e29d610df0"
M34_RESULTS_HASH = "9efd2ebbbd5cf621493f683a80de8d6079d0d8ce3f610961cdae4f0e5ead6945"
ORDER_VALUE_INR = 10_000.0
ORDER_BASIS = ("Owner-approved M3.5 research order value INR 10,000 (slippage 0.1% per side; transaction cost "
               "max(INR 20, 0.01%) per order); underlying-index research assumption, not options costs")
M35_DOMAINS = {k: v for k, v in DOMAINS.items() if k in "PQ"}
REPLAY_SESSIONS = 30
IST = ZoneInfo("Asia/Kolkata")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _log(msg: str) -> None:
    print(f"[{_now()}] {msg}", flush=True)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _counts_ro(db_path: Path) -> dict[str, int]:
    if not Path(db_path).exists():
        return {}
    conn = sqlite3.connect(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True, timeout=5.0)
    try:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                              "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
    finally:
        conn.close()


# ---------------------------------------------------------------------- formatting


def _f(v, nd=4, pct=False):
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, (int, np.integer)):
        return f"{int(v):,}"
    if isinstance(v, float):
        if v != 0 and (abs(v) < 10 ** -nd or abs(v) >= 1e6):
            return f"{v:.3g}"
        return f"{v:.{nd}f}" + ("%" if pct else "")
    return str(v)


def _p(x) -> str:
    return "-" if x is None else f"{x * 100:.1f}%"


def _table(header, rows) -> list[str]:
    out = ["| " + " | ".join(h.replace(" | ", " given ") for h in header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c).replace("|", "/") for c in r) + " |" for r in rows]
    return out


def _blk(r, period):
    return ((r.get("raw") or {}).get("blocks") or {}).get(period) or {}


def _eff(r, period):
    b = _blk(r, period)
    return b.get("mean") if r["kind"] == "EVENT" else b.get("effect")


HYP_HEAD = ["ID", "Hypothesis", "Tested direction", "Status", "Disc. effect", "Conf. effect", "Holdout effect",
            "Holdout n", "Holdout p", "BH q", "Net/trade (holdout)"]


def _hyp_table(results, pred) -> list[str]:
    rows = []
    for r in sorted(results, key=lambda r: r["hypothesis_id"]):
        if not pred(r):
            continue
        h = _blk(r, "HOLDOUT")
        rows.append([r["hypothesis_id"], r["title"], r.get("tested_direction") or "-", r["status"],
                     _f(_eff(r, "DISCOVERY")), _f(_eff(r, "CONFIRMATION")), _f(_eff(r, "HOLDOUT")), _f(h.get("n")),
                     _f(h.get("p"), 3), _f(r.get("bh_q"), 3), _f(h.get("net_mean")) if r["kind"] == "EVENT" else "n/a"])
    return _table(HYP_HEAD, rows) if rows else ["(none)"]


# ---------------------------------------------------------------------- report sections


def _family_table(d, fam) -> list[str]:
    cells = d["breakouts"]["conditional"][fam]
    rows = []
    for h in K.HORIZON_BARS:
        c = cells[str(h)]["PERIOD=ALL"]
        if not c.get("n"):
            rows.append([K.HORIZON_LABELS[h], "0"] + ["-"] * 14)
            continue
        oc, fl, ds = c["outcome"], c["flags"], c["dist"]
        rows.append([K.HORIZON_LABELS[h], _f(c["n"]), _f(c["n_incomplete"]), _p(oc["CONTINUATION"]["p"]),
                     _p(oc["REVERSAL"]["p"]), _p(oc["CONSOLIDATION"]["p"]), _p(fl["retest"]["p"]),
                     _p(fl["retest_hold"]["p"]), _p(fl["crossed_back"]["p"]), _p(fl["reached_mid"]["p"]),
                     _p(fl["reached_opposite"]["p"]), _p(fl["reached_ext25"]["p"]),
                     f"{_f(ds['mfe_pct']['q50'], 3)} / {_f(ds['mae_pct']['q50'], 3)}",
                     f"{_f(ds['mfe_units']['q50'], 2)} / {_f(ds['mae_units']['q50'], 2)}",
                     _f(c.get("gross_mean_pct"), 4), _f(c.get("net_mean_pct_after_round_trip_cost"), 4)])
    return _table(["Horizon", "n", "Incomplete", "Continuation", "Reversal", "Consolidation", "Retest", "Retest hold",
                   "Crossed back", "Reached MID", "Reached opposite", "Ext +25% range", "MFE / MAE med %",
                   "MFE / MAE med u", "Gross mean %", "Net mean % (after INR 60)"], rows)


def _placebo_table(d, fams) -> list[str]:
    rows = []
    for fam in fams:
        for h in K.HORIZON_BARS:
            for mt in ("CONTINUATION", "REVERSAL", "NET_UNITS"):
                c = d["breakouts"]["placebo_comparison"][fam][str(h)][mt]
                for per in ("DISCOVERY", "HOLDOUT"):
                    x = c[per]
                    rows.append([fam, K.HORIZON_LABELS[h], mt, per, _f(x["n"]), _f(x["observed"]),
                                 _f(x["placebo_expected"]), _f(x["difference"])])
    return _table(["Family", "Horizon", "Metric", "Period", "n", "Observed", "Placebo expected", "Difference"], rows)


def _calib_table(d) -> list[str]:
    rows = []
    for fam, by_h in d["breakouts"]["calibration"]["families"].items():
        for h, cell in by_h.items():
            for name, x in cell.items():
                rows.append([fam, K.HORIZON_LABELS[int(h)], name, _f(x.get("n_pre_holdout")), _f(x.get("n_holdout")),
                             _p(x.get("pre_holdout_frequency")), _p(x.get("holdout_frequency")),
                             "-" if not x.get("holdout_ci95") else f"{_p(x['holdout_ci95'][0])}-{_p(x['holdout_ci95'][1])}",
                             x.get("status")])
    return _table(["Family", "Horizon", "Quantity", "n pre-holdout", "n holdout", "Pre-holdout freq", "Holdout freq",
                   "Holdout 95% CI", "Status"], rows)


def _vol_section(d) -> list[str]:
    v = d["volatility_live"]
    L = ["## 4. Live volatility forecast evidence (M3.4 ATR model, frozen)", "",
         "The live forecast uses the M3.4 ATR model unchanged (coefficients fitted on discovery sessions and verified "
         "identical to the published M3.4 run). Uncertainty bands come from discovery residual quantiles within the "
         "time-of-day ATR% tercile of the forecast bar; coverage below is measured out of sample.", ""]
    rows = []
    for w, x in v["windows"].items():
        e = x["errors"]["HOLDOUT"]
        cov = x["coverage"]
        rows.append([w, ", ".join(f"{b:.4f}" for b in x["beta"]), _f(e["oos_r2_vs_seasonal"], 3), _f(e["bias_log"], 3),
                     _f(e["mae_log"], 3)] + [_p((cov.get(c) or {}).get("HOLDOUT", {}).get("inside_80"))
                                              for c in ("ALL", "LOW", "NORMAL", "HIGH")]
                    + [_f((x["abs_move_ratio"]["discovery"] or {}).get("q50"), 3)])
    L += _table(["Window", "beta (const, log ATR%, seasonal)", "Holdout R2 vs seasonal", "Holdout bias (log, "
                 "forecast - realised)", "Holdout MAE (log)", "80% band coverage ALL", "LOW", "NORMAL", "HIGH",
                 "Abs move / range (median)"], rows) + [""]
    L += ["Regime classification check (holdout, 60-minute window): realised minus seasonal log range by level, and "
          "realised minus ATR-forecast log range by trend.", ""]
    cv = v["classification_validation"]
    L += _table(["Level", "Holdout n", "Realised - seasonal (log)"],
                [[k, _f(x["HOLDOUT"]["n"]), _f(x["HOLDOUT"]["realised_minus_seasonal_log"], 3)]
                 for k, x in cv["by_level"].items()]) + [""]
    L += _table(["Trend", "Holdout n", "Realised - ATR forecast (log)"],
                [[k, _f(x["HOLDOUT"]["n"]), _f(x["HOLDOUT"]["realised_minus_atr_forecast_log"], 3)]
                 for k, x in cv["by_trend"].items()]) + [""]
    L += _table(["Condition (M3.4)", "Pre-holdout n", "Pre-holdout mean residual (log)", "Holdout n",
                 "Holdout mean residual (log)"],
                [[k, _f(x["PRE_HOLDOUT"]["n"]), _f(x["PRE_HOLDOUT"]["mean_resid_log"], 3), _f(x["HOLDOUT"]["n"]),
                  _f(x["HOLDOUT"]["mean_resid_log"], 3)] for k, x in v["condition_adjustments_60m"].items()]) + [""]
    return L


def write_report(rep, meta, path: Path) -> None:
    d = rep.descriptive
    res = rep.results
    cnt = d["breakouts"]["counts"]
    L = ["# QORVEX M3.5 research report: PDH / PDL post-crossing behaviour and live volatility evidence", "",
         "Research only. Historical conditional frequencies below are descriptive; they are not calibrated "
         "probabilities and not trading signals. Real execution and order mutation remain disabled.", "",
         "## 1. Run and provenance", "",
         f"- Run `{rep.run_id}` (published {rep.published}, duplicate of {rep.duplicate_of}); results hash "
         f"`{rep.results_hash}`; independent re-run hash `{meta['repro_hash']}` (match {meta['repro_match']}).",
         f"- Config fingerprint `{rep.config_fingerprint}`; registry fingerprint `{rep.registry_fingerprint}`; m = "
         f"{rep.m}; Bonferroni alpha/m = {_f(rep.adjusted_alpha, 6)}.",
         f"- Dataset `{DATASET_ID}`; file SHA-256 `{meta['file_sha256']}` (verified {meta['sha_verified']}); content "
         f"hash `{meta['content_hash']}`; {EXPECTED['clean_candles']:,} candles; {EXPECTED['sessions']:,} sessions.",
         f"- Periods: " + "; ".join(f"{k} {v['first_session']}..{v['last_session']} ({v['sessions']} sessions)"
                                    for k, v in rep.periods.items() if isinstance(v, dict) and "sessions" in v),
         f"- Live evidence pack `{meta['pack_path']}`; content hash `{meta['pack_hash']}`.",
         f"- M3.4 volatility coefficients identical to run `{M34_RUN}`: {meta['m34_coefficients_identical']}.",
         f"- Status counts: {rep.status_counts}.", "",
         "## 2. Methodology", "",
         "Event definitions (src/live_intelligence/core.py, shared verbatim by research and live analysis):", "",
         "```", K.__doc__.strip(), "```", "",
         f"- Policy: `{json.dumps(d['breakouts']['methodology']['core']['policy'])}`.",
         "- Horizons 6 / 12 / 24 completed 5-minute bars (30 / 60 / 120 minutes) after the event bar's close; an "
         "outcome whose horizon passes 15:25 is INCOMPLETE and excluded (never extended into the next session).",
         "- Outcome classes: CONTINUATION (favourable net move >= 0.5u and the horizon close still beyond the level), "
         "REVERSAL (horizon close back across the level), otherwise CONSOLIDATION. Failed events use the inside "
         "direction as favourable.",
         "- Placebo control: the same scanner on levels at open +/- z*u, z in "
         f"{d['breakouts']['methodology']['placebo_distances_units']}, discovery sessions only; expectation cells "
         f"{d['breakouts']['methodology']['baseline_keys']} with fallback to coarser cells (min "
         f"{d['breakouts']['methodology']['baseline_min_cell']} observations).",
         "- Conditions and their frozen discovery cut-offs:", ""]
    L += [f"  - **{k}**: {v}" for k, v in d["breakouts"]["methodology"]["conditions"].items()] + [""]
    L += ["## 3. Event counts", ""]
    rows = [[fam, _f(x["events"]["ALL"]), _f(x["events"]["DISCOVERY"]), _f(x["events"]["CONFIRMATION"]),
             _f(x["events"]["HOLDOUT"]), _f(x["sessions_with_event"]), json.dumps(x["confirmation"]),
             json.dumps(x["crossing_number"]), json.dumps(x["incomplete_by_horizon"])]
            for fam, x in cnt["families"].items()]
    L += _table(["Family", "All", "Discovery", "Confirmation", "Holdout", "Sessions", "Confirmation type",
                 "Crossing number", "Incomplete by horizon"], rows)
    L += ["", f"Eligible sessions: {cnt['eligible_sessions']:,}; placebo events (discovery): "
          f"{json.dumps(cnt['placebo_events'])}.", ""]
    L += _vol_section(d)
    for num, (title, fams) in enumerate((("PDH events", ("PDH_UPWARD_CROSS", "PDH_CLOSE_BREAKOUT",
                                                         "PDH_FAILED_BREAKOUT")),
                                         ("PDL events", ("PDL_DOWNWARD_CROSS", "PDL_CLOSE_BREAKDOWN",
                                                         "PDL_FAILED_BREAKDOWN"))), start=5):
        L += [f"## {num}. {title}: path behaviour (all periods, 2015-2026)", ""]
        for fam in fams:
            L += [f"### {fam}", ""] + _family_table(d, fam) + [""]
    L += ["## 7. Placebo comparison", "", "Observed versus the expectation for arbitrary levels at the same "
          "normalised distance, side, time of day, volatility regime, approach speed, crossing number and previous "
          "range (cells fitted on discovery placebo events).", ""]
    L += _placebo_table(d, list(K.FAMILIES)) + [""]
    L += ["## 8. PDH versus PDL", ""]
    rows = []
    for kind, by_h in d["breakouts"]["symmetry"].items():
        for h, cell in by_h.items():
            for mt, x in cell.items():
                rows.append([kind, K.HORIZON_LABELS[int(h)], mt, _f(x["PDH"]["n"]), _f(x["PDH"]["observed"]),
                             _f(x["PDH"]["placebo_adjusted"]), _f(x["PDL"]["n"]), _f(x["PDL"]["observed"]),
                             _f(x["PDL"]["placebo_adjusted"])])
    L += _table(["Kind", "Horizon", "Metric", "PDH n", "PDH observed", "PDH placebo-adj.", "PDL n", "PDL observed",
                 "PDL placebo-adj."], rows) + [""]
    L += ["## 9. Hypothesis results: post-crossing behaviour (domain P)", ""]
    for st in ("VALIDATED", "PROMISING", "EXPLORATORY", "INSUFFICIENT_DATA", "REJECTED"):
        L += [f"### {st}", ""] + _hyp_table(res, lambda r, st=st: r["domain"] == "P" and r["status"] == st) + [""]
    L += ["## 10. Conditional scenarios (domain Q) and the S9 screen", ""]
    scr = d.get("scenario_screen") or {}
    L += [f"S9 screen (discovery only): {scr.get('tested', 0):,} cells tested, {scr.get('below_n', 0):,} below the "
          f"minimum n, {scr.get('eligible', 0):,} passed the |z| / lift screen, {scr.get('promoted', 0)} promoted "
          f"(top-k); the screening log keeps {scr.get('logged', 0):,} entries with |z| >= 2.", ""]
    L += _hyp_table(res, lambda r: r["domain"] == "Q") + [""]
    L += ["## 11. Stability (placebo-adjusted, 60 minutes)", ""]
    rows = []
    for fam, x in d["breakouts"]["stability"].items():
        for mt, y in x.items():
            rows.append([fam, mt] + [f"{yy}: {_f(v['difference'], 3)} (n={v['n']})" for yy, v in
                                     list(y["by_year"].items())[-12:]][:12])
    L += [f"- {r[0]} {r[1]}: " + "; ".join(r[2:]) for r in rows] + [""]
    L += ["## 12. Frequency calibration on the holdout", "", d["breakouts"]["calibration"]["rule"], ""]
    L += _calib_table(d) + [""]
    L += ["## 13. Live service historical replay (parity)", ""]
    rp = meta["replay"]
    L += [f"- Sessions replayed bar by bar: {rp['sessions']} (last holdout sessions, source {SOURCE_REPLAY}, temporary "
          "store).",
          f"- Events: live {rp['live_events']} vs research {rp['research_events']}; mismatching sessions "
          f"{rp['event_mismatch_sessions']}; condition mismatches {rp['condition_mismatches']}.",
          f"- Forecast parity (60m log forecast, live vs research ATR model): max |difference| "
          f"{_f(rp['forecast_max_abs_diff'], 6)} over {rp['forecast_compared']} bars.",
          f"- Replay store counts: {json.dumps(rp['store_counts'])}.",
          f"- Replay performance (illustrative, in-sample holdout replay, not forward validation): "
          f"{json.dumps(rp['performance_forecasts'])[:900]}", ""]
    L += ["## 14. Limitations", ""] + [f"- {x}" for x in M35_LIMITATIONS] + [""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L), encoding="utf-8")


def write_catalogue(rep, regs, path: Path) -> None:
    res = {r["hypothesis_id"]: r for r in rep.results}
    L = ["# QORVEX M3.5 hypothesis catalogue", "",
         f"Run `{rep.run_id}`; m = {rep.m}; Bonferroni alpha/m = {_f(rep.adjusted_alpha, 6)}. Every hypothesis was "
         "registered (definition + fingerprint) before any confirmation or holdout evaluation.", ""]
    for dk, dn in M35_DOMAINS.items():
        L += [f"## Domain {dk}: {dn}", ""]
        for s in sorted((x for x in regs if x["domain"] == dk), key=lambda x: x["hypothesis_id"]):
            r = res[s["hypothesis_id"]]
            b = (r.get("raw") or {}).get("blocks") or {}
            L += [f"### {s['hypothesis_id']} — {s['title']}", "",
                  f"- **Status**: {r['status']} ({'; '.join(r['reasons'])[:600]})",
                  f"- **Origin / kind / claim**: {s['origin']} / {s['kind']} / {s['claim']}",
                  f"- **Motivation**: {s['motivation']}", f"- **Statement**: {s['statement']}",
                  f"- **Null hypothesis**: {s['null_hypothesis']}", f"- **Measurement**: {s['measurement']}",
                  f"- **Parameters**: `{json.dumps(s['params'], sort_keys=True)}`; sensitivity variants: "
                  f"`{json.dumps(s.get('sensitivity') or [])}`",
                  f"- **Tested direction**: {r.get('tested_direction')} (source {r.get('direction_source')})",
                  "- **Samples (discovery / confirmation / holdout)**: "
                  + " / ".join(_f((b.get(p) or {}).get("n")) for p in ("DISCOVERY", "CONFIRMATION", "HOLDOUT")),
                  "- **Effects (discovery / confirmation / holdout)**: "
                  + " / ".join(_f(_eff(r, p)) for p in ("DISCOVERY", "CONFIRMATION", "HOLDOUT")),
                  f"- **Holdout p / BH q**: {_f((b.get('HOLDOUT') or {}).get('p'), 3)} / {_f(r.get('bh_q'), 3)}",
                  "- **Checks**: " + "; ".join(f"{c['name']} {'PASS' if c['passed'] else 'FAIL'}"
                                               for c in r.get("checks") or []),
                  f"- **Economic verdict**: {r['economic_verdict']}", f"- **Fingerprint**: `{r['fingerprint']}`", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L), encoding="utf-8")


# ---------------------------------------------------------------------- M3.4 inputs and replay


def m34_inputs(path: Path) -> dict:
    d = json.loads(path.read_text(encoding="utf-8"))
    if d["run_id"] != M34_RUN or d["results_hash"] != M34_RESULTS_HASH:
        raise SystemExit(f"STOP: M3.4 report is not run {M34_RUN} / {M34_RESULTS_HASH[:12]}")
    status = {r["hypothesis_id"]: r["status"] for r in d["results"]}
    vol: dict[str, dict] = {}
    for s in d["registrations"]:
        p = s.get("params") or {}
        if s.get("builder") == "m34_vol_forecast_gain" and p.get("model") == "ATR":
            key = {"SEASONAL": "vs_seasonal", "PERSIST": "vs_persist"}.get(p.get("baseline"))
            if key:
                vol.setdefault(p["window"], {})[key] = {"hypothesis_id": s["hypothesis_id"],
                                                        "status": status[s["hypothesis_id"]]}
        if s.get("builder") == "m34_vol_condition":
            vol.setdefault("conditions", {})[p["condition"]] = {"hypothesis_id": s["hypothesis_id"],
                                                                "status": status[s["hypothesis_id"]]}
    coefs = {w: x["coefficients"]["ATR"] for w, x in d["descriptive"]["volatility_forecasts"].items()}
    return {"run_id": d["run_id"], "results_hash": d["results_hash"], "volatility_statuses": vol, "coefficients": coefs}


def replay(frame: MarketFrame, ctx: Context, pack_path: Path, n_sessions: int) -> dict:
    """Run the live service bar by bar over the last n holdout sessions; compare with research tables."""
    et = BO.real_events(frame, ctx)
    vm = Vm.fit_models(frame, ctx, 12)
    out = {"sessions": 0, "live_events": 0, "research_events": 0, "event_mismatch_sessions": 0,
           "condition_mismatches": 0, "forecast_max_abs_diff": 0.0, "forecast_compared": 0}
    with tempfile.TemporaryDirectory() as td:
        store = Path(td) / "replay.sqlite"
        clock = [datetime.now(timezone.utc)]
        svc = None
        for s in range(frame.S - n_sessions, frame.S):
            svc = LiveIntelligenceService(pack_path=pack_path, store_path=store, source=SOURCE_REPLAY,
                                          clock=lambda: clock[0])
            hist = []
            for ss in range(max(0, s - 13), s):
                d0 = frame.dates[ss]
                for b in range(frame.B):
                    ts = datetime(d0.year, d0.month, d0.day, 9, 15, tzinfo=IST) + timedelta(minutes=5 * b)
                    hist.append({"timestamp": ts.isoformat(), "open": frame.o[ss, b], "high": frame.h[ss, b],
                                 "low": frame.l[ss, b], "close": frame.c[ss, b]})
            d0 = frame.dates[s]
            cur = []
            snap = None
            for b in range(frame.B):
                ts = datetime(d0.year, d0.month, d0.day, 9, 15, tzinfo=IST) + timedelta(minutes=5 * b)
                cur.append({"timestamp": ts.isoformat(), "open": frame.o[s, b], "high": frame.h[s, b],
                            "low": frame.l[s, b], "close": frame.c[s, b]})
                clock[0] = (ts + timedelta(minutes=5, seconds=5)).astimezone(timezone.utc)
                snap = svc.update(hist + cur)
                w = (snap.get("forecast") or {}).get("windows", {}).get("60m") or {}
                if w.get("status") == "OK" and np.isfinite(vm.pred["ATR"][s, b]):
                    out["forecast_max_abs_diff"] = max(out["forecast_max_abs_diff"],
                                                       abs(w["log_forecast"] - float(vm.pred["ATR"][s, b])))
                    out["forecast_compared"] += 1
            live = sorted((e["family"], e["slot"], e["crossing_number"]) for e in snap["events"])
            m = et.s == s
            research = sorted(zip(et.family[m].tolist(), et.b[m].tolist(), et.k[m].tolist()))
            out["sessions"] += 1
            out["live_events"] += len(live)
            out["research_events"] += len(research)
            out["event_mismatch_sessions"] += int(live != research)
            idx = {(et.family[i], int(et.b[i])): i for i in np.nonzero(m)[0].tolist()}
            for e in snap["events"]:
                i = idx.get((e["family"], e["slot"]))
                if i is None or any(et.cond[n][i] != e["conditions"][n] for n in K.CONDITION_NAMES):
                    out["condition_mismatches"] += 1
        out["store_counts"] = svc.store.counts() if svc else {}
        perf = svc.performance() if svc else {}
        out["performance_forecasts"] = perf.get("forecasts")
        out["performance_events"] = perf.get("events")
    return out


# ---------------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab-db", default=str(DEFAULT_DB_PATH))
    ap.add_argument("--m35-db", default=None)
    ap.add_argument("--reports-dir", default=str(REPO / "data" / "historical_intelligence" / "reports"))
    ap.add_argument("--docs-dir", default=str(REPO / "docs" / "research"))
    ap.add_argument("--pack-path", default=str(REPO / PACK_RELATIVE))
    ap.add_argument("--no-repro", action="store_true")
    ap.add_argument("--replay-sessions", type=int, default=REPLAY_SESSIONS)
    args = ap.parse_args()

    gate = read_gate()
    if gate.mode != "DISABLED" or REAL_EXECUTION_AVAILABLE or order_mutation_enabled():
        _log(f"ABORT: unexpected safety state gate={gate.mode} real={REAL_EXECUTION_AVAILABLE}")
        return 2
    t0 = time.time()
    lab_db = Path(args.lab_db)
    stores = {"m32_evidence": lab_db, "m33_discovery": lab_db.with_name("historical_discovery.sqlite"),
              "m34_research": lab_db.with_name("historical_m34_research.sqlite")}
    before = {k: _counts_ro(p) for k, p in stores.items()}
    sha = _sha256(CSV_PATH)
    lab = HistoricalIntelligenceService(args.lab_db)
    info = lab.store.dataset(DATASET_ID)
    if info is None:
        _log(f"STOP: dataset {DATASET_ID} is not registered")
        return 3
    perm = evaluate_permission(lab.store.latest_permission(HISTORICAL_CSV_SOURCE_ID), HISTORICAL_CSV_SOURCE_ID)
    if not perm.allowed:
        _log(f"STOP: permission not authorised: {perm.reasons}")
        return 3
    sha_ok = sha == info.file_sha256 == EXPECTED["file_sha256"] and info.content_hash == EXPECTED["content_hash"]
    if not sha_ok:
        _log("STOP: dataset fingerprint mismatch")
        return 4
    qa = lab.assess(DATASET_ID)
    candles = list(qa.clean_candles)
    frame = MarketFrame.from_candles(candles)
    if len(candles) != EXPECTED["clean_candles"] or frame.S != EXPECTED["sessions"]:
        _log(f"STOP: clean candles {len(candles)} / sessions {frame.S} differ from the registered figures")
        return 4
    abnormal = tuple(sorted(qa.report.excluded_sessions))
    _log(f"dataset verified: {len(candles):,} candles, {frame.S:,} sessions, {len(abnormal)} abnormal sessions")
    model = ApprovedCostModel(order_value_inr=ORDER_VALUE_INR, order_value_basis=ORDER_BASIS)
    periods = Periods.for_sessions(frame.S, DiscoveryValidationConfig())
    reports = Path(args.reports_dir)
    m34 = m34_inputs(reports / "m3_4_research_results.json")

    m35_db = Path(args.m35_db) if args.m35_db else lab_db.with_name("historical_m35_research.sqlite")
    store = DiscoveryStore(m35_db)
    dataset = {"dataset_id": DATASET_ID, "partition": info.partition, "file_sha256": info.file_sha256,
               "content_hash": info.content_hash, "quality_report_hash": qa.report.report_hash,
               "source_id": info.source_id, "permission_status": perm.status}
    extra = {"cost_model": model.describe(), "m34_inputs": {k: v for k, v in m34.items() if k != "coefficients"}}
    t1 = time.time()
    rep = DiscoveryEngine(store).run(frame, dataset=dataset, cost_model=model, publish=True,
                                     program=M35Program(abnormal_dates=abnormal), extra_artifacts=extra,
                                     progress=lambda m: _log(m))
    _log(f"run {rep.run_id}: published={rep.published} duplicate_of={rep.duplicate_of} m={rep.m} "
         f"status={rep.status_counts} ({time.time() - t1:.1f}s)")
    repro_hash = repro_match = None
    if not args.no_repro:
        t1 = time.time()
        again = DiscoveryEngine(None).run(frame, dataset=dataset, cost_model=model, publish=False,
                                          program=M35Program(abnormal_dates=abnormal))
        repro_hash, repro_match = again.results_hash, again.results_hash == rep.results_hash
        _log(f"reproducibility re-run: match={repro_match} ({time.time() - t1:.1f}s)")

    vol = rep.descriptive["volatility_live"]["windows"]
    ident = all(np.allclose(vol[w]["beta"], m34["coefficients"][w]["beta"], rtol=0, atol=1e-9)
                and np.allclose(vol[w]["winsor"], m34["coefficients"][w]["winsor_bounds"][0], rtol=0, atol=1e-9)
                for w in vol)
    if not ident:
        _log("STOP: live ATR coefficients differ from the published M3.4 model")
        return 5
    regs = store.registrations(rep.duplicate_of or rep.run_id)
    pack = build_live_evidence_pack(descriptive=rep.descriptive, results=rep.results, specs=regs,
                                    run={"run_id": rep.duplicate_of or rep.run_id, "results_hash": rep.results_hash,
                                         "dataset_id": DATASET_ID, "content_hash": info.content_hash},
                                    m34=m34, cost=model.describe())
    pack_path = Path(args.pack_path)
    pack_text = json.dumps(pack, sort_keys=True, indent=None, separators=(",", ":"))
    if pack_path.exists():
        existing = json.loads(pack_path.read_text(encoding="utf-8"))
        if existing.get("content_hash") != pack["content_hash"]:
            alt = pack_path.with_name(f"{pack_path.stem}_{pack['content_hash'][:12]}.json")
            alt.write_text(pack_text, encoding="utf-8")
            _log(f"STOP: an evidence pack with different content already exists; new pack written to {alt.name} "
                 "for review (the active pack was not replaced)")
            return 6
    else:
        pack_path.parent.mkdir(parents=True, exist_ok=True)
        pack_path.write_text(pack_text, encoding="utf-8")
    loaded = load_pack(pack_path)
    _log(f"evidence pack {pack_path.name}: hash {loaded.content_hash[:16]} verified")

    ctx = Context(discovery_end=periods.discovery_end)
    ctx.cache["abnormal_dates"] = abnormal
    t1 = time.time()
    rp = replay(frame, ctx, pack_path, args.replay_sessions)
    _log(f"replay: {rp['sessions']} sessions, events live {rp['live_events']} / research {rp['research_events']}, "
         f"mismatching sessions {rp['event_mismatch_sessions']}, condition mismatches {rp['condition_mismatches']}, "
         f"forecast max diff {rp['forecast_max_abs_diff']:.2e} ({time.time() - t1:.1f}s)")

    after = {k: _counts_ro(p) for k, p in stores.items()}
    meta = {"generated_at": _now(), "dataset_id": DATASET_ID, "file_sha256": sha, "sha_verified": sha_ok,
            "content_hash": info.content_hash, "quality_report_hash": qa.report.report_hash, "repro_hash": repro_hash,
            "repro_match": repro_match, "cost": model.describe(), "m35_db": str(m35_db), "gate_mode": gate.mode,
            "stores_before": before, "stores_after": after, "stores_unchanged": before == after,
            "pack_path": str(pack_path.relative_to(REPO)) if pack_path.is_relative_to(REPO) else str(pack_path),
            "pack_hash": pack["content_hash"], "m34_coefficients_identical": ident, "replay": rp,
            "versions": {"engine": DISCOVERY_ENGINE_VERSION, "program": M35_PROGRAM_VERSION,
                         "breakouts": BO.BREAKOUTS_VERSION, "core": K.CORE_VERSION, "volatility": Vm.VOL_VERSION},
            "abnormal_sessions": list(abnormal), "m34_run": m34["run_id"], "m34_results_hash": m34["results_hash"]}
    reports.mkdir(parents=True, exist_ok=True)
    payload = {"meta": meta, "run_id": rep.run_id, "published": rep.published, "duplicate_of": rep.duplicate_of,
               "config_fingerprint": rep.config_fingerprint, "registry_fingerprint": rep.registry_fingerprint,
               "results_hash": rep.results_hash, "m": rep.m, "adjusted_alpha": rep.adjusted_alpha,
               "periods": rep.periods, "status_counts": rep.status_counts, "frame": rep.frame, "results": rep.results,
               "screening": rep.screening, "descriptive": rep.descriptive, "registrations": regs}
    (reports / "m3_5_research_results.json").write_text(json.dumps(payload, indent=1, default=str), encoding="utf-8")
    docs = Path(args.docs_dir)
    write_report(rep, meta, docs / "M3_5_RESEARCH_REPORT.md")
    write_catalogue(rep, regs, docs / "M3_5_HYPOTHESIS_CATALOGUE.md")
    _log(f"prior stores unchanged: {meta['stores_unchanged']}; total {time.time() - t0:.1f}s")
    _log(f"done: {rep.status_counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
