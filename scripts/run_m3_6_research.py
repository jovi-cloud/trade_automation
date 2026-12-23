"""QORVEX M3.6 (final historical extension): early-session direction discovery and the dynamic bias engine.

Research only, on the registered genuine NIFTY 50 5-minute dataset (source CSV hashed, never modified). Opens
the M3.2-M3.5 stores read-only for before/after counts. Writes only: the separate M3.6 store
data/historical_intelligence/historical_m36_research.sqlite, the M3.6 report JSON, the opening-direction
evidence pack (never overwritten with different content; NOT ACTIVATED) and generated markdown under
docs/research/. No broker, PostgreSQL, engine, collector, risk-configuration or execution access.

Usage:
    .venv\\Scripts\\python.exe scripts\\run_m3_6_research.py              # full run (idempotent)
    .venv\\Scripts\\python.exe scripts\\run_m3_6_research.py --no-repro   # skip the verification re-run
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
from src.historical_intelligence.discovery import opening as M  # noqa: E402
from src.historical_intelligence.discovery.engine import DISCOVERY_ENGINE_VERSION, DiscoveryEngine  # noqa: E402
from src.historical_intelligence.discovery.evaluation import DiscoveryValidationConfig, Periods  # noqa: E402
from src.historical_intelligence.discovery.frame import MarketFrame  # noqa: E402
from src.historical_intelligence.discovery.hypotheses import DOMAINS  # noqa: E402
from src.historical_intelligence.discovery.library import Context  # noqa: E402
from src.historical_intelligence.discovery.store import DiscoveryStore  # noqa: E402
from src.historical_intelligence.permissions import HISTORICAL_CSV_SOURCE_ID, evaluate_permission  # noqa: E402
from src.historical_intelligence.service import DEFAULT_DB_PATH, HistoricalIntelligenceService  # noqa: E402
from src.live_intelligence import opening_direction as OD  # noqa: E402

CSV_PATH = REPO / "research" / "candidate_datasets" / "NIFTY 50_5minute.csv"
DATASET_ID = "NIFTY50_5M_HISTORICAL_CSV:v0001"
EXPECTED = {"file_sha256": "48c3a7b0044fa1158696d7efdc7b6762d4ffb1f562244226fa71819facc67362",
            "content_hash": "2d7f55fc42630414b5dda3c6ab19d4be274696123ee40328cf2146a3a355325f",
            "clean_candles": 203175, "sessions": 2709}
ORDER_VALUE_INR = 10_000.0
ORDER_BASIS = ("M3.6 reuses the owner-approved research order value INR 10,000 (slippage 0.1% per side; "
               "transaction cost max(INR 20, 0.01%) per order). M3.6 measures direction, not trades; costs are "
               "recorded for provenance only")
M36_DOMAINS = {k: v for k, v in DOMAINS.items() if k in "RS"}
TRUNCATION_SESSIONS = 40
HISTORY_SESSIONS = 14
POLICIES = ("G", "H", "HC", "I")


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


def _model_rows(d, period, names) -> list[str]:
    rows = []
    for m in names:
        for hn in M.HZ_NAMES:
            x = d["models"][m][hn][period]
            rows.append([m, hn, _f(x["sessions"]), _p(x["coverage"]), _p(x.get("accuracy")), _ci(x.get("accuracy_ci95")),
                         _p(x.get("strong_accuracy")), _p(x.get("false_commitment_rate")),
                         _f(x.get("hit_excess_mean"), 3), _f(x.get("captured_adj_per_session_u"), 3),
                         _f(x.get("median_decision_bar"), 1), _f(x.get("median_remaining_mfe_u"), 2),
                         _f(x.get("median_remaining_mae_u"), 2), _p(x.get("credited_from_open_accuracy")),
                         _f(x.get("reversals")), _p(x.get("reversal_accuracy")),
                         _p(x.get("final_state_accuracy_survivorship_biased")), _p(x.get("balanced_accuracy"))])
    return _table(["Model", "Horizon", "Sessions", "Coverage", "Lock accuracy", "95% CI", "Strong acc.",
                   "False commit", "Hit excess", "Captured/session (u)", "Median decision bar", "Remaining MFE (u)",
                   "Remaining MAE (u)", "Credited-from-open acc. (NOT the score)", "Reversals", "Reversal acc.",
                   "Final-state acc. (survivorship-biased, NOT the score)", "Balanced acc. (3-class)"], rows)


# ---------------------------------------------------------------------- report


def write_report(rep, meta, path: Path) -> None:
    d = rep.descriptive
    res = rep.results
    meth = d["methodology"]
    sel = d["selection"]
    names = list(d["models"].keys())
    L = ["# QORVEX M3.6 research report: early-session direction discovery and the dynamic bias engine", "",
         "Research only (final historical extension; research frozen after this run). Historical frequencies below "
         "are descriptive out-of-sample measurements, not probabilities and not trading signals. The model is NOT "
         "activated; real execution and order mutation remain disabled.", "",
         "## 1. Run and provenance", "",
         f"- Run `{rep.run_id}` (published {rep.published}, duplicate of {rep.duplicate_of}); results hash "
         f"`{rep.results_hash}`; independent re-run hash `{meta['repro_hash']}` (match {meta['repro_match']}).",
         f"- Config fingerprint `{rep.config_fingerprint}`; registry fingerprint `{rep.registry_fingerprint}`; m = "
         f"{rep.m}; Bonferroni alpha/m = {_f(rep.adjusted_alpha, 6)}.",
         f"- Dataset `{DATASET_ID}`; file SHA-256 `{meta['file_sha256']}` (verified {meta['sha_verified']}); content "
         f"hash `{meta['content_hash']}`; {EXPECTED['clean_candles']:,} candles; {EXPECTED['sessions']:,} sessions.",
         "- Periods: " + "; ".join(f"{k} {v['first_session']}..{v['last_session']} ({v['sessions']} sessions)"
                                   for k, v in rep.periods.items() if isinstance(v, dict) and "sessions" in v),
         f"- Evidence pack `{meta['pack_path']}` (NOT ACTIVATED); content hash `{meta['pack_hash']}`; recommended "
         f"policy: {meta['recommended'] or 'none (no policy met the recommendation rule)'}.",
         f"- Versions: {json.dumps(meta['versions'])}.",
         f"- Status counts: {rep.status_counts}.", "",
         "## 2. Methodology", "",
         f"- Unit u: {meth['base']['unit']}. Eligible sessions {meth['base']['eligible']:,} of "
         f"{meth['base']['sessions']:,} ({json.dumps(meth['base']['eligibility_reasons'])}).",
         "- Horizons: " + "; ".join(f"{k} = close of bar {v['bar']} ({v['close_time']})"
                                    for k, v in meth["horizons"].items()) + ". Bar b closes at 09:20 + 5b minutes.",
         "- Every outcome is measured from the model's decision close (the lock bar close; the session open only for "
         "the constant baselines) to the horizon close; movement before the decision is never credited. "
         "Drift-adjusted moves subtract the discovery mean per-bar move; hit excess subtracts the discovery "
         "frequency of the same direction from the same bar.",
         f"- Selection objective (discovery sessions only): {meth['selection_objective']}",
         "- Outcome definitions:", ""]
    L += [f"  - **{k}**: {v}" for k, v in meth["outcome_definitions"].items()] + [""]
    L += ["- Models:", ""] + [f"  - **{k}**: {v}" for k, v in meth["models"].items()] + [""]
    L += ["- Selected (frozen on discovery) parameters:", "", "```json",
          json.dumps(sel, indent=1), "```", ""]
    L += ["## 3. Day-type labels measured from the open", ""]
    rows = []
    for hn, by in d["labels_from_open"].items():
        for pn, x in by.items():
            rows.append([hn, pn, _f(x["n"])] + [_p(x[lab]) for lab in M.LABELS] + [_p(x["reversal_up_share"])])
    L += _table(["Horizon", "Period", "n"] + list(M.LABELS) + ["Reversal (up-ending) share"], rows) + [""]
    L += ["Label sensitivity (holdout strong accuracy of selected models, by outcome-parameter variant):", ""]
    rows = []
    for key, x in d["label_sensitivity"].items():
        for m, by in x["strong_accuracy_holdout"].items():
            rows.append([key, m] + [_p(by[hn]) for hn in M.HZ_NAMES])
    L += _table(["Variant", "Model"] + list(M.HZ_NAMES), rows) + [""]
    for num, pn in ((4, "HOLDOUT"), (5, "CONFIRMATION"), (6, "DISCOVERY")):
        L += [f"## {num}. Model comparison ({pn})", ""] + _model_rows(d, pn, names) + [""]
    L += ["## 7. Hypothesis results", ""]
    for dk, dn in M36_DOMAINS.items():
        L += [f"### Domain {dk}: {dn}", ""]
        for st in ("VALIDATED", "PROMISING", "EXPLORATORY", "DISCOVERED", "INSUFFICIENT_DATA", "REJECTED"):
            part = _hyp_table(res, lambda r, st=st, dk=dk: r["domain"] == dk and r["status"] == st)
            if part != ["(none)"]:
                L += [f"#### {st}", ""] + part + [""]
    L += ["## 8. First-candle analysis (move measured from the 09:20 close)", "",
          f"Body-size tercile cuts (discovery, u): {d['first_candle']['body_size_cuts_u']}; base day labels "
          f"(open to close): {json.dumps(d['first_candle']['base_day_label'])}.", ""]
    rows = []
    for r in d["first_candle"]["cells"]:
        for pn in ("DISCOVERY", "HOLDOUT"):
            c = r[pn]
            rows.append([r["first_candle"], f"{r['split']}={r['value']}", pn, _f(c["n"])]
                        + [f"{_p(c[hn]['same_direction_share'])} / {_f(c[hn]['mean_adj_u'], 3)}" for hn in M.HZ_NAMES]
                        + [_p(c["day_label_same_direction_share"]), _p(c["day_label_opposite_share"])])
    L += _table(["First candle", "Split", "Period", "n", "NOON same-dir / adj u", "13:00 same-dir / adj u",
                 "CLOSE same-dir / adj u", "Day label same dir", "Day label opposite"], rows) + [""]
    L += ["## 9. First + second candle combinations (move measured from the 09:25 close)", ""]
    rows = []
    for r in d["combinations"]:
        for pn in ("DISCOVERY", "HOLDOUT"):
            c = r[pn]
            if not c["n"]:
                continue
            rows.append([r["first_candle"], r["second_candle"], r["gap"], pn, _f(c["n"]),
                         f"{_p(c['NOON']['continuation_share'])} / {_f(c['NOON']['mean_adj_u'], 3)}",
                         f"{_p(c['CLOSE']['continuation_share'])} / {_f(c['CLOSE']['mean_adj_u'], 3)}"])
    L += _table(["First", "Second", "Gap", "Period", "n", "NOON continuation / adj u", "CLOSE continuation / adj u"],
                rows) + [""]
    L += ["## 10. Opening context (model D, 15-minute direction; committed sessions)", ""]
    rows = []
    for name, by in d["context"].items():
        for pn, x in by.items():
            for hn, cell in x.items():
                rows.append([name, pn, hn] + [f"{_f(cell[k]['n'])}: {_p(cell[k]['accuracy'])} ({_ci(cell[k]['ci95'])})"
                                              for k in ("context", "no_context")])
    L += _table(["Context", "Period", "Horizon", "With context: n acc (CI)", "Without: n acc (CI)"], rows) + [""]
    L += ["## 11. Lock times (actual lock bar; outcome from the lock close)", ""]
    for m, by in d["lock_times"].items():
        for pn, x in by.items():
            L += [f"### Model {m}, {pn}", "", f"Lock histogram: {json.dumps(x['lock_histogram'])}; median first "
                  f"provisional bar {x['first_provisional_median_bar']}; median confirmation bar "
                  f"{x['confirm_median_bar']}.", ""]
            rows = []
            for hn, bk in x["by_horizon"].items():
                for lab, c in bk.items():
                    rows.append([hn, lab, _f(c["n"]), _p(c["accuracy"]), _ci(c["ci95"]), _f(c["mean_adj_u"], 3),
                                 _f(c["median_remaining_mfe_u"], 2), _f(c["median_remaining_mae_u"], 2)])
            L += _table(["Horizon", "Lock time", "n", "Accuracy", "95% CI", "Mean adj move (u)", "Remaining MFE (u)",
                         "Remaining MAE (u)"], rows) + [""]
    L += ["## 12. Earliness curve (best discovery policy per lock deadline)", ""]
    rows = []
    for r in d["earliness"]:
        pol = r["policy"]
        for hn in M.HZ_NAMES:
            for pn in ("DISCOVERY", "CONFIRMATION", "HOLDOUT"):
                x = r[hn][pn]
                rows.append([pol["lock_deadline_bar"], OD.bar_close_time(pol["lock_deadline_bar"]), hn, pn,
                             _p(x.get("coverage")), _p(x.get("accuracy")), _ci(x.get("accuracy_ci95")),
                             _f(x.get("captured_adj_per_session_u"), 3), _f(x.get("median_decision_bar"), 1)])
    L += _table(["Deadline bar", "Deadline time", "Horizon", "Period", "Coverage", "Accuracy", "95% CI",
                 "Captured/session (u)", "Median decision bar"], rows) + [""]
    L += ["## 13. One-reversal policies", ""]
    rows = []
    for m, by in d["reversal"].items():
        for pn, x in by.items():
            for hn in M.HZ_NAMES:
                c = x[hn]
                rows.append([m, pn, hn, _f(x["locks"]), _f(c["reversals"]), _p(c["reversal_rate"]),
                             _p(c["false_reversal_rate"]), _f(c["median_reversal_bar"], 1),
                             _f(c["benefit_per_reversal_u"], 3), _p(c["share_reversals_improving"]),
                             _f(c["damage_when_wrong_u"], 3), _f(c["benefit_per_session_u"], 4)])
    L += _table(["Model", "Period", "Horizon", "Locks", "Reversals", "Rate", "False reversal", "Median bar",
                 "Benefit/reversal vs G (u)", "Share improving", "Damage when wrong (u)", "Benefit/session (u)"],
                rows) + [""]
    L += ["## 14. Robustness", "", "### By unit regime (all eligible sessions)", ""]
    rows = []
    for m, by in d["robustness"]["by_unit_regime"].items():
        for r, x in by.items():
            for hn, c in x.items():
                rows.append([m, r, hn, _f(c["sessions"]), _p(c["coverage"]), _p(c.get("accuracy")),
                             _ci(c.get("accuracy_ci95")), _f(c["captured_adj_per_session_u"], 3)])
    L += _table(["Model", "Regime", "Horizon", "Sessions", "Coverage", "Accuracy", "95% CI", "Captured/session (u)"],
                rows) + ["", "### By year (CLOSE horizon)", ""]
    rows = []
    for m, by in d["robustness"]["by_year"].items():
        rows.append([m] + [f"{y}: {_p(x['CLOSE'].get('accuracy'))} / {_f(x['CLOSE']['captured_adj_per_session_u'], 3)}"
                           for y, x in by.items()])
    L += [f"- {r[0]}: " + "; ".join(r[1:]) for r in rows] + [""]
    L += ["## 15. Replay, parity and look-ahead checks", ""]
    rp = meta["replay"]
    L += [f"- Live core (`{OD.OPENING_DIRECTION_VERSION}`) vs vectorised research runner, all eligible holdout "
          f"sessions: {json.dumps(rp['parity'])}.",
          f"- Unit recomputed from {HISTORY_SESSIONS} sessions of prior bars only: max |u_history - u_research| = "
          f"{rp['unit_max_abs_diff']:.3e}; decision mismatches with the history unit: "
          f"{json.dumps(rp['history_unit_mismatches'])}.",
          f"- Truncation (no look-ahead) check on {rp['truncation_sessions']} holdout sessions x 75 bars x "
          f"{len(POLICIES)} policies: violations {rp['truncation_violations']}.", ""]
    L += ["## 16. Limitations", ""] + [f"- {x}" for x in M.M36_LIMITATIONS] + [""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L), encoding="utf-8")


def write_catalogue(rep, regs, path: Path) -> None:
    res = {r["hypothesis_id"]: r for r in rep.results}
    L = ["# QORVEX M3.6 hypothesis catalogue", "",
         f"Run `{rep.run_id}`; m = {rep.m}; Bonferroni alpha/m = {_f(rep.adjusted_alpha, 6)}. Every hypothesis was "
         "registered (definition + fingerprint) before any confirmation or holdout evaluation; model parameters "
         "were frozen on discovery sessions before registration.", ""]
    for dk, dn in M36_DOMAINS.items():
        L += [f"## Domain {dk}: {dn}", ""]
        for s in sorted((x for x in regs if x["domain"] == dk), key=lambda x: x["hypothesis_id"]):
            r = res[s["hypothesis_id"]]
            b = (r.get("raw") or {}).get("blocks") or {}
            L += [f"### {s['hypothesis_id']} — {s['title']}", "",
                  f"- **Status**: {r['status']} ({'; '.join(r['reasons'])[:600]})",
                  f"- **Statement**: {s['statement']}", f"- **Null hypothesis**: {s['null_hypothesis']}",
                  f"- **Measurement**: {s['measurement']}",
                  f"- **Parameters**: `{json.dumps(s['params'], sort_keys=True)[:900]}`; sensitivity: "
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


# ---------------------------------------------------------------------- recommendation and replay


def _statuses(results, builder_pred) -> dict[str, str]:
    return {r["hypothesis_id"]: r["status"] for r in results if builder_pred(r)}


def recommend(results: list[dict], regs: list[dict]) -> tuple[str | None, dict]:
    """Rule fixed before the run: a policy is recommended only if its CAPTURE and HIT_EXCESS hypotheses are
    VALIDATED at every horizon; a reversal / regime variant replaces G only if its comparison against its base is
    VALIDATED at one or more horizons and REJECTED at none."""
    st = {r["hypothesis_id"]: r["status"] for r in results}
    by = {}
    for s in regs:
        p = s.get("params") or {}
        if s["builder"] == "m36_model" and p.get("model") in POLICIES:
            by.setdefault(p["model"], {"own": [], "cmp": []})["own"].append(st[s["hypothesis_id"]])
        if s["builder"] == "m36_compare" and p.get("a_name") in ("H", "HC", "I"):
            by.setdefault(p["a_name"], {"own": [], "cmp": []})["cmp"].append(st[s["hypothesis_id"]])
    ok = {m: bool(x["own"]) and all(v == "VALIDATED" for v in x["own"]) for m, x in by.items()}
    beats = {m: "VALIDATED" in x["cmp"] and "REJECTED" not in x["cmp"] for m, x in by.items() if m != "G"}
    detail = {"own_all_validated": ok, "beats_base": beats, "statuses": by}
    for m in ("HC", "H", "I"):
        if ok.get(m) and beats.get(m):
            return m, detail
    return ("G" if ok.get("G") else None), detail


def _key(r: OD.BiasResult) -> tuple:
    return (r.lock_bar if r.lock_bar is not None else -9, r.lock_direction,
            r.reversal_bar if r.reversal_bar is not None else -9, r.initial_direction,
            r.confirm_bar if r.confirm_bar is not None else -9)


def _vkey(d: M.Decision, s: int) -> tuple:
    return (int(d.tau[s]) if d.dir[s] != 0 else -9, int(d.dir[s]), int(d.rev_tau[s]), int(d.init_dir[s]),
            int(d.confirm[s]))


def replay(frame: MarketFrame, ctx: Context, periods: Periods, selection: dict) -> dict:
    B = M.base(frame, ctx)
    hold = [s for s in range(frame.S) if periods.code(np.array([s]))[0] == 2 and B.elig[s]]
    out = {"holdout_sessions": len(hold), "parity": {}, "history_unit_mismatches": {}, "unit_max_abs_diff": 0.0,
           "truncation_sessions": 0, "truncation_violations": 0}
    pols = {m: OD.BiasPolicy.from_dict(selection[m]) for m in POLICIES}
    vec = {m: M.run_policy(B, p) for m, p in pols.items()}
    hist_ctx = {}
    for s in hold:
        a = max(0, s - HISTORY_SESSIONS)
        hc = OD.context_from_history(frame.h[a:s].ravel(), frame.l[a:s].ravel(), frame.c[a:s].ravel(),
                                     regime_cuts=B.regime_cuts)
        hist_ctx[s] = hc
        out["unit_max_abs_diff"] = max(out["unit_max_abs_diff"], abs(hc.unit - float(B.u[s])))
    for m, pol in pols.items():
        mism = hmism = 0
        for s in hold:
            rg = OD.REGIMES[B.regime[s]] if B.regime[s] >= 0 else None
            r = OD.evaluate_session(frame.o[s], frame.h[s], frame.l[s], frame.c[s],
                                    OD.SessionContext(unit=float(B.u[s]), regime=rg), pol)
            mism += int(_key(r) != _vkey(vec[m], s))
            rh = OD.evaluate_session(frame.o[s], frame.h[s], frame.l[s], frame.c[s], hist_ctx[s], pol)
            hmism += int(_key(rh) != _key(r))
        out["parity"][m] = {"sessions": len(hold), "mismatches": mism}
        out["history_unit_mismatches"][m] = hmism
    sub = hold[:: max(1, len(hold) // TRUNCATION_SESSIONS)][:TRUNCATION_SESSIONS]
    out["truncation_sessions"] = len(sub)
    for s in sub:
        cx = hist_ctx[s]
        for pol in pols.values():
            full = OD.evaluate_session(frame.o[s], frame.h[s], frame.l[s], frame.c[s], cx, pol)
            for b, snap in enumerate(OD.replay_session(frame.o[s], frame.h[s], frame.l[s], frame.c[s], cx, pol)):
                prefix = [t for t in full.transitions if t["bar"] <= b]
                exp_lock = full.lock_bar if full.lock_bar is not None and full.lock_bar <= b else None
                if snap.transitions != prefix or snap.lock_bar != exp_lock or snap.bars_seen != b + 1:
                    out["truncation_violations"] += 1
    return out


# ---------------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab-db", default=str(DEFAULT_DB_PATH))
    ap.add_argument("--m36-db", default=None)
    ap.add_argument("--reports-dir", default=str(REPO / "data" / "historical_intelligence" / "reports"))
    ap.add_argument("--docs-dir", default=str(REPO / "docs" / "research"))
    ap.add_argument("--pack-path", default=str(REPO / OD.OPENING_PACK_RELATIVE))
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
              "m35_research": lab_db.with_name("historical_m35_research.sqlite")}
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

    m36_db = Path(args.m36_db) if args.m36_db else lab_db.with_name("historical_m36_research.sqlite")
    store = DiscoveryStore(m36_db)
    dataset = {"dataset_id": DATASET_ID, "partition": info.partition, "file_sha256": info.file_sha256,
               "content_hash": info.content_hash, "quality_report_hash": qa.report.report_hash,
               "source_id": info.source_id, "permission_status": perm.status}
    extra = {"cost_model": model.describe(), "extension": "M3.6 final historical research extension"}
    t1 = time.time()
    prog = M.M36Program(abnormal_dates=abnormal)
    rep = DiscoveryEngine(store).run(frame, dataset=dataset, cost_model=model, publish=True, program=prog,
                                     extra_artifacts=extra, progress=lambda m: _log(m))
    _log(f"run {rep.run_id}: published={rep.published} duplicate_of={rep.duplicate_of} m={rep.m} "
         f"status={rep.status_counts} ({time.time() - t1:.1f}s)")
    repro_hash = repro_match = None
    if not args.no_repro:
        t1 = time.time()
        again = DiscoveryEngine(None).run(frame, dataset=dataset, cost_model=model, publish=False,
                                          program=M.M36Program(abnormal_dates=abnormal))
        repro_hash, repro_match = again.results_hash, again.results_hash == rep.results_hash
        _log(f"reproducibility re-run: match={repro_match} ({time.time() - t1:.1f}s)")

    regs = store.registrations(rep.duplicate_of or rep.run_id)
    recommended, rec_detail = recommend(rep.results, regs)
    pack = M.build_opening_pack(descriptive=rep.descriptive, results=rep.results,
                                run={"run_id": rep.duplicate_of or rep.run_id, "results_hash": rep.results_hash,
                                     "dataset_id": DATASET_ID, "content_hash": info.content_hash},
                                recommended=recommended)
    pack_path = Path(args.pack_path)
    pack_text = json.dumps(pack, sort_keys=True, indent=None, separators=(",", ":"))
    if pack_path.exists():
        existing = json.loads(pack_path.read_text(encoding="utf-8"))
        if existing.get("content_hash") != pack["content_hash"]:
            alt = pack_path.with_name(f"{pack_path.stem}_{pack['content_hash'][:12]}.json")
            alt.write_text(pack_text, encoding="utf-8")
            _log(f"STOP: an opening-direction pack with different content already exists; new pack written to "
                 f"{alt.name} for review (the existing pack was not replaced)")
            return 6
    else:
        pack_path.parent.mkdir(parents=True, exist_ok=True)
        pack_path.write_text(pack_text, encoding="utf-8")
    loaded = OD.load_opening_pack(pack_path)
    _log(f"opening pack {pack_path.name}: hash {loaded['content_hash'][:16]} verified; recommended={recommended}")

    ctx = Context(discovery_end=periods.discovery_end)
    ctx.cache["abnormal_dates"] = abnormal
    t1 = time.time()
    rp = replay(frame, ctx, periods, prog.selection)
    _log(f"replay: parity {rp['parity']}, history-unit mismatches {rp['history_unit_mismatches']}, unit diff "
         f"{rp['unit_max_abs_diff']:.2e}, truncation violations {rp['truncation_violations']} "
         f"({time.time() - t1:.1f}s)")

    after = {k: _counts_ro(p) for k, p in stores.items()}
    meta = {"generated_at": _now(), "dataset_id": DATASET_ID, "file_sha256": sha, "sha_verified": sha_ok,
            "content_hash": info.content_hash, "quality_report_hash": qa.report.report_hash, "repro_hash": repro_hash,
            "repro_match": repro_match, "m36_db": str(m36_db), "gate_mode": gate.mode,
            "stores_before": before, "stores_after": after, "stores_unchanged": before == after,
            "pack_path": str(pack_path.relative_to(REPO)) if pack_path.is_relative_to(REPO) else str(pack_path),
            "pack_hash": pack["content_hash"], "recommended": recommended, "recommendation_detail": rec_detail,
            "replay": rp,
            "versions": {"engine": DISCOVERY_ENGINE_VERSION, "program": M.M36_PROGRAM_VERSION,
                         "outcome": M.OUTCOME_VERSION, "core": OD.OPENING_DIRECTION_VERSION},
            "abnormal_sessions": list(abnormal)}
    reports = Path(args.reports_dir)
    reports.mkdir(parents=True, exist_ok=True)
    payload = {"meta": meta, "run_id": rep.run_id, "published": rep.published, "duplicate_of": rep.duplicate_of,
               "config_fingerprint": rep.config_fingerprint, "registry_fingerprint": rep.registry_fingerprint,
               "results_hash": rep.results_hash, "m": rep.m, "adjusted_alpha": rep.adjusted_alpha,
               "periods": rep.periods, "status_counts": rep.status_counts, "frame": rep.frame, "results": rep.results,
               "descriptive": rep.descriptive, "selection_log_top": prog.selection["log"].get("g_top"),
               "registrations": regs}
    (reports / "m3_6_research_results.json").write_text(json.dumps(payload, indent=1, default=str), encoding="utf-8")
    docs = Path(args.docs_dir)
    write_report(rep, meta, docs / "M3_6_OPENING_DIRECTION_REPORT.md")
    write_catalogue(rep, regs, docs / "M3_6_HYPOTHESIS_CATALOGUE.md")
    _log(f"prior stores unchanged: {meta['stores_unchanged']}; total {time.time() - t0:.1f}s")
    _log(f"done: {rep.status_counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
