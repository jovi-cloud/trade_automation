"""QORVEX M3.7: continuous price-action intelligence and market storytelling (research only, NOT ACTIVATED).

Runs on the registered genuine NIFTY 50 5-minute dataset (source CSV hashed, never modified). Opens the M3.2-M3.6
stores read-only for before/after counts. Writes only: the separate M3.7 store
data/historical_intelligence/historical_m37_research.sqlite, the M3.7 report JSON, the price-action evidence pack
(never overwritten with different content; NOT ACTIVATED) and generated markdown under docs/research/. No broker,
PostgreSQL, engine, collector, supervisor, risk-configuration or execution access.

Usage:
    .venv\\Scripts\\python.exe scripts\\run_m3_7_research.py              # full run (idempotent)
    .venv\\Scripts\\python.exe scripts\\run_m3_7_research.py --no-repro   # skip the verification re-run
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.desk_ops.historical_evidence import read_gate  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled  # noqa: E402
from src.historical_intelligence.cost_model import ApprovedCostModel  # noqa: E402
from src.historical_intelligence.discovery import opening as OP  # noqa: E402
from src.historical_intelligence.discovery import pressure as P  # noqa: E402
from src.historical_intelligence.discovery.engine import DISCOVERY_ENGINE_VERSION, DiscoveryEngine  # noqa: E402
from src.historical_intelligence.discovery.evaluation import DiscoveryValidationConfig, Periods  # noqa: E402
from src.historical_intelligence.discovery.frame import MarketFrame  # noqa: E402
from src.historical_intelligence.discovery.hypotheses import DOMAINS  # noqa: E402
from src.historical_intelligence.discovery.library import Context  # noqa: E402
from src.historical_intelligence.discovery.store import DiscoveryStore  # noqa: E402
from src.historical_intelligence.permissions import HISTORICAL_CSV_SOURCE_ID, evaluate_permission  # noqa: E402
from src.historical_intelligence.service import DEFAULT_DB_PATH, HistoricalIntelligenceService  # noqa: E402
from src.live_intelligence import price_action as PA  # noqa: E402

CSV_PATH = REPO / "research" / "candidate_datasets" / "NIFTY 50_5minute.csv"
DATASET_ID = "NIFTY50_5M_HISTORICAL_CSV:v0001"
EXPECTED = {"file_sha256": "48c3a7b0044fa1158696d7efdc7b6762d4ffb1f562244226fa71819facc67362",
            "content_hash": "2d7f55fc42630414b5dda3c6ab19d4be274696123ee40328cf2146a3a355325f",
            "clean_candles": 203175, "sessions": 2709}
ORDER_VALUE_INR = 10_000.0
ORDER_BASIS = ("M3.7 reuses the owner-approved research order value INR 10,000 (slippage 0.1% per side; "
               "transaction cost max(INR 20, 0.01%) per order). M3.7 measures price-action interpretation, not trades; "
               "costs are recorded for provenance only")
M37_DOMAINS = {k: v for k, v in DOMAINS.items() if k in "TU"}
TRUNCATION_SESSIONS = 40
TRUNCATION_BARS = (0, 5, 11, 23, 40, 60, 73)
HISTORY_SESSIONS = 14
SUPERSEDED = ("program.m37.v1 run D-4c7100c0e220 (results hash 8e0c84d5b3dedee5cba8e0759f7391b5e22be1472eaf74162ec3050c3f"
              "9ca4d0; pack qorvex_price_action_evidence_v1.json, hash 85510009bab0ef888bcb9c629f537747ae1dbea1fb300a6de39"
              "1f13eb276edb6): per-session mean weighting artefact; retained unmodified in the append-only store, not to "
              "be used")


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


def _f(v, nd=4):
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, (int, np.integer)):
        return f"{int(v):,}"
    if isinstance(v, float):
        if v != 0 and (abs(v) < 10 ** -nd or abs(v) >= 1e6):
            return f"{v:.3g}"
        return f"{v:.{nd}f}"
    return str(v)


def _p(x) -> str:
    return "-" if x is None else f"{x * 100:.1f}%"


def _ci(c) -> str:
    return "-" if not c else f"{c[0] * 100:.1f}-{c[1] * 100:.1f}%"


def _table(header, rows) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c).replace("|", "/") for c in r) + " |" for r in rows]
    return out


def _blk(r, period):
    return ((r.get("raw") or {}).get("blocks") or {}).get(period) or {}


HYP_HEAD = ["ID", "Hypothesis", "Status", "Disc. effect", "Conf. effect", "Holdout effect", "Holdout n", "Holdout p",
            "BH q"]


def _hyp_table(results, pred) -> list[str]:
    rows = []
    for r in sorted(results, key=lambda r: r["hypothesis_id"]):
        if not pred(r):
            continue
        h = _blk(r, "HOLDOUT")
        rows.append([r["hypothesis_id"], r["title"], r["status"], _f(_blk(r, "DISCOVERY").get("effect")),
                     _f(_blk(r, "CONFIRMATION").get("effect")), _f(h.get("effect")), _f(h.get("n")),
                     _f(h.get("p"), 3), _f(r.get("bh_q"), 3)])
    return _table(HYP_HEAD, rows) if rows else ["(none)"]


def _perf_rows(d, period) -> list[str]:
    rows = []
    for name, by in d["performance"].items():
        for hn in P.HZ_NAMES:
            x = by[hn][period]
            rows.append([name, hn, _p(x["coverage"]), _p(x["accuracy"]["value"]), _ci(x["accuracy"]["ci95"]),
                         _p(x["precision_up"]["value"]), _p(x["precision_down"]["value"]),
                         _p(x["balanced_accuracy_3class"]), _p(x["false_commitment_rate"]),
                         _f(x["edge_u_per_committed_bar"], 4),
                         "-" if not x["edge_u_ci95"] else f"{x['edge_u_ci95'][0]:.4f}..{x['edge_u_ci95'][1]:.4f}"])
    return _table(["Model", "Horizon", "Coverage", "Accuracy", "95% CI (session-clustered)", "Precision up",
                   "Precision down", "Balanced acc. (3-class)", "False commitment", "Edge u per committed bar",
                   "Edge 95% CI (session-clustered)"], rows)


# ---------------------------------------------------------------------- report


def write_report(rep, meta, path: Path) -> None:
    d = rep.descriptive
    res = rep.results
    meth = d["methodology"]
    cal = meth["calibration"]
    L = ["# QORVEX M3.7 research report: continuous price-action intelligence", "",
         "Research only. All buying / selling pressure is PRICE-ACTION-DERIVED from OHLC; it does not measure order "
         "flow or aggressive orders. Historical frequencies are descriptive measurements, not probabilities and not "
         "trading signals. The engine is NOT activated; real execution and order mutation remain disabled.", "",
         "## 1. Run and provenance", "",
         f"- Run `{rep.run_id}` (published {rep.published}, duplicate of {rep.duplicate_of}); results hash "
         f"`{rep.results_hash}`; independent re-run hash `{meta['repro_hash']}` (match {meta['repro_match']}).",
         f"- Config fingerprint `{rep.config_fingerprint}`; registry fingerprint `{rep.registry_fingerprint}`; m = "
         f"{rep.m}; Bonferroni alpha/m = {_f(rep.adjusted_alpha, 6)}.",
         f"- Dataset `{DATASET_ID}`; file SHA-256 `{meta['file_sha256']}` (verified {meta['sha_verified']}); content "
         f"hash `{meta['content_hash']}`; {EXPECTED['clean_candles']:,} candles; {EXPECTED['sessions']:,} sessions.",
         "- Periods: " + "; ".join(f"{k} {v['first_session']}..{v['last_session']} ({v['sessions']} sessions)"
                                   for k, v in rep.periods.items() if isinstance(v, dict) and "sessions" in v),
         f"- Evidence pack `{meta['pack_path']}` (NOT ACTIVATED); content hash `{meta['pack_hash']}`.",
         f"- Supersedes {SUPERSEDED}.",
         f"- Versions: {json.dumps(meta['versions'])}.",
         f"- Status counts: {rep.status_counts}.", "",
         "## 2. Methodology and calibration", "",
         f"- Unit u: {meth['base']['unit']}. Eligible sessions {meth['base']['eligible']:,} of "
         f"{meth['base']['sessions']:,} ({json.dumps(meth['base']['eligibility_reasons'])}).",
         "- Horizons: " + "; ".join(f"{k} = {v}" for k, v in meth["horizons"].items()) + ". Only bars with t + H <= 74 "
         "are scored (no overnight outcomes).",
         f"- Amplitude half-life {cal['half_life_bars']} bars; net entry threshold {cal['net_entry']:.4f}u "
         f"(discovery q{P.ENTRY_Q:.2f} of |BUY - SELL|), exit threshold {cal['net_exit']:.4f}u (q{P.EXIT_Q:.2f}); "
         f"conviction cuts {cal['conviction_cuts'][0]:.4f}u / {cal['conviction_cuts'][1]:.4f}u.",
         "- BUY amplitude discovery quantiles (u) p10/p25/p50/p75/p90/p95/p99: "
         + " / ".join(f"{cal['buy_grid'][q]:.3f}" for q in (10, 25, 50, 75, 90, 95, 99)),
         "- SELL amplitude discovery quantiles (u) p10/p25/p50/p75/p90/p95/p99: "
         + " / ".join(f"{cal['sell_grid'][q]:.3f}" for q in (10, 25, 50, 75, 90, 95, 99)),
         f"- 3-class flat band (|move| below the discovery lower tercile, u): {json.dumps(meth['flat_cut_abs_move_u'])}.",
         "- Baselines: " + "; ".join(f"**{k}** {v}" for k, v in meth["baselines"].items()) + ".", ""]
    ind = d["amplitude_calibration"]["independence"]
    L += ["## 3. Amplitude calibration (BUY and SELL measured independently)", "",
          f"- Discovery correlation of BUY vs SELL amplitude: {ind['corr_buy_sell_amplitude_discovery']}; share of bars "
          f"with both >= 80th percentile {_p(ind['share_both_high_80'])}; both < 50th percentile "
          f"{_p(ind['share_both_low_50'])}; BUY+SELL percentile sum ranges {ind['sum_of_percentiles_range']} (the two "
          "are not complementary).", ""]
    for side in ("BUY", "SELL"):
        rows = []
        for per, x in d["amplitude_calibration"][side].items():
            for bn, b in x["bands"].items():
                rows.append([per, bn, _f(b["bars"]), _p(b["share"]), _f(b["mean_oriented_fwd_30m_u"], 4),
                             _f(b["mean_up_excursion_30m_u"], 3), _f(b["mean_down_excursion_30m_u"], 3)])
            rows.append([per, "decile Spearman", "-", "-", _f(x["decile_spearman"], 3), "-", "-"])
        L += [f"### {side} amplitude bands", ""] + _table(
            ["Period", "Band", "Bars", "Share", f"Mean move over 30m in the {side} direction (u, drift-adj.)",
             "Mean up excursion 30m (u)", "Mean down excursion 30m (u)"], rows) + [""]
    for num, pn in ((4, "HOLDOUT"), (5, "CONFIRMATION"), (6, "DISCOVERY")):
        L += [f"## {num}. Engine vs baselines, bar level ({pn})", "",
              "Accuracy = share of committed bars whose raw move had the committed sign (zero moves excluded). Edge = "
              "direction x drift-adjusted move averaged over all committed bars (pooled), with a session-clustered "
              "interval. Bar-level figures overlap heavily and are descriptive; inference is in section 7.",
              ""] + _perf_rows(d, pn) + [""]
    L += ["## 7. Hypothesis results", ""]
    for dk, dn in M37_DOMAINS.items():
        L += [f"### Domain {dk}: {dn}", ""]
        for st in ("VALIDATED", "PROMISING", "EXPLORATORY", "DISCOVERED", "INSUFFICIENT_DATA", "REJECTED"):
            part = _hyp_table(res, lambda r, st=st, dk=dk: r["domain"] == dk and r["status"] == st)
            if part != ["(none)"]:
                L += [f"#### {st}", ""] + part + [""]
    L += ["## 8. Transitions, false changes and remaining excursion", ""]
    rows = []
    for per, x in d["transitions"].items():
        rows.append([per, _f(x["sessions"]), json.dumps(x["state_occupancy"]), _f(x["entries_per_session"], 2),
                     _f(x["transitions_per_session"], 2), _f(x["direction_flips_per_session"], 2),
                     _p(x["false_transition_rate_exit_within_3_bars"]), _f(x["mean_state_duration_bars"], 2)]
                    + [f"{_p(x[hn]['false_change_rate_adverse_move'])} / {_f(x[hn]['remaining_mfe_u'], 2)} / "
                       f"{_f(x[hn]['remaining_mae_u'], 2)}" for hn in P.HZ_NAMES])
    L += _table(["Period", "Sessions", "State occupancy", "Entries / session", "Transitions / session",
                 "Direction flips / session", "Entry exited within 3 bars", "Mean state duration (bars)"]
                + [f"{hn} adverse / MFE / MAE" for hn in P.HZ_NAMES], rows) + [""]
    L += ["## 9. Weakening before transitions", ""]
    rows = [[per, _f(x["directional_bars"]), _p(x["weakening_share"]), _p(x["p_transition_within_6_given_weakening"]),
             _p(x["p_transition_within_6_otherwise"])] for per, x in d["weakening"].items()]
    L += _table(["Period", "Directional bars", "Weakening share", "Transition within 6 bars | weakening",
                 "Transition within 6 bars | otherwise"], rows) + [""]
    L += ["## 10. Candle events (oriented mean drift-adjusted move per session, u)", ""]
    rows = []
    for nm, x in d["events"].items():
        for per, r in x["periods"].items():
            cells = []
            for hn in P.HZ_NAMES:
                c = r[hn]
                cells.append(_f(c.get("mean_oriented_u"), 4) if "mean_oriented_u" in c else
                             f"{_f(c['mean_abs_move_u_after'], 3)} vs {_f(c['mean_abs_move_u_otherwise'], 3)}")
            rows.append([nm, x["orientation"], per, _f(r["events"]), _f(r["per_session"], 2)] + cells)
    L += _table(["Event", "Orientation", "Period", "Events", "Per session"] + list(P.HZ_NAMES), rows) + [
        "", "INDECISION rows show mean |move| after indecision vs other bars (magnitude only).", ""]
    L += ["## 11. Components alone, combined and leave-one-out (30m, edge u per session)", ""]
    rows = []
    for nm, x in d["combinations_30m"].items():
        rows.append([nm] + [f"{_f(x[p]['alone_edge_u'], 4)} (cov {_p(x[p]['alone_coverage'])})"
                            + (f"; LOO {_f(x[p]['leave_one_out_edge_u'], 4)}" if "leave_one_out_edge_u" in x[p] else "")
                            for p in P.PERIODS3])
    L += _table(["Component", "DISCOVERY", "CONFIRMATION", "HOLDOUT"], rows) + [""]
    L += ["## 11b. Session-weighting artefact (why program.m37.v1 was superseded)", "",
          "v1 averaged direction x outcome over each session's commitments, then over sessions. The number of "
          "commitments depends on later bars of the same session, so that weighting manufactures effects on a pure "
          "random walk (synthetic proof in the tests). v2 tests the per-session SUM; pooled = per commitment.", ""]
    rows = []
    for nm, by in d["weighting_artefact"].items():
        for hn, x in by.items():
            for per in P.PERIODS3:
                c = x[per]
                rows.append([nm, hn, per, _f(c["v1_session_mean_of_means_u"], 4), _f(c["v2_mean_session_sum_u"], 4),
                             _f(c["pooled_per_commitment_u"], 4)])
    L += _table(["Series", "Horizon", "Period", "v1 mean of session means (biased)", "v2 mean session sum (u)",
                 "Pooled per commitment (u)"], rows) + [""]
    L += ["## 11b. Session-weighting artefact (why program.m37.v1 was superseded)", "",
          "v1 averaged direction x outcome over each session's commitments, then over sessions. The number of "
          "commitments depends on later bars of the same session, so that weighting manufactures effects on a pure "
          "random walk (synthetic proof in the tests). v2 tests the per-session SUM; pooled = per commitment.", ""]
    rows = []
    for nm, by in d["weighting_artefact"].items():
        for hn, x in by.items():
            for per in P.PERIODS3:
                c = x[per]
                rows.append([nm, hn, per, _f(c["v1_session_mean_of_means_u"], 4), _f(c["v2_mean_session_sum_u"], 4),
                             _f(c["pooled_per_commitment_u"], 4)])
    L += _table(["Series", "Horizon", "Period", "v1 mean of session means (biased)", "v2 mean session sum (u)",
                 "Pooled per commitment (u)"], rows) + [""]
    L += ["## 12. Lag between pressure change and price", "", d["lag"]["note"], ""]
    rows = []
    for per in P.PERIODS3:
        x = d["lag"][per]
        rows.append([per, "net change"] + [_f(v, 3) for v in x["net_change_vs_return_k_bars_later"]])
        rows.append([per, "net level"] + [_f(v, 3) for v in x["net_level_vs_return_k_bars_later"]])
    L += _table(["Period", "Series"] + [f"k={k}" for k in range(13)], rows) + [""]
    L += ["## 13. Conviction (bar-level accuracy / edge by conviction tercile)", ""]
    rows = []
    for hn, by in d["conviction"].items():
        for per, x in by.items():
            rows.append([hn, per] + [f"{_f(x[c]['bars'])}: {_p(x[c]['accuracy']['value'])} "
                                     f"({_ci(x[c]['accuracy']['ci95'])}) / {_f(x[c]['edge_u'], 4)}"
                                     for c in PA.CONVICTIONS])
    L += _table(["Horizon", "Period"] + [f"{c} bars: acc (CI) / edge" for c in PA.CONVICTIONS], rows) + [""]
    yr = d["years_regimes"]
    L += ["## 14. Years and volatility regimes (engine, 30m)", "",
          "- Years: " + "; ".join(f"{y}: acc {_p(x['accuracy'])} / edge {_f(x['edge_u'], 4)} / cov {_p(x['coverage'])}"
                                  for y, x in yr["years"].items()), ""]
    rows = [[per, rn, _f(c["sessions"]), _p(c["accuracy"]), _f(c["edge_u"], 4)]
            for per, x in yr["volatility_regimes"].items() for rn, c in x.items()]
    L += _table(["Period", "Regime", "Sessions", "Accuracy", "Edge u"], rows) + [""]
    L += ["## 15. Engine sensitivity (descriptive)", ""]
    rows = []
    for k, by in d["sensitivity_engine"].items():
        for hn in P.HZ_NAMES:
            rows.append([k, hn] + [f"{_p(by[hn][p]['coverage'])} / {_p(by[hn][p]['accuracy'])} / "
                                   f"{_f(by[hn][p]['edge_u_per_committed_bar'], 4)}" for p in P.PERIODS3])
    L += _table(["Variant", "Horizon", "DISC cov / acc / edge", "CONF cov / acc / edge", "HOLD cov / acc / edge"],
                rows) + [""]
    L += ["## 16. Example narratives (first, middle and last eligible holdout session; fixed rule)", ""]
    for ex in d["examples"]:
        L += [f"### {ex['session']}", ""]
        for s in ex["snapshots"]:
            L += [f"- **{s['time']}** {s['state']} ({s['conviction'] or '-'}); BUY {s['buy_amplitude_u']}u "
                  f"(p{s['buy_percentile']}), SELL {s['sell_amplitude_u']}u (p{s['sell_percentile']}). "
                  f"{s['narrative']} Invalidation: {s['invalidation']}."]
        L += [""]
    rp = meta["replay"]
    L += ["## 17. Replay, determinism and look-ahead checks", "",
          f"- Research arrays vs a fresh live-core replay of every eligible holdout session: {json.dumps(rp['parity'])}.",
          f"- Unit recomputed from {HISTORY_SESSIONS} prior sessions only: max |u_history - u_research| = "
          f"{rp['unit_max_abs_diff']:.3e}; state mismatches with the history unit: {rp['history_unit_mismatches']}.",
          f"- Future-perturbation check ({rp['truncation_sessions']} holdout sessions x {len(TRUNCATION_BARS)} cut "
          f"bars; every bar after the cut replaced): violations {rp['truncation_violations']}.",
          f"- Determinism (two independent engine passes): {rp['determinism']}.", ""]
    L += ["## 18. Limitations", ""] + [f"- {x}" for x in P.M37_LIMITATIONS] + [""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L), encoding="utf-8")


def write_catalogue(rep, regs, path: Path) -> None:
    res = {r["hypothesis_id"]: r for r in rep.results}
    L = ["# QORVEX M3.7 hypothesis catalogue", "",
         f"Run `{rep.run_id}`; m = {rep.m}; Bonferroni alpha/m = {_f(rep.adjusted_alpha, 6)}. Every hypothesis was "
         "registered (definition + fingerprint) before any confirmation or holdout evaluation; calibration was "
         "frozen on discovery amplitude distributions and no parameter was chosen by outcome performance.", ""]
    for dk, dn in M37_DOMAINS.items():
        L += [f"## Domain {dk}: {dn}", ""]
        for s in sorted((x for x in regs if x["domain"] == dk), key=lambda x: x["hypothesis_id"]):
            r = res[s["hypothesis_id"]]
            b = (r.get("raw") or {}).get("blocks") or {}
            L += [f"### {s['hypothesis_id']} — {s['title']}", "",
                  f"- **Status**: {r['status']} ({'; '.join(r['reasons'])[:600]})",
                  f"- **Statement**: {s['statement']}", f"- **Null hypothesis**: {s['null_hypothesis']}",
                  f"- **Motivation**: {s['motivation']}", f"- **Measurement**: {s['measurement']}",
                  f"- **Parameters**: `{json.dumps(s['params'], sort_keys=True)}`; sensitivity: "
                  f"`{json.dumps(s.get('sensitivity') or [])}`",
                  f"- **Tested direction**: {r.get('tested_direction')} (source {r.get('direction_source')})",
                  "- **Samples (discovery / confirmation / holdout)**: "
                  + " / ".join(_f((b.get(p) or {}).get("n")) for p in ("DISCOVERY", "CONFIRMATION", "HOLDOUT")),
                  "- **Effects (discovery / confirmation / holdout)**: "
                  + " / ".join(_f((b.get(p) or {}).get("effect")) for p in ("DISCOVERY", "CONFIRMATION", "HOLDOUT")),
                  f"- **Holdout p / BH q**: {_f((b.get('HOLDOUT') or {}).get('p'), 3)} / {_f(r.get('bh_q'), 3)}",
                  "- **Checks**: " + "; ".join(f"{c['name']} {'PASS' if c['passed'] else 'FAIL'}"
                                               for c in r.get("checks") or []),
                  f"- **Fingerprint**: `{r['fingerprint']}`", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L), encoding="utf-8")


# ---------------------------------------------------------------------- replay


def _state_key(st: PA.PressureState) -> tuple:
    return (st.bar, st.state, st.conviction, st.events, round(st.buy_amp, 12), round(st.sell_amp, 12))


def _pass_hash(ep: P.EnginePass) -> str:
    h = hashlib.sha256()
    for a in (ep.state, ep.code, ep.conv, ep.events, ep.buy_pct, ep.sell_pct, np.nan_to_num(ep.buy_amp, nan=-1.0),
              np.nan_to_num(ep.sell_amp, nan=-1.0)):
        h.update(np.ascontiguousarray(a).tobytes())
    return h.hexdigest()


def replay(frame: MarketFrame, ctx: Context, periods: Periods, abnormal) -> dict:
    B = OP.base(frame, ctx)
    ep = P.engine_pass(frame, ctx)
    hold = [s for s in range(frame.S) if periods.code(np.array([s]))[0] == 2 and B.elig[s]]
    out = {"holdout_sessions": len(hold), "parity": {}, "unit_max_abs_diff": 0.0, "history_unit_mismatches": 0,
           "truncation_sessions": 0, "truncation_violations": 0}
    sidx = {s: i for i, s in enumerate(PA.STATES)}
    mism = 0
    for s in hold:
        nar = PA.run_session(frame.o[s], frame.h[s], frame.l[s], frame.c[s], float(B.u[s]), ep.cal)
        codes = np.array([sidx[x.state] for x in nar.history])
        mism += int(len(codes) != PA.BARS_PER_SESSION or not np.array_equal(codes, ep.code[s]))
        a = max(0, s - HISTORY_SESSIONS)
        uh = PA.unit_from_history(frame.h[a:s].ravel(), frame.l[a:s].ravel(), frame.c[a:s].ravel())
        out["unit_max_abs_diff"] = max(out["unit_max_abs_diff"], abs(uh - float(B.u[s])))
        nh = PA.run_session(frame.o[s], frame.h[s], frame.l[s], frame.c[s], uh, ep.cal)
        out["history_unit_mismatches"] += int([x.state for x in nh.history] != [x.state for x in nar.history])
    out["parity"] = {"sessions": len(hold), "state_sequence_mismatches": mism}
    rng = np.random.default_rng(20261223)
    sub = hold[:: max(1, len(hold) // TRUNCATION_SESSIONS)][:TRUNCATION_SESSIONS]
    out["truncation_sessions"] = len(sub)
    for s in sub:
        o, h, l, c = (np.array(x[s], dtype=float) for x in (frame.o, frame.h, frame.l, frame.c))  # noqa: E741
        full = PA.run_session(o, h, l, c, float(B.u[s]), ep.cal)
        for cut in TRUNCATION_BARS:
            o2, h2, l2, c2 = o.copy(), h.copy(), l.copy(), c.copy()
            n = PA.BARS_PER_SESSION - cut - 1
            shift = rng.normal(0, 3 * float(B.u[s]), n).cumsum()
            c2[cut + 1:] = c[cut] + shift
            o2[cut + 1:] = np.concatenate([[c[cut]], c2[cut + 1:-1]])
            h2[cut + 1:] = np.maximum(o2[cut + 1:], c2[cut + 1:]) + abs(rng.normal(0, float(B.u[s]), n))
            l2[cut + 1:] = np.minimum(o2[cut + 1:], c2[cut + 1:]) - abs(rng.normal(0, float(B.u[s]), n))
            alt = PA.run_session(o2, h2, l2, c2, float(B.u[s]), ep.cal)
            pref = PA.PressureNarrator(float(B.u[s]), ep.cal)
            for b in range(cut + 1):
                pref.update(b, o[b], h[b], l[b], c[b])
            same = ([_state_key(x) for x in alt.history[: cut + 1]] == [_state_key(x) for x in full.history[: cut + 1]]
                    == [_state_key(x) for x in pref.history])
            if not same:
                out["truncation_violations"] += 1
    ctx2 = Context(discovery_end=periods.discovery_end)
    ctx2.cache["abnormal_dates"] = tuple(abnormal)
    h1, h2 = _pass_hash(ep), _pass_hash(P.engine_pass(frame, ctx2))
    out["determinism"] = {"pass_hash": h1, "independent_pass_hash": h2, "match": h1 == h2}
    return out


# ---------------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab-db", default=str(DEFAULT_DB_PATH))
    ap.add_argument("--m37-db", default=None)
    ap.add_argument("--reports-dir", default=str(REPO / "data" / "historical_intelligence" / "reports"))
    ap.add_argument("--docs-dir", default=str(REPO / "docs" / "research"))
    ap.add_argument("--pack-path", default=str(REPO / PA.PRICE_ACTION_PACK_RELATIVE))
    ap.add_argument("--no-repro", action="store_true")
    args = ap.parse_args()

    gate = read_gate()
    if gate.mode != "DISABLED" or REAL_EXECUTION_AVAILABLE or order_mutation_enabled():
        _log(f"ABORT: unexpected safety state gate={gate.mode} real={REAL_EXECUTION_AVAILABLE}")
        return 2
    t0 = time.time()
    lab_db = Path(args.lab_db)
    stores = {"m32_evidence": lab_db, "m33_discovery": lab_db.with_name("historical_discovery.sqlite"),
              "m34_research": lab_db.with_name("historical_m34_research.sqlite"),
              "m35_research": lab_db.with_name("historical_m35_research.sqlite"),
              "m36_research": lab_db.with_name("historical_m36_research.sqlite")}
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

    m37_db = Path(args.m37_db) if args.m37_db else lab_db.with_name("historical_m37_research.sqlite")
    store = DiscoveryStore(m37_db)
    dataset = {"dataset_id": DATASET_ID, "partition": info.partition, "file_sha256": info.file_sha256,
               "content_hash": info.content_hash, "quality_report_hash": qa.report.report_hash,
               "source_id": info.source_id, "permission_status": perm.status}
    extra = {"cost_model": model.describe(), "extension": "M3.7 continuous price-action intelligence (research only)"}
    t1 = time.time()
    prog = P.M37Program(abnormal_dates=abnormal)
    rep = DiscoveryEngine(store).run(frame, dataset=dataset, cost_model=model, publish=True, program=prog,
                                     extra_artifacts=extra, progress=lambda m: _log(m))
    _log(f"run {rep.run_id}: published={rep.published} duplicate_of={rep.duplicate_of} m={rep.m} "
         f"status={rep.status_counts} ({time.time() - t1:.1f}s)")
    repro_hash = repro_match = None
    if not args.no_repro:
        t1 = time.time()
        again = DiscoveryEngine(None).run(frame, dataset=dataset, cost_model=model, publish=False,
                                          program=P.M37Program(abnormal_dates=abnormal))
        repro_hash, repro_match = again.results_hash, again.results_hash == rep.results_hash
        _log(f"reproducibility re-run: match={repro_match} ({time.time() - t1:.1f}s)")

    regs = store.registrations(rep.duplicate_of or rep.run_id)
    pack = P.build_price_action_pack(descriptive=rep.descriptive, results=rep.results,
                                     run={"run_id": rep.duplicate_of or rep.run_id, "results_hash": rep.results_hash,
                                          "dataset_id": DATASET_ID, "content_hash": info.content_hash})
    pack_path = Path(args.pack_path)
    pack_text = json.dumps(pack, sort_keys=True, indent=None, separators=(",", ":"), default=str)
    if pack_path.exists():
        existing = json.loads(pack_path.read_text(encoding="utf-8"))
        if existing.get("content_hash") != pack["content_hash"]:
            alt = pack_path.with_name(f"{pack_path.stem}_{pack['content_hash'][:12]}.json")
            alt.write_text(pack_text, encoding="utf-8")
            _log(f"STOP: a price-action pack with different content already exists; new pack written to {alt.name} "
                 "for review (the existing pack was not replaced)")
            return 6
    else:
        pack_path.parent.mkdir(parents=True, exist_ok=True)
        pack_path.write_text(pack_text, encoding="utf-8")
    loaded = PA.load_price_action_pack(pack_path)
    _log(f"price-action pack {pack_path.name}: hash {loaded['content_hash'][:16]} verified (NOT ACTIVATED)")

    ctx = Context(discovery_end=periods.discovery_end)
    ctx.cache["abnormal_dates"] = abnormal
    t1 = time.time()
    rp = replay(frame, ctx, periods, abnormal)
    _log(f"replay: parity {rp['parity']}, history-unit mismatches {rp['history_unit_mismatches']}, unit diff "
         f"{rp['unit_max_abs_diff']:.2e}, truncation violations {rp['truncation_violations']}, determinism "
         f"{rp['determinism']['match']} ({time.time() - t1:.1f}s)")

    after = {k: _counts_ro(p) for k, p in stores.items()}
    meta = {"generated_at": _now(), "dataset_id": DATASET_ID, "file_sha256": sha, "sha_verified": sha_ok,
            "content_hash": info.content_hash, "quality_report_hash": qa.report.report_hash, "repro_hash": repro_hash,
            "repro_match": repro_match, "m37_db": str(m37_db), "gate_mode": gate.mode,
            "stores_before": before, "stores_after": after, "stores_unchanged": before == after,
            "pack_path": str(pack_path.relative_to(REPO)) if pack_path.is_relative_to(REPO) else str(pack_path),
            "pack_hash": pack["content_hash"], "replay": rp,
            "versions": {"engine": DISCOVERY_ENGINE_VERSION, "program": P.M37_PROGRAM_VERSION,
                         "core": PA.PRICE_ACTION_VERSION},
            "abnormal_sessions": list(abnormal)}
    reports = Path(args.reports_dir)
    reports.mkdir(parents=True, exist_ok=True)
    payload = {"meta": meta, "run_id": rep.run_id, "published": rep.published, "duplicate_of": rep.duplicate_of,
               "config_fingerprint": rep.config_fingerprint, "registry_fingerprint": rep.registry_fingerprint,
               "results_hash": rep.results_hash, "m": rep.m, "adjusted_alpha": rep.adjusted_alpha,
               "periods": rep.periods, "status_counts": rep.status_counts, "frame": rep.frame, "results": rep.results,
               "descriptive": rep.descriptive, "registrations": regs}
    (reports / "m3_7_research_results.json").write_text(json.dumps(payload, indent=1, default=str), encoding="utf-8")
    docs = Path(args.docs_dir)
    write_report(rep, meta, docs / "M3_7_PRICE_ACTION_REPORT.md")
    write_catalogue(rep, regs, docs / "M3_7_HYPOTHESIS_CATALOGUE.md")
    _log(f"prior stores unchanged: {meta['stores_unchanged']}; total {time.time() - t0:.1f}s")
    _log(f"done: {rep.status_counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
