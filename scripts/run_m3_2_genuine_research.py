"""QORVEX M3.2: genuine historical dataset ingestion, audit, evidence generation and reporting.

Research only. Writes only to the Historical Intelligence research stores
(data/historical_intelligence/historical_lab.sqlite and historical_evidence.sqlite, created on first
use), report files under data/historical_intelligence/reports/ and docs/research/. It never modifies
the source CSV, the owner risk configuration, the live evidence gate, PostgreSQL, the collector,
the engine or any broker state.

Usage:
    .venv\\Scripts\\python.exe scripts\\run_m3_2_genuine_research.py            # full run (idempotent)
    .venv\\Scripts\\python.exe scripts\\run_m3_2_genuine_research.py --no-repro # skip the verification re-run
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.desk_ops.historical_evidence import read_gate  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled  # noqa: E402
from src.historical_intelligence.connector import DatasetConnector, SourceRegistration  # noqa: E402
from src.historical_intelligence.cost_model import ApprovedCostModel, order_value_from_desk_config  # noqa: E402
from src.historical_intelligence.dataset_audit import audit_dataset  # noqa: E402
from src.historical_intelligence.definitions import ALL  # noqa: E402
from src.historical_intelligence.evidence_pipeline import EvidencePipeline, ResearchRunConfig  # noqa: E402
from src.historical_intelligence.evidence_store import EvidenceStore  # noqa: E402
from src.historical_intelligence.models import (  # noqa: E402
    PERM_AUTHORISED,
    REQUIRED_INGESTION_USES,
    PermissionRecord,
)
from src.historical_intelligence.outcomes import OutcomeConfig  # noqa: E402
from src.historical_intelligence.patterns import ENGINE_SETUP_PATTERN_ID, PATTERNS  # noqa: E402
from src.historical_intelligence.permissions import HISTORICAL_CSV_SOURCE_ID, evaluate_permission  # noqa: E402
from src.historical_intelligence.provider import HistoricalEvidenceProvider, SetupDescriptor  # noqa: E402
from src.historical_intelligence.service import DEFAULT_DB_PATH, HistoricalIntelligenceService  # noqa: E402

CSV_PATH = REPO / "research" / "candidate_datasets" / "NIFTY 50_5minute.csv"
DESK_CONFIG = REPO / "config" / "operator" / "desk_config.json"
DATASET_NAME = "NIFTY50_5M_HISTORICAL_CSV"
INSTRUMENT = "NIFTY 50"
OWNER_APPROVAL = ("Owner approval recorded 2026-12-21 (QORVEX M3.2 instruction): the owner explicitly approved "
                  "opening, reading, parsing, validating, hashing, quality analysis, historical replay, outcome "
                  "statistics and publication of genuine historical evidence from "
                  "research/candidate_datasets/NIFTY 50_5minute.csv")
FLOOR_NEUTRAL_ORDER_VALUE = 200_000.0


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _log(msg: str) -> None:
    print(f"[{_now()}] {msg}", flush=True)


def ensure_permission(lab: HistoricalIntelligenceService) -> dict:
    current = lab.store.latest_permission(HISTORICAL_CSV_SOURCE_ID)
    if evaluate_permission(current, HISTORICAL_CSV_SOURCE_ID).allowed:
        return {"action": "unchanged", "status": current.status, "evidence": current.evidence}
    lab.store.record_permission(PermissionRecord(HISTORICAL_CSV_SOURCE_ID, PERM_AUTHORISED, REQUIRED_INGESTION_USES,
                                                 OWNER_APPROVAL, lab.store.now_iso()))
    return {"action": "appended owner approval", "previous_status": getattr(current, "status", None),
            "status": PERM_AUTHORISED, "granted_uses": list(REQUIRED_INGESTION_USES)}


def _fmt(v, nd=4):
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def cell_row(rec, status) -> dict:
    s = rec.outcome_summary
    st = rec.statistical_summary
    net = s["net_forward_return_pct"] if isinstance(s["net_forward_return_pct"], dict) else {}
    return {
        "pattern_id": rec.pattern_id, "direction": rec.direction, "horizon": rec.horizon_bars,
        "regime": rec.regime_key, "tod": rec.tod_segment, "status": status, "evidence_id": rec.evidence_id,
        "version": rec.version, "n": rec.sample_count, "success": s["success_count"], "failure": s["failure_count"],
        "neither": s["neither_count"], "gross": s["forward_return_pct"], "net": net,
        "mfe": s["mfe_pct"], "mae": s["mae_pct"], "excluded": s.get("excluded", {}),
        "is_net": st["in_sample"], "oos_net": st["out_of_sample"], "is_gross": st.get("gross_in_sample"),
        "oos_gross": st.get("gross_out_of_sample"), "p": st.get("oos_sign_test_p"), "m": st.get("hypotheses_in_run"),
        "adjusted_alpha": st.get("adjusted_alpha"), "reasons": list(rec.validation.get("reasons", [])),
        "walk_forward": rec.validation.get("walk_forward", []),
    }


def build_results(records, run_summary, model: ApprovedCostModel) -> dict:
    rows = [cell_row(r, s) for r, s in records]
    by_pattern = defaultdict(list)
    for r in rows:
        by_pattern[r["pattern_id"]].append(r)
    patterns = {}
    for p in PATTERNS:
        prs = by_pattern.get(p.pattern_id, [])
        uncond = sorted((r for r in prs if r["regime"] == ALL and r["tod"] == ALL),
                        key=lambda r: (r["direction"], r["horizon"]))
        regime = sorted((r for r in prs if r["regime"] != ALL), key=lambda r: (r["direction"], r["horizon"], r["regime"]))
        tod = sorted((r for r in prs if r["tod"] != ALL), key=lambda r: (r["direction"], r["horizon"], r["tod"]))
        patterns[p.pattern_id] = {
            "version": p.version, "family": p.family, "description": p.description,
            "fingerprint": p.fingerprint(), "events_detected": run_summary["events_by_pattern"].get(p.pattern_id, 0),
            "status_counts": dict(Counter(r["status"] for r in prs)), "unconditional": uncond,
            "regime_cells": regime, "tod_cells": tod,
        }
    rt_primary = model.describe()["round_trip_cost_pct_at_flat_exit"]
    rt_neutral = ApprovedCostModel(FLOOR_NEUTRAL_ORDER_VALUE, "sensitivity only").describe()[
        "round_trip_cost_pct_at_flat_exit"]
    oos_positive_net = [
        {k: r[k] for k in ("pattern_id", "direction", "horizon", "regime", "tod", "status", "n")}
        | {"oos_net_mean": r["oos_net"]["mean"], "oos_n": r["oos_net"]["sample_count"]}
        for r in rows if r["oos_net"].get("mean") is not None and r["oos_net"]["mean"] > 0]
    return {"rows": rows, "patterns": patterns, "status_counts": dict(Counter(r["status"] for r in rows)),
            "oos_positive_net_cells": oos_positive_net,
            "cost_sensitivity": {"round_trip_pct_primary": rt_primary, "primary_order_value": model.order_value_inr,
                                 "round_trip_pct_floor_neutral": rt_neutral,
                                 "floor_neutral_order_value": FLOOR_NEUTRAL_ORDER_VALUE,
                                 "note": "Descriptive only. The floor-neutral figure is NOT an approved order value; "
                                         "it shows the cost when the INR 20 minimum no longer binds."}}


def write_quality_md(audit: dict, path: Path) -> None:
    d, cov, rc = audit["dataset"], audit["coverage"], audit["row_counts"]
    lines = [
        "# M3.2 Dataset Integrity and Quality Report", "",
        f"Generated {audit['generated_at']} by `scripts/run_m3_2_genuine_research.py` "
        f"({audit['audit_version']}; parser {audit['parser_version']}; quality {audit['quality_check_version']}).", "",
        f"**Verdict: {audit['verdict']}**", "",
        "## Identity", "",
        f"- Source path: `{d['source_path']}` (read-only; never modified, copied or moved)",
        f"- File SHA-256: `{d['file_sha256']}` (matches ingestion: {audit['integrity']['sha256_matches_ingestion']})",
        f"- Size: {d['file_size_bytes']:,} bytes; encoding {d['encoding']}; line endings {d['line_endings']}",
        f"- Header: `{','.join(d['header'])}`; timestamps {d['timestamp_format']}; interval {d['candle_interval']}",
        f"- Dataset: `{d['dataset_id']}` (source `{d['source_id']}`, partition **{d['partition']}**), "
        f"ingested {d['ingested_at']}; content hash `{d['content_hash']}`",
        f"- Quality report hash: `{audit['quality_report_hash']}`", "",
        "## Coverage", "",
        f"- {cov['first_timestamp']} to {cov['last_timestamp']} ({cov['span_years']} years; "
        f"approximately ten years: {cov['approximately_ten_years']})",
        f"- Dates with records: {cov['dates_with_records']}",
        f"- Session first-bar times: {cov['session_first_bar_times']}",
        f"- Session last-bar times: {cov['session_last_bar_times']}", "",
        "## Row counts", "",
        "| Stage | Count |", "|---|---|",
        f"| Source rows | {rc['source_rows']:,} |",
        f"| Valid records (timestamp, OHLC, calendar slot) | {rc['valid_records']:,} |",
        f"| Excluded records | {rc['excluded_records']:,} |",
        f"| Rows inside excluded sessions | {rc['rows_in_excluded_sessions']:,} |",
        f"| **Clean candles used for research** | **{rc['clean_candles_for_research']:,}** |",
        f"| Sessions / clean / excluded | {rc['sessions']:,} / {rc['clean_sessions']:,} / {rc['excluded_sessions']} |",
        "",
        "## Integrity", "",
        f"- Duplicate timestamps: {audit['integrity']['duplicate_timestamps']}; duplicate records: "
        f"{audit['integrity']['duplicate_records']}; out-of-order rows: {audit['integrity']['out_of_order']}",
        f"- Median 5-minute bar range: {audit['price_statistics']['median_bar_range_pct']}% "
        f"(max {audit['price_statistics']['max_bar_range_pct']}%)", "",
        "## Issues by severity", "",
        f"Severity counts: {audit['severity_counts']}", "",
        "| Severity | Code | Count | Action | Detail |", "|---|---|---|---|---|",
    ]
    order = {s: i for i, s in enumerate(("CRITICAL", "HIGH", "MEDIUM", "LOW", "INFORMATIONAL"))}
    for i in sorted(audit["issues"], key=lambda x: order[x["severity"]]):
        lines.append(f"| {i['severity']} | {i['code']} | {i['count']:,} | {i['action']} | {i['detail']} |")
    lines += ["", "## Excluded sessions", ""]
    lines += [f"- {k}: {v}" for k, v in audit["excluded_sessions"].items()]
    lines += ["", "## Excluded records (row: timestamp — reason)", ""]
    lines += [f"- {e['row']}: {e['raw_timestamp']} — {e['reason']}" for e in audit["excluded_records"]]
    lines += ["", "## Limitations", ""] + [f"- {x}" for x in audit["limitations"]]
    lines += ["", "Full machine-readable report: `data/historical_intelligence/reports/m3_2_dataset_quality.json`."]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _dist(d: dict) -> str:
    if not d or not d.get("n"):
        return "-"
    return (f"mean {_fmt(d['mean'])}, median {_fmt(d['median'])}, p10 {_fmt(d['p10'])}, p25 {_fmt(d['p25'])}, "
            f"p75 {_fmt(d['p75'])}, p90 {_fmt(d['p90'])}")


def write_results_md(res: dict, meta: dict, path: Path) -> None:
    cs = res["cost_sensitivity"]
    lines = [
        "# M3.2 Genuine Historical Research Results", "",
        f"Generated {meta['generated_at']} by `scripts/run_m3_2_genuine_research.py`.", "",
        "**Result basis: UNDERLYING_INDEX_RESEARCH.** Outcomes are measured on NIFTY 50 index candles with the "
        "owner-approved cost model applied to a notional index position. They are not option prices, spreads, "
        "fills or realised NIFTY options strategy returns and do not establish executable options profitability.",
        "",
        "## Run", "",
        f"- Research run: `{meta['run_id']}` (published: {meta['published']}; duplicate of: {meta['duplicate_of']})",
        f"- Dataset: `{meta['dataset_id']}`; file SHA-256 `{meta['file_sha256']}`",
        f"- Clean candles: {meta['candles']:,}; sessions: {meta['sessions']:,} ({meta['first_session']} to "
        f"{meta['last_session']})",
        f"- Configuration fingerprint: `{meta['config_fingerprint']}`",
        f"- Results hash: `{meta['results_hash']}`; reproducibility re-run hash: `{meta['repro_hash']}` "
        f"(match: {meta['repro_match']})",
        f"- Versions: pipeline {meta['pipeline_version']}, outcomes {meta['outcome_method_version']}, validation "
        f"{meta['validation_method_version']}, regime {meta['regime_version']}, time of day {meta['tod_version']}, "
        f"cost model {meta['cost_model']['version']}",
        f"- Cells evaluated (multiple-testing m): {meta['cells']:,}; Bonferroni alpha/m = "
        f"{0.05 / max(1, meta['cells']):.3g}",
        f"- Status counts: {res['status_counts']}", "",
        "## Cost model", "",
        f"- Order value per trade: INR {meta['cost_model']['order_value_inr']:,.0f} — {meta['cost_model']['order_value_basis']}",
        f"- Slippage {meta['cost_model']['slippage_pct_per_side']}% per side; transaction cost per order "
        f"max(INR {meta['cost_model']['transaction_min_inr_per_order']:.0f}, "
        f"{meta['cost_model']['transaction_pct_per_order']}% of order value); entry and exit charged separately",
        f"- Round-trip cost at a flat exit: {cs['round_trip_pct_primary']}% of entry value "
        f"(descriptive comparison: {cs['round_trip_pct_floor_neutral']}% at INR "
        f"{cs['floor_neutral_order_value']:,.0f}, where the INR 20 minimum no longer binds — not an approved value)",
        "",
        "## Validation status by pattern family", "",
        "| Pattern | Version | Events | VALIDATED | REJECTED | EXPLORATORY |", "|---|---|---|---|---|---|",
    ]
    for pid, p in res["patterns"].items():
        sc = p["status_counts"]
        lines.append(f"| {pid} | {p['version']} | {p['events_detected']:,} | {sc.get('VALIDATED', 0)} | "
                     f"{sc.get('REJECTED', 0)} | {sc.get('EXPLORATORY', 0)} |")
    lines += ["", "## Unconditional results (all regimes, all sessions)", "",
              "Net = after the approved costs. IS = first 70% of sessions, OOS = last 30%. p = one-sided exact sign "
              "test on OOS net returns.", "",
              "| Pattern | Dir | H | n | Status | IS n / net mean | OOS n / net mean | IS gross | OOS gross | "
              "S/F/N | p (OOS) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for pid, p in res["patterns"].items():
        for r in p["unconditional"]:
            lines.append(
                f"| {pid} | {r['direction']} | {r['horizon']} | {r['n']:,} | {r['status']} | "
                f"{r['is_net']['sample_count']} / {_fmt(r['is_net']['mean'])} | "
                f"{r['oos_net']['sample_count']} / {_fmt(r['oos_net']['mean'])} | "
                f"{_fmt((r['is_gross'] or {}).get('mean'))} | {_fmt((r['oos_gross'] or {}).get('mean'))} | "
                f"{r['success']}/{r['failure']}/{r['neither']} | {_fmt(r['p'], 6)} |")
    lines += ["", "## Pattern detail", ""]
    for pid, p in res["patterns"].items():
        lines += [f"### {pid} ({p['version']}, {p['family']})", "", p["description"], ""]
        for r in p["unconditional"]:
            lines += [f"**{r['direction']} / {r['horizon']} bars — {r['status']}** (n={r['n']:,}; "
                      f"evidence `{r['evidence_id']}` v{r['version']})", "",
                      f"- Gross forward %: {_dist(r['gross'])}",
                      f"- Net forward %: {_dist(r['net'])}",
                      f"- MFE %: {_dist(r['mfe'])}", f"- MAE %: {_dist(r['mae'])}",
                      f"- Exclusions: {r['excluded']}",
                      f"- IS net: {r['is_net']}", f"- OOS net: {r['oos_net']}",
                      f"- Reasons: {'; '.join(r['reasons'])}", ""]
        if p["regime_cells"]:
            lines += ["By regime (net mean, n, status):", ""]
            lines += [f"- {r['direction']} H{r['horizon']} {r['regime']}: n={r['n']}, net mean "
                      f"{_fmt(r['net'].get('mean') if r['net'] else None)}, OOS net mean {_fmt(r['oos_net']['mean'])}, "
                      f"{r['status']}" for r in p["regime_cells"]]
            lines.append("")
        if p["tod_cells"]:
            lines += ["By time of day (net mean, n, status):", ""]
            lines += [f"- {r['direction']} H{r['horizon']} {r['tod']}: n={r['n']}, net mean "
                      f"{_fmt(r['net'].get('mean') if r['net'] else None)}, OOS net mean {_fmt(r['oos_net']['mean'])}, "
                      f"{r['status']}" for r in p["tod_cells"]]
            lines.append("")
    lines += ["## Cells with a positive out-of-sample mean net return", ""]
    if res["oos_positive_net_cells"]:
        lines += [f"- {c['pattern_id']} {c['direction']} H{c['horizon']} regime={c['regime']} tod={c['tod']}: "
                  f"OOS n={c['oos_n']}, OOS net mean {_fmt(c['oos_net_mean'])} — {c['status']}"
                  for c in res["oos_positive_net_cells"]]
    else:
        lines.append("None.")
    lines += ["", "## Provider compatibility (read-only check)", "", f"- {meta['provider_check']}", "",
              "Full machine-readable results: `data/historical_intelligence/reports/m3_2_research_results.json`."]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab-db", default=str(DEFAULT_DB_PATH))
    ap.add_argument("--evidence-db", default=None)
    ap.add_argument("--reports-dir", default=str(REPO / "data" / "historical_intelligence" / "reports"))
    ap.add_argument("--docs-dir", default=str(REPO / "docs" / "research"))
    ap.add_argument("--no-repro", action="store_true")
    args = ap.parse_args()

    gate = read_gate()
    if gate.mode != "DISABLED" or REAL_EXECUTION_AVAILABLE or order_mutation_enabled():
        _log(f"ABORT: unexpected safety state gate={gate.mode} real={REAL_EXECUTION_AVAILABLE}")
        return 2
    lab = HistoricalIntelligenceService(args.lab_db)
    evidence_db = Path(args.evidence_db) if args.evidence_db else Path(args.lab_db).with_name("historical_evidence.sqlite")
    store = EvidenceStore(evidence_db)
    reports = Path(args.reports_dir)
    reports.mkdir(parents=True, exist_ok=True)

    perm = ensure_permission(lab)
    _log(f"permission: {perm['action']}")
    t0 = time.time()
    reg = DatasetConnector(lab, store).register(SourceRegistration(
        path=str(CSV_PATH), source_id=HISTORICAL_CSV_SOURCE_ID, name=DATASET_NAME, instrument=INSTRUMENT,
        provenance_reference="Owner-supplied file research/candidate_datasets/NIFTY 50_5minute.csv; provenance "
                             "approved by the owner 2026-12-21 (QORVEX M3.2)",
        licence_reference="Owner approval 2026-12-21 (QORVEX M3.2) for internal historical research use"))
    _log(f"registration: {reg.status} {reg.reasons} ({time.time() - t0:.1f}s)")
    if not reg.registered or reg.dataset is None:
        return 3
    info = reg.dataset
    qa = lab.assess(info.dataset_id)
    audit = audit_dataset(CSV_PATH, info=info, qa=qa, calendar=lab.calendar, generated_at=_now())
    audit["registration"] = {"status": reg.status, "reasons": list(reg.reasons), "manifest_hash": reg.manifest_hash,
                             "permission": perm}
    (reports / "m3_2_dataset_quality.json").write_text(json.dumps(audit, indent=1, default=str), encoding="utf-8")
    write_quality_md(audit, Path(args.docs_dir) / "M3_2_DATASET_QUALITY_REPORT.md")
    _log(f"audit verdict: {audit['verdict']} severities={audit['severity_counts']}")
    if audit["verdict"] != "ANALYSIS_RELIABLE_WITH_EXCLUSIONS":
        _log("STOP: dataset quality blocks research")
        return 4

    value, basis = order_value_from_desk_config(DESK_CONFIG)
    model = ApprovedCostModel(order_value_inr=value, order_value_basis=basis)
    config = ResearchRunConfig(instrument=INSTRUMENT, outcome=OutcomeConfig(cost_model=model))
    pipeline = EvidencePipeline(lab, store)
    t0 = time.time()
    report = pipeline.run(info.dataset_id, config, publish=True)
    _log(f"run {report.run_id}: published={report.published} duplicate_of={report.duplicate_of} "
         f"cells={report.cells_evaluated} status={report.status_counts} ({time.time() - t0:.1f}s)")
    run_id = report.duplicate_of or report.run_id
    repro_hash, repro_match = None, None
    if not args.no_repro:
        t0 = time.time()
        again = pipeline.run(info.dataset_id, config, publish=False)
        repro_hash, repro_match = again.results_hash, again.results_hash == report.results_hash
        _log(f"reproducibility re-run: match={repro_match} ({time.time() - t0:.1f}s)")

    records = [(r, s) for r, s in store.records() if r.research_run_id == run_id]
    run_row = next(r for r in store.runs() if r["run_id"] == run_id)
    provider = HistoricalEvidenceProvider(evidence_db, refresh_interval_s=0)
    look = provider.lookup(SetupDescriptor(instrument=INSTRUMENT, timeframe="5m", pattern_id=ENGINE_SETUP_PATTERN_ID,
                                           direction="LONG", regime=None, tod_segment="MORNING"))
    provider_check = (f"engine-setup LONG MORNING lookup: status={look.status} label={look.label} "
                      f"validated={look.validated}; {look.summary()}")
    res = build_results(records, {"events_by_pattern": report.events_by_pattern}, model)
    meta = {"generated_at": _now(), "run_id": run_id, "published": report.published,
            "duplicate_of": report.duplicate_of, "dataset_id": info.dataset_id, "file_sha256": info.file_sha256,
            "candles": report.candles, "sessions": report.sessions, "first_session": run_row["summary"].get("first_session"),
            "last_session": run_row["summary"].get("last_session"), "config_fingerprint": report.config_fingerprint,
            "results_hash": report.results_hash, "repro_hash": repro_hash, "repro_match": repro_match,
            "pipeline_version": run_row["summary"].get("pipeline_version"),
            "outcome_method_version": run_row["summary"].get("outcome_method_version"),
            "validation_method_version": run_row["summary"].get("validation_method_version"),
            "regime_version": config.regime.version, "tod_version": config.tod.version,
            "cost_model": model.describe(), "cells": report.cells_evaluated, "provider_check": provider_check,
            "evidence_db": str(evidence_db), "lab_db": str(args.lab_db), "gate_mode": gate.mode}
    (reports / "m3_2_research_results.json").write_text(json.dumps({"meta": meta, **res}, indent=1, default=str),
                                                        encoding="utf-8")
    write_results_md(res, meta, Path(args.docs_dir) / "M3_2_RESEARCH_RESULTS.md")
    _log(f"done: {res['status_counts']}; provider: {provider_check}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
