"""QORVEX M3.4: forward validation, volatility intelligence and previous-session level research.

Research only, on the registered genuine NIFTY 50 5-minute dataset (source CSV hashed, never modified).
Reads the M3.3 discovery store read-only (frozen definitions of the VALIDATED hypotheses). Writes only
the separate M3.4 store data/historical_intelligence/historical_m34_research.sqlite, a JSON report under
data/historical_intelligence/reports/ and generated markdown under docs/research/. It never writes the
M3.2 evidence store, the M3.3 discovery store, the owner risk configuration, the live evidence gate,
PostgreSQL, the collector, the engine or any broker state, and it retrieves no market data.

Usage:
    .venv\\Scripts\\python.exe scripts\\run_m3_4_research.py            # full run (idempotent)
    .venv\\Scripts\\python.exe scripts\\run_m3_4_research.py --no-repro # skip the verification re-run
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
from src.historical_intelligence.cost_model import ApprovedCostModel  # noqa: E402
from src.historical_intelligence.discovery.engine import DISCOVERY_LIMITATIONS, DiscoveryEngine  # noqa: E402
from src.historical_intelligence.discovery.evaluation import DiscoveryValidationConfig, Periods  # noqa: E402
from src.historical_intelligence.discovery.forward import (  # noqa: E402
    blocked_report,
    frozen_family,
    frozen_reproduction,
)
from src.historical_intelligence.discovery.frame import MarketFrame  # noqa: E402
from src.historical_intelligence.discovery.hypotheses import DOMAINS  # noqa: E402
from src.historical_intelligence.discovery.levels import NORM_DESCRIPTIONS, LevelPolicy  # noqa: E402
from src.historical_intelligence.discovery.m34 import M34_LIMITATIONS, M34Program  # noqa: E402
from src.historical_intelligence.discovery.store import DiscoveryStore  # noqa: E402
from src.historical_intelligence.models import PARTITION_SYNTHETIC  # noqa: E402
from src.historical_intelligence.permissions import HISTORICAL_CSV_SOURCE_ID, evaluate_permission  # noqa: E402
from src.historical_intelligence.service import DEFAULT_DB_PATH, HistoricalIntelligenceService  # noqa: E402

CSV_PATH = REPO / "research" / "candidate_datasets" / "NIFTY 50_5minute.csv"
DATASET_ID = "NIFTY50_5M_HISTORICAL_CSV:v0001"
EXPECTED = {"file_sha256": "48c3a7b0044fa1158696d7efdc7b6762d4ffb1f562244226fa71819facc67362",
            "content_hash": "2d7f55fc42630414b5dda3c6ab19d4be274696123ee40328cf2146a3a355325f",
            "clean_candles": 203175, "sessions": 2709}
M33_RUN = "D-6e0a4a2c207e"
M33_RESULTS_HASH = "20603cd9a010d3b67217f9c70748f1435ff570a52d681d0047368da78252071d"
ORDER_VALUE_INR = 10_000.0
ORDER_BASIS = ("Owner-approved M3.4 research order value INR 10,000 (slippage 0.1% per side; transaction cost "
               "max(INR 20, 0.01%) per order); underlying-index research assumption, not options costs")
M34_DOMAINS = {k: v for k, v in DOMAINS.items() if k in "LMV"}
# Read-only coverage check of the operational database made during M3.4 inspection (SELECT with the session
# set READ ONLY; no rows were extracted or registered). Recorded here as an observation, not re-queried.
OPERATIONAL_DB_OBSERVATION = {
    "observed_at": "2026-12-22 (M3.4 inspection, read-only SELECT)",
    "table": "market_bars (operational collector database)",
    "rows_after_2026_01_21": {"NIFTY 5m kite_historical": 450, "NIFTY 1m kite_historical": 2250},
    "first_bar": "2026-12-14 09:15 IST", "last_bar": "2026-12-21 15:25 IST", "sessions": 6,
    "gap": "no genuine NIFTY data exists anywhere locally for 2026-01-22 .. 2026-12-11",
    "not_used_because": ["not registered in the Historical Intelligence lab (no provenance / quality report / "
                         "research permission for collector-derived broker data)",
                         "6 sessions is below every frozen minimum (events 20, relations 100 observations "
                         "after the frozen sampling rules), so all 17 would be INSUFFICIENT_DATA",
                         "filling the gap would require broker data retrieval, which needs separate owner approval"],
}
THEMES = {
    "PERSISTENCE_AND_CLUSTERING": ("B01", "B02", "B05", "B09", "C14", "F01", "F04"),
    "TIME_OF_DAY_STRUCTURE": ("AUTO-S7-01", "AUTO-S7-02", "AUTO-S7-03", "C10", "C13"),
    "COMPRESSION_THEN_EXPANSION": ("B06", "C09"),
    "DIRECTIONAL_OR_ASYMMETRY": ("I03", "C05", "I05"),
}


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
    out = ["| " + " | ".join(h.replace(" | ", " given ") for h in header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c).replace("|", "/") for c in r) + " |" for r in rows]
    return out


def _blk(r, period):
    return ((r.get("raw") or {}).get("blocks") or {}).get(period) or {}


def _eff(r, period):
    b = _blk(r, period)
    return b.get("mean") if r["kind"] == "EVENT" else b.get("effect")


HYP_HEAD = ["ID", "Hypothesis", "Tested direction", "Status", "Disc. effect", "Conf. effect", "Holdout effect",
            "Holdout n", "Holdout p", "BH q", "Net/trade (holdout)", "Economic verdict"]


def _hyp_row(r):
    h = _blk(r, "HOLDOUT")
    return [r["hypothesis_id"], r["title"], r.get("tested_direction") or "-", r["status"], _f(_eff(r, "DISCOVERY")),
            _f(_eff(r, "CONFIRMATION")), _f(_eff(r, "HOLDOUT")), _f(h.get("n")), _f(h.get("p"), 3), _f(r.get("bh_q"), 3),
            _f(h.get("net_mean")) if r["kind"] == "EVENT" else "n/a", r["economic_verdict"]]


def _hyp_table(results, pred) -> list[str]:
    rows = [_hyp_row(r) for r in sorted(results, key=lambda r: r["hypothesis_id"]) if pred(r)]
    return _table(HYP_HEAD, rows) if rows else ["(none)"]


# ---------------------------------------------------------------------- report sections


def _sec_forward(fw, repro) -> list[str]:
    L = ["## 2. Forward validation of the 17 M3.3 VALIDATED hypotheses", ""]
    if fw.get("blocked"):
        inv = fw["data_inventory"]
        L += [f"**Status: BLOCKED — NOT_TESTED.** {fw['reason']}", "",
              "Data inventory (genuine NIFTY data after the original dataset's final observation):", ""]
        for k, v in inv.items():
            L.append(f"- **{k}**: {json.dumps(v, default=str) if not isinstance(v, str) else v}")
        L.append("")
    L += ["Frozen definitions were read from the M3.3 registration records of run "
          f"`{M33_RUN}` (read-only) and each reproduces its registered fingerprint. Re-evaluating every frozen "
          "definition on the original holdout reproduces the published holdout sample size and effect, which proves "
          "the frozen family is exactly what was validated. Historical VALIDATED status is unchanged and separate "
          "from forward confirmation.", ""]
    rp = {r["hypothesis_id"]: r for r in repro}
    rows = [[r["hypothesis_id"], r.get("title") or "-", _f(r.get("fingerprint_verified")),
             _f(rp.get(r["hypothesis_id"], {}).get("match")), _f(r.get("historical_holdout_effect")),
             r.get("historical_status") or "-", r["forward_status"]] for r in fw["results"]]
    L += _table(["ID", "Hypothesis", "Fingerprint verified", "Holdout reproduced", "M3.3 holdout effect",
                 "Historical status", "Forward status"], rows) + [""]
    L += [f"Forward family: m = {fw['m_forward']}, Bonferroni alpha/m = {_f(fw['adjusted_alpha'], 5)}; classification "
          "rules in `forward.py` (FORWARD_CONFIRMED / WEAKENED / REVERSED / INSUFFICIENT_DATA / NOT_TESTED).", ""]
    return L


def _sec_vol(rep, d, fam) -> list[str]:
    R = rep.results
    L = ["## 3. Volatility intelligence", "", "### 3.1 The 17 M3.3 findings mapped to volatility themes", ""]
    by = {x["hypothesis_id"]: x for x in fam}
    rows = [[theme, ", ".join(ids), "; ".join(by[i]["title"] for i in ids if i in by)] for theme, ids in THEMES.items()]
    L += _table(["Theme", "Hypotheses", "Titles"], rows) + [
        "", "14 of the 17 are statements about volatility structure (persistence, clustering, time-of-day shape, "
        "compression then expansion); only I03 (overnight drift) and C05 (first-hour bias) are directional, and I05 is "
        "an excursion asymmetry.", ""]
    fc = d["volatility_forecasts"]
    L += ["### 3.2 Forecast evaluation (holdout, log-range squared error)", "",
          "Out-of-sample R² is 1 - MSE(model) / MSE(baseline). Bias = mean(forecast - realised) in log units "
          "(positive = over-forecast).", ""]
    for w, res in fc.items():
        rows = []
        for m, mm in res["models"].items():
            h = mm["periods"]["HOLDOUT"]
            c = mm["periods"]["CONFIRMATION"]
            rows.append([m, _f(h.get("n")), _f(h.get("mse")), _f(h.get("mae")), _f(h.get("bias"), 3), _f(h.get("corr"), 3),
                         _f(h.get("oos_r2_vs_seasonal"), 3), _f(h.get("oos_r2_vs_persist"), 3),
                         _f(c.get("oos_r2_vs_seasonal"), 3), _f(h.get("mape_range"), 3)])
        L += [f"**Window {w}**", ""] + _table(["Model", "Holdout n", "MSE", "MAE", "Bias", "Corr", "R² vs SEASONAL",
                                                "R² vs PERSIST", "Confirmation R² vs SEASONAL", "Range MAPE"], rows) + [""]
    yrs = sorted({y for res in fc.values() for y in res["models"]["HAR"]["years"]})
    rows = []
    for w, res in fc.items():
        for m in ("HAR", "ATR"):
            rows.append([w, m] + [_f(res["models"][m]["years"].get(y, {}).get("oos_r2_vs_seasonal"), 2) for y in yrs])
    L += ["**R² versus the seasonal baseline by calendar year (all periods; 2015-2020 includes the fitting data)**",
          ""] + _table(["Window", "Model"] + [str(y) for y in yrs], rows) + [""]
    rows = []
    for w, res in fc.items():
        for m in ("HAR", "ATR", "EWMA"):
            rg = res["models"][m]["holdout_regimes"]
            rows.append([w, m] + [f"{_f(rg[r].get('oos_r2_vs_seasonal'), 3)} / {_f(rg[r].get('bias'), 3)}"
                                  for r in ("LOW", "MID", "HIGH")])
    L += ["**Holdout R² vs SEASONAL / bias by volatility regime**", ""] + _table(
        ["Window", "Model", "LOW", "MID", "HIGH"], rows) + [""]
    mc = d["volatility_measures"]
    rows = [[n, _f(r["DISCOVERY"].get("oos_r2_vs_seasonal"), 3), _f(r["CONFIRMATION"].get("oos_r2_vs_seasonal"), 3),
             _f(r["HOLDOUT"].get("oos_r2_vs_seasonal"), 3), _f(r["HOLDOUT"].get("corr"), 3)]
            for n, r in sorted(mc["measures"].items(), key=lambda kv: -(kv[1]["HOLDOUT"].get("oos_r2_vs_seasonal") or -9))]
    L += [f"### 3.3 Which current measure best predicts the next {mc['window']} range? (each alone + seasonal profile)",
          ""] + _table(["Measure", "Discovery R²", "Confirmation R²", "Holdout R²", "Holdout corr"], rows) + [""]
    L += ["### 3.4 Forecast hypotheses (Bonferroni family of the whole M3.4 run)", ""]
    L += _hyp_table(R, lambda r: r["hypothesis_id"].startswith("VF")) + [""]
    L += ["### 3.5 Expansion and contraction beyond the forecast", "",
          "Residual = realised minus HAR-forecast log range of the next 60 minutes after the condition bar.", ""]
    vc = d["volatility_conditions"]["conditions"]
    rows = [[c, _f(v["ALL"]["n"]), _f(v["DISCOVERY"]["resid_vs_har_mean"], 3), _f(v["CONFIRMATION"]["resid_vs_har_mean"], 3),
             _f(v["HOLDOUT"]["resid_vs_har_mean"], 3), _f(v["HOLDOUT"]["resid_vs_seasonal_mean"], 3)]
            for c, v in vc.items()]
    L += _table(["Condition", "n (all)", "Disc. resid vs HAR", "Conf. resid vs HAR", "Holdout resid vs HAR",
                 "Holdout resid vs time-of-day"], rows) + [""]
    L += _hyp_table(R, lambda r: r["hypothesis_id"].startswith("VC")) + [""]
    ap = d["volatility_applications"]
    iv = ap["interval_80pct"]
    L += ["### 3.6 Risk applications (research evidence only; nothing live is changed)", "",
          f"- **Expected range (80% interval from discovery HAR residual quantiles {[round(x, 3) for x in iv['residual_quantiles_discovery']]})**: "
          f"coverage discovery {_f(iv['coverage']['DISCOVERY'], 3)}, confirmation {_f(iv['coverage']['CONFIRMATION'], 3)}, "
          f"holdout {_f(iv['coverage']['HOLDOUT'], 3)}; holdout by regime "
          f"{ {k: round(v, 3) if v is not None else None for k, v in iv['holdout_coverage_by_regime'].items()} }.",
          f"- **Volatility warning (forecast in discovery top decile → realised top decile)**: "
          + "; ".join(f"{k}: precision {_f(v['precision'], 3)}, recall {_f(v['recall'], 3)}, base rate {_f(v['base_rate'], 3)}"
                      for k, v in ap["warning_top_decile"].items()) + ".",
          "- **Cost coverage / avoidance** — probability that the next 60-minute range is at least the "
          f"{ap['cost_coverage_by_forecast_quintile']['round_trip_cost_pct']}% round-trip cost, by forecast quintile: "
          + "; ".join(f"{k}: " + ", ".join(f"{q} {_f(p, 3)}" for q, p in v.items())
                      for k, v in ap["cost_coverage_by_forecast_quintile"]["probability_range_at_least_cost"].items()) + ".",
          f"- **Sizing** — holdout std of the 60-minute move by regime: raw {ap['sizing']['raw_move_std_by_regime']} "
          f"(max/min {_f(ap['sizing']['raw_move_max_min_ratio'], 3)}); divided by the forecast range "
          f"{ap['sizing']['scaled_move_std_by_regime']} (max/min {_f(ap['sizing']['scaled_move_max_min_ratio'], 3)}).",
          f"- **Adaptive stops** — fixed {ap['stops']['fixed_stop_pct']}% stop vs "
          f"{_f(ap['stops']['adaptive_multiple_of_forecast_range'], 3)} x forecast range (same discovery hit rate "
          f"{_f(ap['stops']['discovery_hit_rate_fixed'], 3)}): holdout hit rate by regime fixed "
          f"{ap['stops']['holdout_hit_rate_by_regime_fixed']} vs adaptive {ap['stops']['holdout_hit_rate_by_regime_adaptive']}; "
          f"year-to-year std fixed {_f(ap['stops']['hit_rate_year_std_fixed'], 3)} vs adaptive "
          f"{_f(ap['stops']['hit_rate_year_std_adaptive'], 3)}.", ""]
    return L


def _sec_method(d) -> list[str]:
    m = d["level_methodology"]
    pol = m["primary_policy"]
    L = ["## 4. Previous-session level methodology (levels.m34.v1)", "",
         "- PDH / PDL = high / low of the previous complete regular session; PD_MID = (PDH + PDL) / 2 — an arithmetic "
         "midpoint, not VWAP, POC or any volume-weighted value (the data has no volume).",
         "- Session eligibility (counts): " + ", ".join(f"{k} {v}" for k, v in m["eligibility"].items()) + ".",
         f"- Abnormal sessions that make the following session ineligible: {', '.join(m['abnormal_dates'])}.",
         f"- Primary policy: normalisation unit {NORM_DESCRIPTIONS[pol['norm']]}; touch tolerance {pol['tau_touch']}u; "
         f"breakout close beyond {pol['tau_break']}u; acceptance = {pol['accept_bars']} further closes beyond; failure "
         f"window {pol['fail_window']} bars; touch-episode reset {pol['reset_units']}u; at-level opening band "
         f"{pol['open_band']}u.",
         "- Definitions (decision at the deciding bar's close, entries at the next open): TOUCH, REJECTION, SWEEP, CROSS, "
         "BREAKOUT, ACCEPTANCE, FAILED_BREAKOUT, RETEST (HOLD/FAIL), RECLAIM — full text in `levels.py`.",
         "- A wick through the level is a SWEEP/CROSS; only a CLOSE beyond the level by 0.25u is a BREAKOUT.",
         f"- Placebo control: the same scanner on placebo levels at {m['placebo_distances_units']} u from the open "
         "(both sides). " + m["baseline_conditioning"]["session_quantities"] + " for session quantities; "
         + m["baseline_conditioning"]["conditional_quantities"] + " for conditional quantities. All baselines are "
         "fitted on discovery sessions only.",
         "- Normalisations (robustness): " + "; ".join(f"{k}: {v}" for k, v in NORM_DESCRIPTIONS.items()) + ".",
         "- Opening classes (counts): " + ", ".join(f"{k} {v}" for k, v in m["open_classes"].items()) + ".",
         "- Previous-range classes (causal rank of the previous range among the 250 before it; cuts "
         f"{m['range_class_cuts']}): " + ", ".join(f"{k} {v}" for k, v in m["range_classes"].items()) + ".",
         "- Sweeps and liquidity-trap labels are price-action proxies only, not evidence of stop orders, liquidity "
         "pools or institutional activity.", ""]
    return L


def _level_section(title, num, d, R, approaches, prefix_pred) -> list[str]:
    L = [f"## {num}. {title}", ""]
    lv = d["levels"]
    for ap in approaches:
        t = lv[ap]
        rows = []
        for pn in ("DISCOVERY", "CONFIRMATION", "HOLDOUT", "ALL"):
            x = t["periods"][pn]
            rows.append([pn, _f(x["sessions"]), _f(x["reached"], 3), _f(x["first_touch_bar_median"], 1),
                         _f(x["reject_first_given_touch"], 3), _f(x["sweep_first_given_touch"], 3), _f(x["breakout_rate"], 3),
                         _f(x["accept_given_breakout"], 3), _f(x["fail_given_breakout"], 3),
                         _f(x["retest_hold_given_retest"], 3), _f(x["reclaim_given_fail"], 3), _f(x["close_beyond"], 3),
                         _f(x["resolution_bars_median"], 1)])
        L += [f"### {ap}", ""] + _table(["Period", "Sessions", "Reached", "First-touch bar (median)", "Reject | touch",
                                         "Sweep | touch", "Breakout", "Accept | breakout", "Fail | breakout",
                                         "Retest hold", "Reclaim | fail", "Close beyond", "Bars to resolve"], rows) + [""]
        rows = []
        for q, v in t["placebo_adjusted"].items():
            rows.append([q] + [f"{_f(v[p]['observed'], 3)} vs {_f(v[p]['placebo_expected'], 3)} (n {v[p]['n']})"
                               for p in ("DISCOVERY", "CONFIRMATION", "HOLDOUT")])
        L += ["Observed versus placebo-level expectation:", ""] + _table(["Quantity", "Discovery", "Confirmation",
                                                                          "Holdout"], rows) + [""]
        rows = []
        for ev, v in t["excursions_12_bars"].items():
            a, h = v.get("ALL", {}), v.get("HOLDOUT", {})
            rows.append([ev, _f(a.get("n")), _f(a.get("mfe_median_units"), 2), _f(a.get("mae_median_units"), 2),
                         _f(a.get("fwd_return_mean_pct_continuation"), 4), _f(h.get("fwd_return_mean_pct_continuation"), 4),
                         _f(h.get("fwd_positive_rate"), 3)])
        L += ["Next 12 bars after each event (oriented: positive = continuation through the level; MFE/MAE in units u):",
              ""] + _table(["Event", "n", "MFE median", "MAE median", "Mean fwd return % (all)", "Holdout mean %",
                            "Holdout share > 0"], rows) + [""]
        cond = t["touch_conditions"]
        for name, c in cond.items():
            L.append(f"- Rejection | first touch by {name} tercile (discovery cut-offs {[round(x, 2) for x in c['cutoffs_discovery']]}): "
                     + ", ".join(f"{k} {_f(v, 3)} (n {c['n_by_tercile'][k]})" for k, v in c["reject_rate_by_tercile_all"].items()))
        w = t["wick_vs_close"]
        L += [f"- First touches {w['first_touch_total']}: closed beyond on the touch bar {w['close_beyond_on_touch_bar']}, "
              f"wick beyond and closed back (sweep) {w['wick_beyond_close_back_sweep']}, touched without trading beyond "
              f"{w['touch_without_trading_beyond']}.", ""]
    L += ["Hypothesis results:", ""] + _hyp_table(R, prefix_pred) + [""]
    return L


def _sec_opening(d, R) -> list[str]:
    oc = d["opening_classes"]
    L = ["## 8. Opening position relative to the previous range", "", f"Near-level tolerance band: {oc['tolerance_band']}.", ""]
    for pn in ("ALL", "HOLDOUT"):
        rows = []
        for cls, v in oc["classes"].items():
            x = v[pn]
            if not x.get("sessions"):
                continue
            cl = x["close_location"]
            rows.append([cls, _f(x["sessions"]), _f(x["reach_PDH"], 3), _f(x["reach_MID"], 3), _f(x["reach_PDL"], 3),
                         _f(x["bars_to_PDH_median"], 0), _f(x["bars_to_MID_median"], 0), _f(x["bars_to_PDL_median"], 0),
                         f"{_f(cl['ABOVE_PDH'], 2)}/{_f(cl['PDH_TO_MID'], 2)}/{_f(cl['MID_TO_PDL'], 2)}/{_f(cl['BELOW_PDL'], 2)}",
                         _f(x["oc_return_mean_pct"], 4), _f(x["first_hour_return_mean_pct"], 4), _f(x["gap_abs_median_pct"], 3),
                         _f(x["range_pct_median"], 3), _f(x["max_up_from_open_median_units"], 1),
                         _f(x["max_down_from_open_median_units"], 1)])
        L += [f"**{pn}**", ""] + _table(["Class", "Sessions", "Reach PDH", "Reach MID", "Reach PDL", "Bars to PDH",
                                         "Bars to MID", "Bars to PDL", "Close above PDH / PDH-MID / MID-PDL / below PDL",
                                         "O-C return %", "First-hour %", "|Gap| median %", "Range median %",
                                         "Max up (u)", "Max down (u)"], rows) + [""]
    L += _hyp_table(R, lambda r: r["hypothesis_id"].startswith("MO")) + [""]
    return L


def _sec_false_breakouts(d, R) -> list[str]:
    L = ["## 9. False breakouts, sweeps and liquidity-trap proxies", "",
         "Price-action proxies only. A SWEEP is a touch bar whose extreme trades beyond the level by >= 0.25u and closes "
         "back on the opening side; a FAILED_BREAKOUT is a close beyond by >= 0.25u followed by a close back within 6 bars.", ""]
    rows = []
    for ap, t in d["levels"].items():
        a = t["periods"]["ALL"]
        e = t["excursions_12_bars"]
        rows.append([ap, _f(a["sweep_first_given_touch"], 3), _f(a["fail_given_breakout"], 3),
                     _f(t["placebo_adjusted"]["SWEEP_FIRST"]["HOLDOUT"]["observed"], 3),
                     _f(t["placebo_adjusted"]["SWEEP_FIRST"]["HOLDOUT"]["placebo_expected"], 3),
                     _f(t["placebo_adjusted"]["FAIL"]["HOLDOUT"]["observed"], 3),
                     _f(t["placebo_adjusted"]["FAIL"]["HOLDOUT"]["placebo_expected"], 3),
                     _f(e["SWEEP_FIRST"].get("ALL", {}).get("fwd_return_mean_pct_continuation"), 4),
                     _f(e["FAILED_BREAKOUT"].get("ALL", {}).get("fwd_return_mean_pct_continuation"), 4)])
    L += _table(["Approach", "Sweep | touch (all)", "Fail | breakout (all)", "Holdout sweep", "Placebo sweep",
                 "Holdout fail", "Placebo fail", "Fwd % after sweep (12 bars, continuation sign)",
                 "Fwd % after failed breakout"], rows) + [""]
    L += _hyp_table(R, lambda r: r.get("raw", {}).get("extra") is None and any(
        k in r["title"] for k in ("sweep", "failed breakout", "failure rate", "reclaim"))) + [""]
    return L


def _sec_touch(d, R) -> list[str]:
    L = ["## 10. Repeated touches and level memory", ""]
    rows = []
    for ap, t in d["levels"].items():
        for k, v in t["touch_number"].items():
            rows.append([ap, k, _f(v["n"]), _f(v["reject_rate"], 3), _f(v["placebo_expected"], 3),
                         str([round(x, 3) for x in v["reject_ci"]]) if v["reject_ci"] else "-"])
    L += _table(["Approach", "Touch #", "n", "Rejection rate", "Placebo expectation (same touch #)", "95% CI"], rows) + [""]
    L += _hyp_table(R, lambda r: r["hypothesis_id"].startswith("LT") or r["event_kind"] in ("TOUCH_2", "TOUCH_3P")) + [""]
    return L


def _sec_range(d, R) -> list[str]:
    rc = d["range_classes"]
    L = ["## 11. Previous-session range classes", "", f"Cuts {rc['cuts']} of the causal rank among the previous "
         f"{rc['rank_window_sessions']} sessions.", ""]
    rows = []
    for cls, v in rc["classes"].items():
        for pn in ("ALL", "HOLDOUT"):
            x = v[pn]
            rows.append([cls, pn, _f(x["sessions"]), _f(x["log_range_ratio_mean"], 3)]
                        + [f"{_f(x[ap]['reach'], 3)} / {_f(x[ap]['reject_first_given_touch'], 3)} / "
                           f"{_f(x[ap]['accept_given_breakout'], 3)}" for ap in ("PDH_FROM_BELOW", "PDL_FROM_ABOVE", "MID")])
    L += _table(["Class", "Period", "Sessions", "log(range / 20-session mean)", "PDH reach / reject / accept",
                 "PDL reach / reject / accept", "MID reach / reject / accept"], rows) + [""]
    L += _hyp_table(R, lambda r: r["hypothesis_id"].startswith("MR")) + [""]
    return L


def _sec_interactions(rep, R) -> list[str]:
    sc = rep.screening
    elig = [c for c in sc if c["reason"] != "below |z| / n / lift screen"]
    top = sorted((c for c in sc if c.get("z") is not None and c["n"] >= 60), key=lambda c: -abs(c["z"]))[:12]
    L = ["## 12. Interactions", "",
         f"Pre-specified interactions (6) plus the autonomous S8 scanner: {len(sc)} level-event x context cells screened "
         f"on DISCOVERY data only (screen: n >= 60, |z| >= 3, lift >= 1.5 versus the event alone; top 8 promoted). "
         f"{len(elig)} passed the screen; {sum(c['promoted'] for c in sc)} promoted. Every cell is in the screening log.", "",
         "Strongest discovery cells (n >= 60), whether promoted or not:", ""]
    L += _table(["Cell", "n", "Mean (oriented) %", "z", "Lift", "Promoted"],
                [[c["key"], _f(c["n"]), _f(c["mean"], 4), _f(c["z"], 2), _f(c["extra"].get("lift"), 2), _f(c["promoted"])]
                 for c in top]) + [""]
    L += _hyp_table(R, lambda r: r["hypothesis_id"].startswith("MI") or r["hypothesis_id"].startswith("AUTO-S8")) + [""]
    return L


def _sec_sequences(d, R) -> list[str]:
    sq = d["sequences"]
    L = ["## 13. Level-visit sequences", "", sq["note"], ""]
    rows = [[k, _f(v), _f(sq["frequency"]["HOLDOUT"].get(k, 0))] for k, v in list(sq["frequency"]["ALL"].items())[:16]]
    L += _table(["Sequence", "Sessions (all)", "Sessions (holdout)"], rows) + [""]
    rows = []
    for k, v in sq["sequences"].items():
        cl = v["close_location"]
        rows.append([k, _f(v["sessions"]), _f(v["oc_return_mean_pct"], 4), _f(v["range_ratio_median"], 3),
                     _f(v["completion_bar_median"], 0),
                     f"{_f(cl['ABOVE_PDH'], 2)}/{_f(cl['PDH_TO_MID'], 2)}/{_f(cl['MID_TO_PDL'], 2)}/{_f(cl['BELOW_PDL'], 2)}"])
    L += _table(["Sequence", "Sessions", "O-C return %", "Range ratio (median)", "Completion bar (median)",
                 "Close above PDH / PDH-MID / MID-PDL / below PDL"], rows) + [""]
    rows = [[k] + [f"{_f(v[p]['observed'], 3)} vs {_f(v[p]['baseline'], 3)} (n {v[p]['n']})"
                   for p in ("DISCOVERY", "CONFIRMATION", "HOLDOUT")] for k, v in sq["next_level"].items()]
    L += ["Probability of reaching the next level versus a distance- and remaining-time-matched baseline:", ""]
    L += _table(["Sequence", "Discovery", "Confirmation", "Holdout"], rows) + [""]
    L += _hyp_table(R, lambda r: r["hypothesis_id"].startswith("MS")) + [""]
    return L


def _sec_audit(rep) -> list[str]:
    R = rep.results
    hp = [(_blk(r, "HOLDOUT").get("p")) for r in R]
    nominal = sum(1 for p in hp if p is not None and p <= 0.05)
    qs = [r.get("bh_q") for r in R if r.get("bh_q") is not None]
    L = ["## 15. Multiple-testing and overfitting audit", "",
         f"- Family: every testable hypothesis registered in the M3.4 run, m = {rep.m}; Bonferroni alpha/m = "
         f"{_f(rep.adjusted_alpha, 6)} for VALIDATED. The S8 scanner screened {len(rep.screening)} further cells on "
         "discovery data only (logged, never tested on later data unless promoted).",
         f"- Holdout nominal p <= 0.05: {nominal} of {rep.m} (about {0.05 * rep.m:.1f} expected by chance if nothing "
         f"were real); BH q <= 0.05: {sum(1 for q in qs if q <= 0.05)}; BH q <= 0.10: {sum(1 for q in qs if q <= 0.10)}.",
         "- Directions were fixed on discovery data; confirmation and holdout were touched once per hypothesis; no "
         "threshold, tolerance or model was tuned on them. The holdout has been examined by the M3.2, M3.3 and M3.4 "
         "families, so only forward data is fully independent (currently BLOCKED).",
         "- Placebo baselines, volatility models, seasonal profiles and quantile cut-offs are fitted on discovery only.",
         "- Failed variants are recorded: every hypothesis's parameter-sensitivity variants (horizons, tolerances, "
         "normalisation) are in its result record, and rejected hypotheses stay in the catalogue.",
         f"- Status counts: {rep.status_counts}.", ""]
    return L


def _sec_costs(rep) -> list[str]:
    R = [r for r in rep.results if r["kind"] == "EVENT"]
    rows = []
    for r in sorted(R, key=lambda r: r["hypothesis_id"]):
        h = _blk(r, "HOLDOUT")
        e = h.get("economics") or {}
        rows.append([r["hypothesis_id"], r["title"][:70], r["status"], _f(h.get("n")), _f(h.get("gross_mean"), 4),
                     _f(h.get("net_mean"), 4), _f(e.get("win_rate"), 3), _f(e.get("profit_factor"), 2),
                     _f(e.get("max_drawdown_pct"), 2), _f(e.get("trades_per_year"), 1), _f(h.get("mfe_median"), 3),
                     _f(h.get("mae_median"), 3), r["economic_verdict"]])
    verdicts = Counter(r["economic_verdict"] for r in R)
    L = ["## 16. Cost-adjusted results (trade-like experiments)", "",
         "Approved research cost model on a notional INR 10,000 index position: slippage 0.1% per side and "
         "max(INR 20, 0.01%) per order — a 0.60% round trip. Index research only, not options costs. Entry at the next "
         "bar's open; exit after the stated horizon; single position.", "",
         f"Economic verdicts: {dict(verdicts)}.", ""]
    L += _table(["ID", "Event", "Status", "Holdout trades", "Gross %/trade", "Net %/trade", "Win rate (net)",
                 "Profit factor", "Max DD %", "Trades/yr", "MFE median %", "MAE median %", "Verdict"], rows) + [""]
    return L


def _sec_nontrade(rep) -> list[str]:
    R = [r for r in rep.results if r["kind"] == "RELATION" and r["status"] in ("VALIDATED", "PROMISING")]
    L = ["## 17. Non-trade predictive value", "",
         "Relations measured with predictive metrics only (no trade P&L): VALIDATED and PROMISING relations.", ""]
    L += _hyp_table(R, lambda r: True) + [""]
    return L


def _sec_norm(d) -> list[str]:
    nr = d["normalisation_robustness"]
    rows = []
    for norm, row in nr["results"].items():
        for ap, cell in row.items():
            rows.append([norm, ap] + [f"{_f(cell[q]['HOLDOUT']['observed'], 3)} ({_f(cell[q]['HOLDOUT']['difference_vs_placebo'], 3)})"
                                      for q in ("REACH", "REJECT_FIRST", "ACCEPT", "FAIL")])
    L = ["## 17b. Normalisation robustness (holdout observed rate, difference versus placebo in brackets)", ""]
    L += [f"- {k}: {v}" for k, v in nr["description"].items()] + [""]
    L += _table(["Normalisation", "Approach", "Reach", "Reject | touch", "Accept | breakout", "Fail | breakout"], rows)
    return L + [""]


def write_report(rep, meta, d, fw, repro, fam, path: Path) -> None:
    R = rep.results
    for r in R:
        r["event_kind"] = ((r.get("raw") or {}).get("extra") or {}).get("event") or (r.get("params") or {}).get("event")
    regs = {x["hypothesis_id"]: x for x in meta.get("_regs", [])}
    for r in R:
        r["event_kind"] = (regs.get(r["hypothesis_id"], {}).get("params") or {}).get("event")
    L = ["# QORVEX M3.4 — Forward validation, volatility intelligence and previous-session market structure", "",
         f"Generated {meta['generated_at']} by `scripts/run_m3_4_research.py`. Research only: nothing here is a trading "
         "signal or feeds the engine, risk, execution or the evidence gate.", "",
         "## 0. Provenance", "",
         f"- Dataset `{meta['dataset_id']}` (GENUINE), SHA-256 `{meta['file_sha256']}` (verified: {meta['sha_verified']}), "
         f"content hash `{meta['content_hash']}`, quality report `{meta['quality_report_hash']}`.",
         f"- Frame: {rep.frame['sessions']:,} complete sessions ({rep.frame['first_session']} to {rep.frame['last_session']}), "
         f"{rep.frame['candles']:,} candles.",
         "- Periods: " + "; ".join(f"{k} {v['first_session']} to {v['last_session']} ({v['sessions']} sessions)"
                                    for k, v in rep.periods.items()) + " (identical to M3.2 / M3.3).",
         f"- M3.4 run `{rep.run_id}` (published {rep.published}, duplicate of {rep.duplicate_of}); results hash "
         f"`{rep.results_hash}`; config fingerprint `{rep.config_fingerprint}`; registry fingerprint "
         f"`{rep.registry_fingerprint}`; reproducibility re-run match: {meta['repro_match']}.",
         f"- Store: `{meta['m34_db']}` (separate file). M3.3 baseline run `{M33_RUN}` and the M3.2 evidence store are "
         "read-only inputs and were not modified.", "",
         "## 1. Summary of results", "",
         f"- {len(R)} hypotheses (m = {rep.m}, Bonferroni alpha/m = {_f(rep.adjusted_alpha, 6)}); statuses "
         f"{rep.status_counts}.",
         "- By domain: " + "; ".join(f"{k} ({v}): " + str(dict(Counter(r['status'] for r in R if r['domain'] == k)))
                                     for k, v in M34_DOMAINS.items()) + ".",
         "- VALIDATED: " + (", ".join(f"{r['hypothesis_id']}" for r in R if r["status"] == "VALIDATED") or "none") + ".",
         "- PROMISING: " + (", ".join(f"{r['hypothesis_id']}" for r in R if r["status"] == "PROMISING") or "none") + ".",
         f"- Forward validation: {'BLOCKED (NOT_TESTED)' if fw.get('blocked') else fw['status_counts']}.", ""]
    L += _sec_forward(fw, repro)
    L += _sec_vol(rep, d, fam)
    L += _sec_method(d)
    L += _level_section("PDH results", 5, d, R, ("PDH_FROM_BELOW", "PDH_FROM_ABOVE"),
                        lambda r: r["domain"] == "L" and "PDH" in r["title"] and "symmetry" not in r["title"])
    L += _level_section("PDL results (and PDH/PDL symmetry)", 6, d, R, ("PDL_FROM_ABOVE", "PDL_FROM_BELOW"),
                        lambda r: r["domain"] == "L" and ("PDL" in r["title"]))
    L += _level_section("Previous-range midpoint results", 7, d, R, ("MID",),
                        lambda r: r["domain"] == "L" and "midpoint" in r["title"])
    L += _sec_opening(d, R)
    L += _sec_false_breakouts(d, R)
    L += _sec_touch(d, R)
    L += _sec_range(d, R)
    L += _sec_interactions(rep, R)
    L += _sec_sequences(d, R)
    L += ["## 14. Hypothesis catalogue", "", "See `docs/research/M3_4_HYPOTHESIS_CATALOGUE.md` (every hypothesis with its "
          "definition, variables, measurement, parameters, sample sizes, statistics, checks, limitations and status).", ""]
    L += _sec_audit(rep)
    L += _sec_costs(rep)
    L += _sec_nontrade(rep)
    L += _sec_norm(d)
    L += ["## 18. Reproducibility", "",
          f"- Results hash `{rep.results_hash}`; independent re-run hash `{meta['repro_hash']}` (match {meta['repro_match']}).",
          f"- Frozen-family reproduction on the original holdout: {sum(r['match'] for r in repro)}/{len(repro)} match the "
          "published M3.3 holdout n and effect.",
          f"- Versions: {json.dumps(meta['versions'])}.",
          "- Re-running the script with the same dataset and code reproduces the same hash and does not republish.", "",
          "## Limitations", ""] + [f"- {x}" for x in list(DISCOVERY_LIMITATIONS) + list(M34_LIMITATIONS)] + [""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L), encoding="utf-8")


def write_catalogue(rep, regs, path: Path) -> None:
    res = {r["hypothesis_id"]: r for r in rep.results}
    L = ["# QORVEX M3.4 hypothesis catalogue", "",
         f"Run `{rep.run_id}`; m = {rep.m}; Bonferroni alpha/m = {_f(rep.adjusted_alpha, 6)}. Every hypothesis was "
         "registered (definition + fingerprint) before any confirmation or holdout evaluation. Discovery period "
         f"{rep.periods['DISCOVERY']['first_session']} to {rep.periods['DISCOVERY']['last_session']}; validation periods "
         f"{rep.periods['CONFIRMATION']['first_session']} to {rep.periods['HOLDOUT']['last_session']}.", ""]
    for dk, dn in M34_DOMAINS.items():
        L += [f"## Domain {dk}: {dn}", ""]
        for s in sorted((x for x in regs if x["domain"] == dk), key=lambda x: x["hypothesis_id"]):
            r = res[s["hypothesis_id"]]
            b = (r.get("raw") or {}).get("blocks") or {}
            L += [f"### {s['hypothesis_id']} — {s['title']}", "",
                  f"- **Status**: {r['status']} ({'; '.join(r['reasons'])[:600]})",
                  f"- **Origin / kind / claim**: {s['origin']} / {s['kind']} / {s['claim']}",
                  f"- **Motivation**: {s['motivation']}", f"- **Statement**: {s['statement']}",
                  f"- **Null hypothesis**: {s['null_hypothesis']}", f"- **Measurement**: {s['measurement']}",
                  f"- **Variables**: {', '.join(s.get('variables') or [])}",
                  f"- **Parameters**: `{json.dumps(s['params'], sort_keys=True)}`; sensitivity variants: "
                  f"`{json.dumps(s.get('sensitivity') or [])}`",
                  f"- **Tested direction**: {r.get('tested_direction')} (source {r.get('direction_source')})",
                  "- **Samples (discovery / confirmation / holdout)**: "
                  + " / ".join(_f((b.get(p) or {}).get("n")) for p in ("DISCOVERY", "CONFIRMATION", "HOLDOUT")),
                  "- **Effects (discovery / confirmation / holdout)**: "
                  + " / ".join(_f(_eff(r, p)) for p in ("DISCOVERY", "CONFIRMATION", "HOLDOUT")),
                  f"- **Statistical method**: {'event mean (cluster-by-session z) and exact sign test, larger p' if r['kind'] == 'EVENT' else 'robust ' + str((r.get('raw') or {}).get('mode', '')).lower() + ' test, ' + str((r.get('raw') or {}).get('se_method', ''))}; "
                  f"holdout p {_f((b.get('HOLDOUT') or {}).get('p'), 3)}; BH q {_f(r.get('bh_q'), 3)}",
                  "- **Checks**: " + "; ".join(f"{c['name']} {'PASS' if c['passed'] else 'FAIL'}" for c in r.get("checks") or []),
                  f"- **Economic verdict**: {r['economic_verdict']}",
                  f"- **Fingerprint**: `{r['fingerprint']}`", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L), encoding="utf-8")


def _counts_ro(db_path: Path) -> dict[str, int]:
    import sqlite3
    conn = sqlite3.connect(f"file:{Path(db_path).as_posix()}?mode=ro", uri=True, timeout=5.0)
    try:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                              "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
    finally:
        conn.close()


def forward_inventory(lab, dataset_last_ts: str) -> dict:
    datasets = [{"dataset_id": d.dataset_id, "partition": d.partition, "timeframe": d.timeframe,
                 "first_timestamp": d.first_timestamp, "last_timestamp": d.last_timestamp}
                for d in lab.store.datasets()]
    later = [d for d in datasets if d["partition"] != PARTITION_SYNTHETIC and d["last_timestamp"]
             and str(d["last_timestamp"]) > dataset_last_ts]
    files = sorted(str(p.relative_to(REPO)) for p in (REPO / "research").rglob("*.csv"))
    return {"registered_lab_datasets": datasets, "registered_datasets_extending_beyond_original": later,
            "local_research_csv_files": files, "operational_database_observation": OPERATIONAL_DB_OBSERVATION}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab-db", default=str(DEFAULT_DB_PATH))
    ap.add_argument("--m33-db", default=None)
    ap.add_argument("--m34-db", default=None)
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
        _log("STOP: dataset fingerprint mismatch")
        return 4
    qa = lab.assess(DATASET_ID)
    candles = list(qa.clean_candles)
    frame = MarketFrame.from_candles(candles)
    if len(candles) != EXPECTED["clean_candles"] or frame.S != EXPECTED["sessions"]:
        _log(f"STOP: clean candles {len(candles)} / sessions {frame.S} differ from the registered figures")
        return 4
    abnormal = tuple(sorted(qa.report.excluded_sessions))
    _log(f"dataset verified: {len(candles):,} candles, {frame.S:,} sessions, {len(abnormal)} abnormal sessions "
         f"({time.time() - t0:.1f}s)")
    model = ApprovedCostModel(order_value_inr=ORDER_VALUE_INR, order_value_basis=ORDER_BASIS)
    periods = Periods.for_sessions(frame.S, DiscoveryValidationConfig())

    # Workstream A: forward validation (frozen family; data inventory)
    m33_db = Path(args.m33_db) if args.m33_db else Path(args.lab_db).with_name("historical_discovery.sqlite")
    m33_counts_before = _counts_ro(m33_db)
    fam = frozen_family(m33_db, M33_RUN)
    if len(fam) != 17 or not all(x["fingerprint_verified"] for x in fam):
        _log(f"STOP: frozen family has {len(fam)} members / unverified fingerprints")
        return 5
    repro = frozen_reproduction(fam, frame, periods.bounds[2], periods.bounds[3], periods.discovery_end, model)
    inv = forward_inventory(lab, str(qa.report.last_timestamp))
    if inv["registered_datasets_extending_beyond_original"]:
        _log("forward data registered in the lab — forward evaluation requires a separately registered dataset "
             "joined to the original frame; not implemented for automatic use, stopping for review")
        return 6
    fw = blocked_report(fam, "No registered genuine NIFTY data exists after the original dataset (last bar "
                        f"{qa.report.last_timestamp}). The only later genuine bars are 6 collector sessions "
                        "(2026-12-14..21) in the operational database: unregistered, below every frozen minimum, with a "
                        "gap of about 11 months; retrieving more needs broker access and owner approval.", inv)
    _log(f"forward validation: BLOCKED; frozen family 17/17 fingerprints verified; holdout reproduction "
         f"{sum(r['match'] for r in repro)}/17")

    # Workstreams B and C: M3.4 program through the shared engine, separate store
    m34_db = Path(args.m34_db) if args.m34_db else Path(args.lab_db).with_name("historical_m34_research.sqlite")
    store = DiscoveryStore(m34_db)
    program = M34Program(abnormal_dates=abnormal)
    dataset = {"dataset_id": DATASET_ID, "partition": info.partition, "file_sha256": info.file_sha256,
               "content_hash": info.content_hash, "quality_report_hash": qa.report.report_hash,
               "source_id": info.source_id, "permission_status": perm.status}
    extra = {"forward_validation": fw, "frozen_reproduction": repro, "volatility_themes": THEMES,
             "cost_model": model.describe()}
    t1 = time.time()
    rep = DiscoveryEngine(store).run(frame, dataset=dataset, cost_model=model, publish=True, program=program,
                                     extra_artifacts=extra, progress=lambda m: _log(m))
    _log(f"run {rep.run_id}: published={rep.published} duplicate_of={rep.duplicate_of} m={rep.m} "
         f"status={rep.status_counts} ({time.time() - t1:.1f}s)")
    repro_hash = repro_match = None
    if not args.no_repro:
        t1 = time.time()
        again = DiscoveryEngine(None).run(frame, dataset=dataset, cost_model=model, publish=False,
                                          program=M34Program(abnormal_dates=abnormal))
        repro_hash, repro_match = again.results_hash, again.results_hash == rep.results_hash
        _log(f"reproducibility re-run: match={repro_match} ({time.time() - t1:.1f}s)")
    m33_counts_after = _counts_ro(m33_db)
    regs = store.registrations(rep.duplicate_of or rep.run_id)
    from src.historical_intelligence.discovery import (engine as E, forward as FW, levels as LVm, m34 as M34m,
                                                       volatility as Vm)
    meta = {"generated_at": _now(), "dataset_id": DATASET_ID, "file_sha256": sha, "sha_verified": sha_ok,
            "content_hash": info.content_hash, "quality_report_hash": qa.report.report_hash, "repro_hash": repro_hash,
            "repro_match": repro_match, "cost": model.describe(), "m34_db": str(m34_db), "m33_db": str(m33_db),
            "m33_store_counts_before": m33_counts_before, "m33_store_counts_after": m33_counts_after,
            "m33_store_unchanged": m33_counts_before == m33_counts_after, "gate_mode": gate.mode,
            "versions": {"engine": E.DISCOVERY_ENGINE_VERSION, "program": M34m.M34_PROGRAM_VERSION,
                         "levels": LVm.LEVELS_VERSION, "volatility": Vm.VOL_VERSION, "forward": FW.FORWARD_VERSION,
                         "primary_level_policy": LevelPolicy().key()},
            "abnormal_sessions": list(abnormal), "_regs": regs}
    reports = Path(args.reports_dir)
    reports.mkdir(parents=True, exist_ok=True)
    payload = {"meta": {k: v for k, v in meta.items() if not k.startswith("_")}, "run_id": rep.run_id,
               "published": rep.published, "duplicate_of": rep.duplicate_of, "config_fingerprint": rep.config_fingerprint,
               "registry_fingerprint": rep.registry_fingerprint, "results_hash": rep.results_hash, "m": rep.m,
               "adjusted_alpha": rep.adjusted_alpha, "periods": rep.periods, "status_counts": rep.status_counts,
               "frame": rep.frame, "results": rep.results, "screening": rep.screening, "descriptive": rep.descriptive,
               "forward_validation": fw, "frozen_reproduction": repro, "registrations": regs}
    (reports / "m3_4_research_results.json").write_text(json.dumps(payload, indent=1, default=str), encoding="utf-8")
    docs = Path(args.docs_dir)
    write_report(rep, meta, rep.descriptive, fw, repro, fam, docs / "M3_4_RESEARCH_REPORT.md")
    write_catalogue(rep, regs, docs / "M3_4_HYPOTHESIS_CATALOGUE.md")
    _log(f"M3.3 store unchanged: {meta['m33_store_unchanged']}; total {time.time() - t0:.1f}s")
    _log(f"done: {rep.status_counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
