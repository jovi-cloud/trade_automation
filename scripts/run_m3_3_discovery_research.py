"""QORVEX M3.3: broad historical market-behaviour discovery on the genuine NIFTY 50 5-minute dataset.

Research only. Reads the registered dataset through the Historical Intelligence lab (read-only use of
the source CSV, which is hashed and never modified) and the published M3.2 results report. Writes
only to the discovery store data/historical_intelligence/historical_discovery.sqlite (created on
first use), report files under data/historical_intelligence/reports/ and docs/research/. It never
writes the M3.2 evidence store, the owner risk configuration, the live evidence gate, PostgreSQL,
the collector, the engine or any broker state.

Usage:
    .venv\\Scripts\\python.exe scripts\\run_m3_3_discovery_research.py            # full run (idempotent)
    .venv\\Scripts\\python.exe scripts\\run_m3_3_discovery_research.py --no-repro # skip the verification re-run
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.desk_ops.historical_evidence import read_gate  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled  # noqa: E402
from src.historical_intelligence.cost_model import ApprovedCostModel, order_value_from_desk_config  # noqa: E402
from src.historical_intelligence.discovery.engine import (  # noqa: E402
    DISCOVERY_LIMITATIONS,
    DiscoveryEngine,
    DiscoveryRunConfig,
)
from src.historical_intelligence.discovery.frame import MarketFrame  # noqa: E402
from src.historical_intelligence.discovery.hypotheses import DOMAINS  # noqa: E402

M33_DOMAINS = {k: v for k, v in DOMAINS.items() if k in "ABCDEFGHIJ"}
from src.historical_intelligence.discovery.library import M32_PATTERN_IDS  # noqa: E402
from src.historical_intelligence.discovery.measures import ExitSpec, EventDef, measure_events  # noqa: E402
from src.historical_intelligence.discovery.store import DiscoveryStore  # noqa: E402
from src.historical_intelligence.patterns import PATTERNS, FeatureCache  # noqa: E402
from src.historical_intelligence.permissions import HISTORICAL_CSV_SOURCE_ID, evaluate_permission  # noqa: E402
from src.historical_intelligence.service import DEFAULT_DB_PATH, HistoricalIntelligenceService  # noqa: E402

CSV_PATH = REPO / "research" / "candidate_datasets" / "NIFTY 50_5minute.csv"
DESK_CONFIG = REPO / "config" / "operator" / "desk_config.json"
DATASET_ID = "NIFTY50_5M_HISTORICAL_CSV:v0001"
EXPECTED = {"file_sha256": "48c3a7b0044fa1158696d7efdc7b6762d4ffb1f562244226fa71819facc67362",
            "content_hash": "2d7f55fc42630414b5dda3c6ab19d4be274696123ee40328cf2146a3a355325f",
            "clean_candles": 203175, "sessions": 2709}
ORDER_VALUE_INR = 10_000.0
ORDER_BASIS = ("Owner-approved M3.3 research order value INR 10,000 (equal to the read-only risk_settings.max_exposure; "
               "underlying-index research assumption)")
M32_RESULTS = REPO / "data" / "historical_intelligence" / "reports" / "m3_2_research_results.json"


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


def _table(header, rows) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c).replace("|", "/") for c in r) + " |" for r in rows]
    return out


# ---------------------------------------------------------------------- inputs


def m32_events(candles, frame: MarketFrame) -> dict[str, list[tuple[int, int]]]:
    """M3.2 pattern events (same detectors and parameters as M3.2) mapped to frame flat indices."""
    s_of = {d: i for i, d in enumerate(frame.dates)}
    flat = []
    for c in candles:
        s = s_of.get(c.session_date)
        flat.append(None if s is None else s * frame.B + (c.timestamp.hour * 60 + c.timestamp.minute - 555) // 5)
    fc = FeatureCache(candles, instrument="NIFTY 50", timeframe="5m")
    out = {}
    for p in PATTERNS:
        out[p.pattern_id] = [(flat[e.index], e.direction) for e in p.detect(fc) if flat[e.index] is not None]
    return out


def m32_crosscheck(frame: MarketFrame, events, model, periods) -> list[dict]:
    """Re-measure the M3.2 unconditional cells with the M3.3 measurement service and compare."""
    if not M32_RESULTS.exists():
        return []
    m32 = json.loads(M32_RESULTS.read_text(encoding="utf-8"))
    rows = []
    for pid in M32_PATTERN_IDS:
        for r in m32["patterns"].get(pid, {}).get("unconditional", []):
            d = 1 if r["direction"] == "LONG" else -1
            mask = np.zeros(frame.c.shape, dtype=bool)
            for fi, dd in events.get(pid, ()):
                if dd == d:
                    mask.flat[fi] = True
            t = measure_events(frame, EventDef(mask, np.full(frame.c.shape, d), ExitSpec("TIME", r["horizon"])), 1, model)
            hold = periods.code(t.session) == 2
            rows.append({"pattern_id": pid, "direction": r["direction"], "horizon": r["horizon"],
                         "m32_n": r["n"], "m33_n": len(t), "m32_net_mean": r["net"].get("mean"),
                         "m33_net_mean": round(float(t.net.mean()), 6) if len(t) else None,
                         "m32_oos_n": r["oos_net"].get("sample_count"), "m33_holdout_n": int(hold.sum()),
                         "m32_oos_net_mean": r["oos_net"].get("mean"),
                         "m33_holdout_net_mean": round(float(t.net[hold].mean()), 6) if hold.any() else None,
                         "m32_status": r["status"]})
    return rows


# ---------------------------------------------------------------------- report


def _eff(r, period):
    b = (r["raw"].get("blocks") or {}).get(period) or {}
    return b.get("mean") if r["kind"] == "EVENT" else b.get("effect")


def _row(r):
    h = (r["raw"].get("blocks") or {}).get("HOLDOUT") or {}
    return [r["hypothesis_id"], r["title"], r.get("tested_direction") or "-", r["status"], _f(_eff(r, "DISCOVERY"), 4),
            _f(_eff(r, "CONFIRMATION"), 4), _f(_eff(r, "HOLDOUT"), 4), _f(h.get("n")), _f(h.get("p"), 4),
            _f(h.get("net_mean"), 4) if r["kind"] == "EVENT" else "n/a", r["economic_verdict"]]


ROW_HEAD = ["ID", "Hypothesis", "Tested direction", "Status", "Discovery effect", "Confirmation effect",
            "Holdout effect", "Holdout n", "Holdout p", "Holdout net % / trade", "Economic verdict"]


def write_report(rep, meta, crosscheck, path: Path) -> None:
    R = rep.results
    by_id = {r["hypothesis_id"]: r for r in R}
    D = rep.descriptive
    per = rep.periods
    L: list[str] = [
        "# M3.3 Broad Historical Market Behaviour Discovery — Generated Report", "",
        f"Generated {meta['generated_at']} by `scripts/run_m3_3_discovery_research.py`. Companion documents: "
        "`M3_3_HYPOTHESIS_CATALOGUE.md` (every hypothesis in full) and `M3_3_METHODOLOGY_AND_FINDINGS.md` "
        "(research design, interpretation and answers).", "",
        "**Result basis: UNDERLYING_INDEX_RESEARCH.** NIFTY 50 index candles; the approved research cost model is "
        "applied to a notional INR 10,000 index position. Nothing here is an options price, an options return, a "
        "forecast or a trading signal. PROMISING is not tradable; VALIDATED is historical evidence only.", "",
        "## Run and reproducibility", "",
        f"- Discovery run `{rep.run_id}` (published: {rep.published}; duplicate of: {rep.duplicate_of})",
        f"- Dataset `{meta['dataset_id']}` — file SHA-256 `{meta['file_sha256']}` (verified: {meta['sha_verified']}); "
        f"content hash `{meta['content_hash']}`; quality report `{meta['quality_report_hash']}`",
        f"- Frame: {rep.frame['candles']:,} clean candles in {rep.frame['sessions']:,} complete sessions "
        f"({rep.frame['first_session']} to {rep.frame['last_session']}); frame content hash `{rep.frame['content_hash']}`",
        f"- Periods: " + "; ".join(f"{k} {v['first_session']} to {v['last_session']} ({v['sessions']} sessions)"
                                   for k, v in per.items()),
        f"- Configuration fingerprint `{rep.config_fingerprint}`; hypothesis registry fingerprint "
        f"`{rep.registry_fingerprint}`",
        f"- Results hash `{rep.results_hash}`; reproducibility re-run hash `{meta['repro_hash']}` "
        f"(match: {meta['repro_match']})",
        f"- Hypotheses registered: {len(R)} ({meta['autonomous']} autonomous, {len(R) - meta['autonomous']} "
        f"pre-specified); testable m = {rep.m}; Bonferroni alpha/m = {rep.adjusted_alpha:.3g}",
        f"- Status counts: {rep.status_counts}",
        f"- Cost model: {meta['cost']['version']}; order value INR {meta['cost']['order_value_inr']:,.0f}; slippage "
        f"{meta['cost']['slippage_pct_per_side']}% per side; transaction max(INR "
        f"{meta['cost']['transaction_min_inr_per_order']:.0f}, {meta['cost']['transaction_pct_per_order']}%) per order; "
        f"round trip {meta['cost']['round_trip_cost_pct_at_flat_exit']}% at a flat exit (INR 60)", "",
        "## 1. Broad historical market behaviour", "",
    ]
    dist = D["distributions"]
    rows = []
    for name in ("ALL", "DISCOVERY", "CONFIRMATION", "HOLDOUT"):
        for q in ("bar_return_pct", "gap_pct", "open_to_close_pct", "close_to_close_pct", "session_range_pct"):
            m = dist[name][q]
            rows.append([name, q, _f(m.get("n")), _f(m.get("mean"), 5), _f(m.get("stdev"), 4), _f(m.get("skewness"), 3),
                         _f(m.get("excess_kurtosis"), 2), _f(m.get("share_beyond_3sd"), 4),
                         _f(m.get("down_share_of_beyond_3sd"), 3)])
    L += _table(["Period", "Quantity", "n", "Mean %", "Stdev %", "Skew", "Excess kurtosis", "Share beyond 3 sd",
                 "Down share of > 3 sd"], rows) + [""]
    mem = D["memory"]
    L += ["### Memory (within-session 5-minute returns)", ""]
    L += _table(["Period", "rho(1)", "rho(2)", "rho(3)", "rho(6)", "rho(12)", "VR(3)", "VR(6)", "VR(12)", "|r| rho(1)",
                 "|r| rho(12)", "|r| rho(48)", "approx se(rho)"],
                [[n, *[_f(mem[n]["return_autocorrelation"].get(str(k)), 4) for k in (1, 2, 3, 6, 12)],
                  *[_f(mem[n]["variance_ratio"].get(str(q)), 3) for q in (3, 6, 12)],
                  *[_f(mem[n]["abs_return_autocorrelation"].get(str(k)), 3) for k in (1, 12, 48)],
                  _f(mem[n]["approx_se_rho"], 4)] for n in ("ALL", "DISCOVERY", "CONFIRMATION", "HOLDOUT")]) + [""]
    ext = D["extremes_timing"]
    L += ["### Where the session high and low form", "",
          f"Random-walk (constant volatility) probability that the high or low falls in the opening 30 minutes: "
          f"{ext['random_walk_p_extreme_in_opening_30m']}; the volatility-matched null is in hypothesis C13.", ""]
    L += _table(["Period", "High in OPENING / MORNING / MIDDAY / CLOSING", "Low in OPENING / MORNING / MIDDAY / CLOSING",
                 "Either extreme in opening 30 min", "Either extreme in last 30 min"],
                [[n, " / ".join(_f(ext[n]["high_share_by_segment"][s], 3) for s in ext[n]["high_share_by_segment"]),
                  " / ".join(_f(ext[n]["low_share_by_segment"][s], 3) for s in ext[n]["low_share_by_segment"]),
                  _f(ext[n]["either_extreme_in_opening_30m"], 3), _f(ext[n]["either_extreme_in_last_30m"], 3)]
                 for n in ("ALL", "DISCOVERY", "CONFIRMATION", "HOLDOUT")]) + [""]
    prof = D["intraday_profile"]["ALL"]
    L += ["### Intraday profile (all sessions; selected bars)", ""]
    sel = [0, 1, 2, 5, 6, 11, 12, 26, 27, 40, 50, 62, 63, 70, 73, 74]
    L += _table(["Bar open", "Mean return %", "Mean |return| %", "Share positive", "Mean range / ATR"],
                [[prof["bar_open_time"][b], _f(prof["mean_return_pct"][b], 5), _f(prof["mean_abs_return_pct"][b], 4),
                  _f(prof["share_positive"][b], 3), _f(prof["mean_range_atr"][b], 3)] for b in sel]) + [""]
    yr = D["yearly"]
    L += ["### Year by year (where the drift accrues)", ""]
    L += _table(["Year", "Sessions", "Mean session range %", "Year return %", "Sum of intraday (open-close) %",
                 "Sum of overnight gaps %"],
                [[y, v["sessions"], _f(v["mean_session_range_pct"], 3), _f(v["year_return_pct"], 2),
                  _f(v["sum_intraday_oc_pct"], 2), _f(v["sum_overnight_gap_pct"], 2)] for y, v in yr.items()]) + [""]
    g = D["gaps"]
    L += ["### Opening gaps: share filled during the session", ""]
    L += _table(["Period"] + list(k for k in g["ALL"] if k != "share_gap_up") + ["Share gap-up"],
                [[n] + [f"{_f(v['fill_rate'], 3)} (n={v['n']})" for k, v in g[n].items() if k != "share_gap_up"]
                 + [_f(g[n]["share_gap_up"], 3)] for n in ("ALL", "DISCOVERY", "CONFIRMATION", "HOLDOUT")]) + [""]
    er = D["early_range"]
    L += ["### Early-session range and the full session", ""]
    L += _table(["Period", "corr log OR30 vs session range", "corr log first hour vs session range",
                 "Median OR30 share of range", "Median first-hour share of range",
                 "Close continues beyond 10:15 in first-hour direction"],
                [[n, _f(er[n]["corr_log_or30_vs_session_range"], 3), _f(er[n]["corr_log_first_hour_vs_session_range"], 3),
                  _f(er[n]["median_or30_share_of_session_range"], 3),
                  _f(er[n]["median_first_hour_share_of_session_range"], 3),
                  _f(er[n]["close_beyond_first_hour_in_same_direction"], 3)]
                 for n in ("ALL", "DISCOVERY", "CONFIRMATION", "HOLDOUT")]) + [""]
    cal = D["calendar"]
    L += ["### Day of week", "", cal["note"], ""]
    L += _table(["Period", "Day", "n", "Mean close-close %", "Mean open-close %", "Mean gap %", "Mean normalised range"],
                [[n, d, v["n"], _f(v["mean_cc_pct"], 4), _f(v["mean_oc_pct"], 4), _f(v["mean_gap_pct"], 4),
                  _f(v["mean_norm_range"], 3)] for n in ("DISCOVERY", "HOLDOUT") for d, v in cal[n]["weekday"].items()])
    L += [""]
    reg = D["regimes"]
    L += ["### Causal regimes (prior-session information only)", ""]
    for label in ("volatility", "trend"):
        L += [f"**{label.capitalize()} regime** — run lengths: "
              + "; ".join(f"{k}: mean {v['mean']:.1f}, max {v['max']} sessions ({v['runs']} runs)"
                          for k, v in reg[label]["run_lengths"].items()), "",
              f"Transition probabilities ({', '.join(reg[label]['transition_matrix']['labels'])}): "
              f"{reg[label]['transition_matrix']['probabilities']}", ""]
        L += _table(["Period", "Regime", "Sessions", "Mean normalised range", "Mean open-close %", "Mean close-close %",
                     "Mean within-session rho(1)"],
                    [[n, r, v["sessions"], _f(v["mean_norm_range"], 3), _f(v["mean_oc_return_pct"], 4),
                      _f(v["mean_cc_return_pct"], 4), _f(v["mean_session_ac1"], 3)]
                     for n in ("DISCOVERY", "HOLDOUT") for r, v in reg[label]["by_period"][n].items()]) + [""]
    km = reg["kmeans"]
    L += [f"**Data-driven k-means regimes (k=4)** fitted on {km['fitted_on']} using {', '.join(km['features'])}; "
          f"centroids (standardised): {[[round(x, 2) for x in c] for c in km['centroids_z']]}.", ""]
    L += _table(["Period", "Cluster", "Sessions", "Mean normalised range", "Mean open-close %"],
                [[n, j, v["sessions"], _f(v["mean_norm_range"], 3), _f(v["mean_oc_return_pct"], 4)]
                 for n in ("DISCOVERY", "HOLDOUT") for j, v in km["profile_by_period"][n].items()]) + [""]

    L += ["## 2. Research-domain coverage", ""]
    cov = []
    for dk, dn in M33_DOMAINS.items():
        rs = [r for r in R if r["domain"] == dk]
        sc = Counter(r["status"] for r in rs)
        cov.append([dk, dn, len(rs), sum(r["origin"] != "PRE_SPECIFIED" for r in rs),
                    ", ".join(f"{k} {v}" for k, v in sorted(sc.items()))])
    L += _table(["Domain", "Name", "Hypotheses", "Autonomous", "Statuses"], cov) + [""]

    L += ["## 3. Ranked research discoveries (VALIDATED and PROMISING)", "",
          "Ordering rule (transparent, no combined score): status tier (VALIDATED, PROMISING, EXPLORATORY, "
          "INSUFFICIENT_DATA, REJECTED), then holdout p-value. Every ranking dimension is shown separately.", ""]
    rk = []
    for r in R:
        if r["status"] not in ("VALIDATED", "PROMISING"):
            continue
        d = r["ranking"]
        rk.append([r["rank"], r["hypothesis_id"], r["title"], r["status"], r["claim"],
                   _f(d["statistical_evidence"]["holdout_p"], 4), _f(d["statistical_evidence"]["holdout_z"], 2),
                   _f(d["statistical_evidence"]["bh_q"], 4), _f(d["oos_retention"], 2),
                   f"{d['sample_size']['discovery']}/{d['sample_size']['confirmation']}/{d['sample_size']['holdout']}",
                   _f(d["net_economic_value"]["holdout_net_mean_pct"], 4), d["stability"]["walk_forward"],
                   d["stability"]["years"], _f(d["drawdown"], 2), d["robustness"]["sensitivity"],
                   _f(d["robustness"]["regime_dependent"])])
    L += _table(["Rank", "ID", "Hypothesis", "Status", "Claim", "Holdout p", "Holdout z", "BH q", "Retention",
                 "n (D/C/H)", "Holdout net %", "Walk-forward", "Years", "Max DD %", "Sensitivity", "Regime-dependent"],
                rk) + [""]
    L += ["### Explanations", ""] + [f"- **{r['hypothesis_id']}** — {r['explanation']}" for r in R
                                     if r["status"] in ("VALIDATED", "PROMISING")] + [""]

    for dk, dn in M33_DOMAINS.items():
        rs = sorted((r for r in R if r["domain"] == dk), key=lambda r: r["hypothesis_id"])
        L += [f"## Domain {dk}: {dn}", ""] + _table(ROW_HEAD, [_row(r) for r in rs]) + [""]

    L += ["## Multi-condition interaction comparisons (holdout)", "",
          "Combination effect versus each component (same metric, same tested direction where marked).", ""]
    rows = []
    for r in R:
        c = r.get("comparison")
        if not c:
            continue
        rows.append([r["hypothesis_id"], r["title"], r["status"], _f(c["combination_holdout_effect"], 4),
                     "; ".join(f"{x['component']}: {_f(x['holdout_effect'], 4)} (n={x['holdout_n']}"
                               f"{'' if x['same_tested_direction'] else ', different direction'})" for x in c["components"]),
                     _f(c["combination_outperforms_components"])])
    L += _table(["ID", "Combination", "Status", "Combination effect", "Components", "Outperforms"], rows) + [""]

    L += ["## Strategy and setup discovery (domain J): economics after costs", ""]
    rows = []
    for r in sorted((r for r in R if r["domain"] == "J" and r["kind"] == "EVENT"), key=lambda r: r["hypothesis_id"]):
        b = r["raw"]["blocks"]
        for per_name in ("DISCOVERY", "HOLDOUT"):
            e = b[per_name]["economics"]
            if not e.get("trades"):
                continue
            rows.append([r["hypothesis_id"], per_name, e["trades"], _f(b[per_name]["gross_mean"], 4),
                         _f(e["mean_net_pct"], 4), _f(e["win_rate"], 3), _f(e["profit_factor"], 2),
                         _f(e["total_net_pct"], 1), _f(e["max_drawdown_pct"], 1), e["max_consecutive_losses"],
                         _f(e["trades_per_year"], 0), _f(b[per_name]["mfe_median"], 3), _f(b[per_name]["mae_median"], 3)])
    L += _table(["ID", "Period", "Trades", "Gross mean %", "Net mean %", "Win rate (net)", "Profit factor",
                 "Total net % (notional)", "Max drawdown %", "Max consecutive losses", "Trades / year",
                 "Median MFE %", "Median MAE %"], rows) + [""]
    L += ["Parameter sensitivity (holdout mean of the claim metric for each pre-declared variant):", ""]
    for r in sorted((r for r in R if r["domain"] == "J"), key=lambda r: r["hypothesis_id"]):
        if r["raw"].get("sensitivity"):
            L.append(f"- {r['hypothesis_id']}: " + "; ".join(
                f"{v['params']} -> {_f(v.get('holdout_mean'), 4)} (n={v['holdout_n']})" for v in r["raw"]["sensitivity"]))
    L += [""]

    ev = [r for r in R if r["kind"] == "EVENT" and r["raw"]["blocks"]["HOLDOUT"]["n"]]
    gpos = [r for r in ev if (r["raw"]["blocks"]["HOLDOUT"].get("gross_mean") or 0) > 0]
    npos = [r for r in ev if (r["raw"]["blocks"]["HOLDOUT"].get("net_mean") or -1) > 0]
    L += ["## Cost-adjusted performance", "",
          f"- Trade-like hypotheses with holdout trades: {len(ev)}. Positive holdout gross mean: {len(gpos)}. "
          f"Positive holdout net mean after the INR 60 (0.60%) round trip: {len(npos)}.",
          "- Largest holdout gross means per trade: " + "; ".join(
              f"{r['hypothesis_id']} {_f(r['raw']['blocks']['HOLDOUT']['gross_mean'], 4)}%"
              for r in sorted(ev, key=lambda r: -(r['raw']['blocks']['HOLDOUT'].get('gross_mean') or -9))[:8]),
          "- Break-even: a trade must gain about 0.60% gross on INR 10,000 before it earns anything; the median "
          "favourable excursion of most setups is 0.1-0.4%.", ""]

    L += ["## Out-of-sample and walk-forward results (VALIDATED and PROMISING)", ""]
    rows = []
    for r in R:
        if r["status"] not in ("VALIDATED", "PROMISING"):
            continue
        wf = r["raw"]["walk_forward"]
        key = "mean" if r["kind"] == "EVENT" else "effect"
        rows.append([r["hypothesis_id"], r["status"]] + [f"{_f(f.get(key), 4)} (n={f['n']}{'' if f['evaluable'] else ', n/e'})"
                                                        for f in wf])
    L += _table(["ID", "Status"] + [f"Fold {i}" for i in range(1, 5)], rows) + [""]
    if rows:
        f0 = R[0]["raw"].get("walk_forward") or []
        L += ["Folds (post-discovery, anchored): " + "; ".join(f"{f['fold']}: {f['first_session']} to {f['last_session']}"
                                                              for f in f0), ""]

    L += ["## Multiple-testing and overfitting audit", ""]
    scr = Counter((c["scanner"], c["promoted"]) for c in rep.screening)
    scanners = sorted({c["scanner"] for c in rep.screening})
    L += _table(["Scanner", "Candidates screened (discovery only)", "Promoted to hypotheses"],
                [[s, scr[(s, False)] + scr[(s, True)], scr[(s, True)]] for s in scanners]) + [""]
    hp = [r["raw"]["blocks"]["HOLDOUT"]["p"] for r in R if r["kind"] != "UNTESTABLE"
          and r["raw"]["blocks"]["HOLDOUT"].get("p") is not None]
    agree = [r for r in R if r["kind"] != "UNTESTABLE" and _eff(r, "DISCOVERY") is not None
             and _eff(r, "HOLDOUT") is not None]
    same = sum(1 for r in agree if _eff(r, "HOLDOUT") > 0)
    rets = sorted(r["ranking"]["oos_retention"] for r in R if r.get("ranking") and r["ranking"].get("oos_retention")
                  is not None)
    auto = [r for r in R if r["origin"] != "PRE_SPECIFIED"]
    L += [f"- Testable hypotheses m = {rep.m}; Bonferroni alpha/m = {rep.adjusted_alpha:.3g}; screened candidates "
          f"(discovery data only, never confirmation/holdout) = {len(rep.screening)}.",
          f"- Holdout p-values: {sum(p <= 0.05 for p in hp)} of {len(hp)} below 0.05 (about {0.05 * len(hp):.0f} expected "
          f"if every null were true); {sum(p <= rep.adjusted_alpha for p in hp)} pass Bonferroni; "
          f"{sum(1 for r in R if (r.get('bh_q') or 1) <= 0.05)} have BH q <= 0.05 (reported only).",
          f"- Direction agreement: the discovery-fixed direction held in the holdout for {same} of {len(agree)} "
          "hypotheses (about half expected without information).",
          f"- Holdout/discovery effect retention: median {_f(float(np.median(rets)), 2) if rets else '-'} across "
          f"{len(rets)} hypotheses with a positive discovery effect (shrinkage indicates selection effects).",
          f"- Autonomous hypotheses: {len(auto)} promoted; statuses {dict(Counter(r['status'] for r in auto))}.",
          "- Thresholds and minimums were fixed before evaluation (discovery_validation.v1, PROVISIONAL) and were not "
          "changed after seeing results. M3.2 thresholds and records were not modified.",
          "- Holdout reuse: the holdout equals the M3.2 out-of-sample period, which M3.2 used once for its 11 pattern "
          "families (all REJECTED or EXPLORATORY). M3.3 hypotheses were fixed on discovery data; no M3.3 parameter "
          "was tuned on holdout results.", ""]

    L += ["## Failed, rejected and untestable hypotheses", ""]
    L += _table(["ID", "Hypothesis", "Status", "Main reasons"],
                [[r["hypothesis_id"], r["title"], r["status"], "; ".join(r["reasons"][:3])]
                 for r in sorted(R, key=lambda r: r["hypothesis_id"])
                 if r["status"] in ("REJECTED", "INSUFFICIENT_DATA", "EXPLORATORY")]) + [""]

    L += ["## Regime and time-of-day behaviour (holdout) for VALIDATED and PROMISING", ""]
    rows = []
    for r in R:
        if r["status"] not in ("VALIDATED", "PROMISING"):
            continue
        key = "mean" if r["kind"] == "EVENT" else "effect"
        rg = r["raw"].get("regimes_holdout", {})
        td = r["raw"].get("tod_holdout", {})
        rows.append([r["hypothesis_id"], " / ".join(f"{k} {_f(v.get(key), 4)} (n={v['n']})" for k, v in rg.items()),
                     " / ".join(f"{k} {_f(v.get(key), 4)} (n={v['n']})" for k, v in td.items()) or "n/a"])
    L += _table(["ID", "By volatility regime", "By time of day (events)"], rows) + [""]

    L += ["## Comparison with M3.2", "",
          "M3.2 cells re-measured with the M3.3 measurement service (same detectors, entry, horizon, per-direction "
          "non-overlap and costs). Identical figures confirm the shared methodology; the longer-horizon results are "
          "hypotheses J201-J211.", ""]
    L += _table(["Pattern", "Dir", "H", "M3.2 n", "M3.3 n", "M3.2 net mean", "M3.3 net mean", "M3.2 OOS n",
                 "M3.3 holdout n", "M3.2 OOS net", "M3.3 holdout net", "M3.2 status"],
                [[c["pattern_id"], c["direction"], c["horizon"], c["m32_n"], c["m33_n"], _f(c["m32_net_mean"], 4),
                  _f(c["m33_net_mean"], 4), c["m32_oos_n"], c["m33_holdout_n"], _f(c["m32_oos_net_mean"], 4),
                  _f(c["m33_holdout_net_mean"], 4), c["m32_status"]] for c in crosscheck]) + [""]
    lh = [by_id[k] for k in sorted(by_id) if k.startswith("J2")]
    L += _table(["ID", "Pattern held to close", "Status", "Holdout trades", "Holdout gross %", "Holdout net %",
                 "Sensitivity (24 / 48 bars)"],
                [[r["hypothesis_id"], r["title"].split("'")[1] if "'" in r["title"] else r["title"], r["status"],
                  r["raw"]["blocks"]["HOLDOUT"]["n"], _f(r["raw"]["blocks"]["HOLDOUT"].get("gross_mean"), 4),
                  _f(r["raw"]["blocks"]["HOLDOUT"].get("net_mean"), 4),
                  " / ".join(_f(v.get("holdout_mean"), 4) for v in r["raw"].get("sensitivity", []))] for r in lh]) + [""]
    L += ["## Limitations", ""] + [f"- {x}" for x in DISCOVERY_LIMITATIONS] + [""]
    L += ["Machine-readable results: `data/historical_intelligence/reports/m3_3_discovery_results.json`; discovery store "
          "`data/historical_intelligence/historical_discovery.sqlite`."]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def write_catalogue(rep, regs, path: Path) -> None:
    res = {r["hypothesis_id"]: r for r in rep.results}
    L = ["# M3.3 Complete Hypothesis Catalogue", "",
         f"Discovery run `{rep.run_id}`. Every registered hypothesis, including failed and untestable ones, with its "
         "definition (as registered before evaluation), validation method, results, status and fingerprint. Effects are "
         "in the tested direction for events (mean return % per trade) and the robust slope / mean deviation for "
         "relations.", ""]
    for dk, dn in M33_DOMAINS.items():
        L += [f"## Domain {dk}: {dn}", ""]
        for s in sorted((x for x in regs if x["domain"] == dk), key=lambda x: x["hypothesis_id"]):
            r = res[s["hypothesis_id"]]
            b = r["raw"].get("blocks") or {}
            L += [f"### {s['hypothesis_id']} — {s['title']}", "",
                  f"- Status: **{r['status']}**; economic verdict: {r['economic_verdict']}; origin: {s['origin']}; "
                  f"kind: {s['kind']}; claim: {s['claim']}",
                  f"- Motivation: {s['motivation']}",
                  f"- Hypothesis: {s['statement']} Tested direction: {r.get('tested_direction') or '-'} "
                  f"(source: {s.get('direction_source') or '-'}; prior expectation: {s.get('prior_expectation') or '-'})",
                  f"- Null hypothesis: {s['null_hypothesis']}",
                  f"- Variables: {', '.join(s['variables']) or '-'}; data requirements: {', '.join(s['data_requirements'])}",
                  f"- Measurement: {s['measurement']}",
                  f"- Parameters: `{json.dumps(s['params'], sort_keys=True)}`; builder `{s['builder'] or '-'}`",
                  f"- Sample requirements: {s['sample_requirements'] or '-'}; sensitivity variants: "
                  f"{len(s['sensitivity']) or 'horizon neighbours' if s['kind'] == 'EVENT' else len(s['sensitivity'])}",
                  "- Validation: discovery_validation.v1 (discovery 50% / confirmation 20% / holdout 30%, Bonferroni over "
                  "all testable hypotheses, retention, walk-forward, calendar years, sensitivity, symmetry)",
                  f"- Discovery statistics: `{json.dumps(s.get('discovery'), sort_keys=True, default=str)[:600]}`"]
            if b:
                L.append("- Results: " + "; ".join(
                    f"{p.lower()} n={b[p]['n']}, effect {_f(_eff(r, p), 5)}, p={_f(b[p].get('p'), 4)}"
                    + (f", gross {_f(b[p].get('gross_mean'), 4)}%, net {_f(b[p].get('net_mean'), 4)}%"
                       if r["kind"] == "EVENT" else "") for p in ("DISCOVERY", "CONFIRMATION", "HOLDOUT")))
            L += [f"- Checks: " + ("; ".join(f"{c['name']} {'PASS' if c['passed'] else 'FAIL'} ({c['detail']})"
                                             for c in r["checks"]) or "-"),
                  f"- Status reasons: {'; '.join(r['reasons'])}",
                  f"- Explanation: {r['explanation']}",
                  f"- Fingerprint: `{s['fingerprint']}`; registered {s['registered_at']}", ""]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab-db", default=str(DEFAULT_DB_PATH))
    ap.add_argument("--discovery-db", default=None)
    ap.add_argument("--reports-dir", default=str(REPO / "data" / "historical_intelligence" / "reports"))
    ap.add_argument("--docs-dir", default=str(REPO / "docs" / "research"))
    ap.add_argument("--no-repro", action="store_true")
    args = ap.parse_args()

    gate = read_gate()
    if gate.mode != "DISABLED" or REAL_EXECUTION_AVAILABLE or order_mutation_enabled():
        _log(f"ABORT: unexpected safety state gate={gate.mode} real={REAL_EXECUTION_AVAILABLE}")
        return 2
    t0 = time.time()
    sha = _sha256(CSV_PATH)
    lab = HistoricalIntelligenceService(args.lab_db)
    info = lab.store.dataset(DATASET_ID)
    if info is None:
        _log(f"STOP: dataset {DATASET_ID} is not registered in {args.lab_db}")
        return 3
    perm = evaluate_permission(lab.store.latest_permission(HISTORICAL_CSV_SOURCE_ID), HISTORICAL_CSV_SOURCE_ID)
    if not perm.allowed:
        _log(f"STOP: permission not authorised: {perm.reasons}")
        return 3
    sha_ok = sha == info.file_sha256 == EXPECTED["file_sha256"] and info.content_hash == EXPECTED["content_hash"]
    if not sha_ok:
        _log("STOP: dataset fingerprint mismatch (file or content hash changed); M3.2 evidence would be STALE")
        return 4
    qa = lab.assess(DATASET_ID)
    candles = list(qa.clean_candles)
    frame = MarketFrame.from_candles(candles)
    if len(candles) != EXPECTED["clean_candles"] or frame.S != EXPECTED["sessions"]:
        _log(f"STOP: clean candles {len(candles)} / sessions {frame.S} differ from the registered M3.2 figures")
        return 4
    _log(f"dataset verified: sha256 ok, {len(candles):,} clean candles, {frame.S:,} sessions ({time.time() - t0:.1f}s)")

    desk_value, desk_basis = order_value_from_desk_config(DESK_CONFIG)
    model = ApprovedCostModel(order_value_inr=ORDER_VALUE_INR, order_value_basis=ORDER_BASIS)
    t1 = time.time()
    events = m32_events(candles, frame)
    _log(f"M3.2 pattern events mapped: { {k: len(v) for k, v in events.items()} } ({time.time() - t1:.1f}s)")

    dataset = {"dataset_id": DATASET_ID, "partition": info.partition, "file_sha256": info.file_sha256,
               "content_hash": info.content_hash, "quality_report_hash": qa.report.report_hash,
               "source_id": info.source_id, "permission_status": perm.status}
    disc_db = Path(args.discovery_db) if args.discovery_db else Path(args.lab_db).with_name("historical_discovery.sqlite")
    store = DiscoveryStore(disc_db)
    engine = DiscoveryEngine(store)
    config = DiscoveryRunConfig()
    t1 = time.time()
    rep = engine.run(frame, dataset=dataset, cost_model=model, config=config, m32_events=events, publish=True,
                     progress=lambda m: _log(m))
    _log(f"run {rep.run_id}: published={rep.published} duplicate_of={rep.duplicate_of} m={rep.m} "
         f"status={rep.status_counts} ({time.time() - t1:.1f}s)")
    repro_hash = repro_match = None
    if not args.no_repro:
        t1 = time.time()
        again = DiscoveryEngine(None).run(frame, dataset=dataset, cost_model=model, config=config, m32_events=events,
                                          publish=False)
        repro_hash, repro_match = again.results_hash, again.results_hash == rep.results_hash
        _log(f"reproducibility re-run: match={repro_match} ({time.time() - t1:.1f}s)")

    from src.historical_intelligence.discovery.evaluation import Periods

    periods = Periods.for_sessions(frame.S, config.validation)
    cross = m32_crosscheck(frame, events, model, periods)
    regs = store.registrations(rep.duplicate_of or rep.run_id)
    meta = {"generated_at": _now(), "dataset_id": DATASET_ID, "file_sha256": sha, "sha_verified": sha_ok,
            "content_hash": info.content_hash, "quality_report_hash": qa.report.report_hash, "repro_hash": repro_hash,
            "repro_match": repro_match, "cost": model.describe(), "desk_max_exposure": desk_value,
            "desk_basis": desk_basis, "autonomous": sum(1 for r in rep.results if r["origin"] != "PRE_SPECIFIED"),
            "discovery_db": str(disc_db), "gate_mode": gate.mode, "m32_run": "R-67f9cff13bcf"}
    reports = Path(args.reports_dir)
    reports.mkdir(parents=True, exist_ok=True)
    payload = {"meta": meta, "run_id": rep.run_id, "published": rep.published, "duplicate_of": rep.duplicate_of,
               "config_fingerprint": rep.config_fingerprint, "registry_fingerprint": rep.registry_fingerprint,
               "results_hash": rep.results_hash, "m": rep.m, "adjusted_alpha": rep.adjusted_alpha,
               "periods": rep.periods, "status_counts": rep.status_counts, "frame": rep.frame,
               "results": rep.results, "screening": rep.screening, "descriptive": rep.descriptive,
               "m32_crosscheck": cross, "registrations": regs}
    (reports / "m3_3_discovery_results.json").write_text(json.dumps(payload, indent=1, default=str), encoding="utf-8")
    docs = Path(args.docs_dir)
    write_report(rep, meta, cross, docs / "M3_3_HISTORICAL_DISCOVERY_REPORT.md")
    write_catalogue(rep, regs, docs / "M3_3_HYPOTHESIS_CATALOGUE.md")
    mism = [c for c in cross if c["m32_n"] != c["m33_n"] or c["m32_net_mean"] != c["m33_net_mean"]]
    _log(f"M3.2 cross-check: {len(cross)} cells, {len(mism)} differ; total {time.time() - t0:.1f}s")
    _log(f"done: {rep.status_counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
