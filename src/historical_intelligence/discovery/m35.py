"""M3.5 research program: post-crossing PDH / PDL behaviour, conditional scenarios and the live
volatility evidence (program.m35.v1).

Runs through the shared discovery engine (same chronological split, statistics, Bonferroni family,
sensitivity checks and append-only store) as a separate program published to its own store file.
  P  placebo-adjusted post-event outcomes (6 families x 30/60/120 minutes x 5 metrics), PDH-versus-PDL
     symmetry and trade-like returns after the approved costs
  Q  pre-specified conditional scenarios (from the brief) and S9 screened scenarios (DISCOVERY only)
Descriptive analyses: event counts, conditional outcome tables, placebo comparisons, symmetry, annual /
regime stability, frequency calibration on the holdout, and the evidence for the live volatility
forecast (the M3.4 ATR model, frozen): interval coverage, absolute-move ratios and regime grids.
`build_live_evidence_pack` turns a completed run into the frozen, hashed parameter file the live
service reads; live code never imports this package.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from src.live_intelligence import core as K
from src.live_intelligence.evidence import PACK_SCHEMA as LIVE_PACK_SCHEMA

from . import breakouts as BO
from . import levels as LV
from . import volatility as V
from .evaluation import Periods
from .frame import MarketFrame
from .hypotheses import HypothesisSpec
from .library import Context

M35_PROGRAM_VERSION = "program.m35.v1"
LIVE_VOL_MODEL = "ATR"
RESID_QS = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)
GRID_QS = (0.0, 1.0, 2.5, 5.0, 10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 95.0, 97.5, 99.0, 100.0)
REGIMES = ("LOW", "NORMAL", "HIGH")
M35_LIMITATIONS = (
    "M3.5 reuses the M3.3 chronological split; the holdout has now been examined by M3.2-M3.5 families. No parameter "
    "was tuned on it, but only genuinely new (forward) data is an independent test; forward validation is deferred.",
    "Crossing events use 5-minute OHLC bars: the order of high and low inside a bar is unknown, so a bar that both "
    "crosses and closes back is labelled WICK; no tick data, order book or volume (volume is zero) exists.",
    "Placebo levels are placed at fixed normalised distances from the open on DISCOVERY sessions; levels further "
    "than 20u or beyond the open on the far side fall back to the nearest distance bin.",
    "Historical conditional frequencies are descriptive; they are not presented as calibrated probabilities unless the "
    "holdout calibration check supports them, and they are never trading signals.",
    "Costs are the approved underlying-index research assumption (INR 10,000 order), not options costs.",
)


# ---------------------------------------------------------------------- live volatility evidence


def _regime_index(f: MarketFrame, cuts: dict[str, Any]) -> np.ndarray:
    vt = np.asarray(cuts["vol_regime_slot_terciles"], dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        la = np.log(f.atr_pct)
    out = np.where(la < vt[None, :, 0], 0, np.where(la < vt[None, :, 1], 1, 2))
    return np.where(np.isfinite(la), out, -1)


def _q(v: np.ndarray, qs) -> dict[str, float] | None:
    v = v[np.isfinite(v)]
    return {f"q{int(round(q * 100)):02d}": float(np.quantile(v, q)) for q in qs} if len(v) else None


def volatility_live_evidence(f: MarketFrame, ctx: Context, periods: Periods) -> dict[str, Any]:
    cuts = BO.compute_cuts(f, ctx)
    reg = _regime_index(f, cuts)
    with np.errstate(divide="ignore", invalid="ignore"):
        la = np.log(f.atr_pct)
    names = ("DISCOVERY", "CONFIRMATION", "HOLDOUT")
    windows: dict[str, Any] = {}
    for wname, w in V.WINDOWS.items():
        vm = V.fit_models(f, ctx, w)
        smp = V.sample(f, vm, models=(LIVE_VOL_MODEL, "SEASONAL"))
        s, b, y, p = smp["s"], smp["b"], smp["y"], smp[LIVE_VOL_MODEL]
        r = y - p
        pc = periods.code(s)
        rg = reg[s, b]
        disc = pc == 0
        cells = {"ALL": np.ones(len(s), dtype=bool), **{n: rg == i for i, n in enumerate(REGIMES)}}
        rq = {}
        for name, sel in cells.items():
            v = r[disc & sel]
            rq[name] = {"n": int(len(v)), **(_q(v, RESID_QS) or {})}
        cover: dict[str, Any] = {}
        for name, sel in cells.items():
            lo, hi = rq[name].get("q10"), rq[name].get("q90")
            lo50, hi50 = rq[name].get("q25"), rq[name].get("q75")
            if lo is None:
                continue
            cover[name] = {pn: {"n": int((sel & (pc == k)).sum()),
                                "inside_80": float(((r >= lo) & (r <= hi))[sel & (pc == k)].mean())
                                if (sel & (pc == k)).any() else None,
                                "inside_50": float(((r >= lo50) & (r <= hi50))[sel & (pc == k)].mean())
                                if (sel & (pc == k)).any() else None}
                           for k, pn in enumerate(names)}
        yr = f.year[s]
        lo, hi = rq["ALL"]["q10"], rq["ALL"]["q90"]
        cover_year = {int(yy): float(((r >= lo) & (r <= hi))[yr == yy].mean()) for yy in sorted(set(yr.tolist()))}
        end = np.minimum(b + w, f.B - 1) if w else np.full(len(b), f.B - 1)
        move = np.abs(f.c[s, end] - f.c[s, b])
        ratio = move / (f.c[s, b] * np.exp(p))
        err = {pn: {"n": int((pc == k).sum()), "bias_log": float(np.mean(-r[pc == k])) if (pc == k).any() else None,
                    "mae_log": float(np.mean(np.abs(r[pc == k]))) if (pc == k).any() else None,
                    "oos_r2_vs_seasonal": (1 - float(np.mean(r[pc == k] ** 2)) /
                                           float(np.mean((y - smp["SEASONAL"])[pc == k] ** 2)))
                    if (pc == k).any() else None}
               for k, pn in enumerate(names)}
        windows[wname] = {
            "bars": w, "model": LIVE_VOL_MODEL, "features": vm.features[LIVE_VOL_MODEL],
            "beta": [float(x) for x in vm.coefs[LIVE_VOL_MODEL]], "winsor": vm.clips[LIVE_VOL_MODEL][0],
            "seasonal": [float(x) for x in vm.seasonal], "resid_quantiles": rq, "coverage": cover,
            "coverage_80_by_year": cover_year, "errors": err,
            "abs_move_ratio": {"discovery": _q(ratio[disc], (0.25, 0.50, 0.80, 0.90)),
                               "holdout": _q(ratio[pc == 2], (0.25, 0.50, 0.80, 0.90))},
            "fit_sample": f"DISCOVERY sessions 0..{ctx.discovery_end - 1}, slots {V.slots(f, w).tolist()}",
        }
    grid = []
    for b in range(f.B):
        col = la[:, b]
        col = col[np.isfinite(col)]
        grid.append([float(x) for x in np.percentile(col, GRID_QS)] if len(col) else [])
    with np.errstate(divide="ignore", invalid="ignore"):
        srs = np.log((f.session_high_incl - f.session_low_incl) / f.s_open[:, None] * 100)
    srs_grid: dict[str, list[list[float]]] = {}
    for name, sel in (("ALL", np.ones(f.S, dtype=bool)),):
        srs_grid[name] = [[float(x) for x in np.percentile(srs[sel, b][np.isfinite(srs[sel, b])], GRID_QS)]
                          for b in range(f.B)]
    for i, name in enumerate(REGIMES):
        rows = []
        for b in range(f.B):
            v = srs[reg[:, b] == i, b]
            v = v[np.isfinite(v)]
            rows.append([float(x) for x in np.percentile(v, GRID_QS)] if len(v) >= 50 else [])
        srs_grid[name] = rows
    # classification validation (holdout, 60-minute window)
    vm60 = V.fit_models(f, ctx, 12)
    smp = V.sample(f, vm60, models=(LIVE_VOL_MODEL, "SEASONAL"))
    s, b = smp["s"], smp["b"]
    pct = np.array([np.interp(la[si, bi], grid[bi], GRID_QS) if np.isfinite(la[si, bi]) else np.nan
                    for si, bi in zip(s.tolist(), b.tolist())])
    lvl = np.array([K.classify_vol_level(None if not np.isfinite(x) else float(x)) for x in pct], dtype=object)
    flat_atr = f.atr.ravel()
    idx = s * f.B + b
    lag = idx - K.VOL_TREND_LAG
    ratio_t = np.where(lag >= 0, flat_atr[idx] / flat_atr[np.maximum(lag, 0)], np.nan)
    trend = np.array([K.classify_vol_trend(None if not np.isfinite(x) else float(x)) for x in ratio_t], dtype=object)
    pc = periods.code(s)
    rel_seas = smp["y"] - smp["SEASONAL"]
    resid = smp["y"] - smp[LIVE_VOL_MODEL]
    by_level = {c: {pn: {"n": int(((lvl == c) & (pc == k)).sum()),
                         "realised_minus_seasonal_log": float(rel_seas[(lvl == c) & (pc == k)].mean())
                         if ((lvl == c) & (pc == k)).any() else None}
                    for k, pn in enumerate(names)} for c in ("LOW", "NORMAL", "ELEVATED", "UNUSUAL")}
    by_trend = {c: {pn: {"n": int(((trend == c) & (pc == k)).sum()),
                         "realised_minus_atr_forecast_log": float(resid[(trend == c) & (pc == k)].mean())
                         if ((trend == c) & (pc == k)).any() else None}
                    for k, pn in enumerate(names)} for c in ("CONTRACTING", "STABLE", "EXPANDING")}
    # validated M3.4 conditions, measured against the live (ATR) model
    tr = V.trailing(f, 12)
    prof = np.asarray(cuts["compression_profile"])
    conds = {"COMPRESSION": (tr - prof[None, :]) <= cuts["compression_cut"],
             "LARGE_CANDLE": f.rng >= 2.5 * f.atr,
             "LEVEL_FIRST_TOUCH": LV.level_event_masks(f, ctx, "PDX_INSIDE", "FIRST_TOUCH", LV.LevelPolicy())[0]}
    r60 = vm60.resid(LIVE_VOL_MODEL)
    cond_out = {}
    for name, m in conds.items():
        mm = m & np.isfinite(r60)
        ss, bb = np.nonzero(mm)
        pcc = periods.code(ss)
        cond_out[name] = {pn: {"n": int((pcc == k).sum()), "mean_resid_log": float(r60[ss, bb][pcc == k].mean())
                               if (pcc == k).any() else None} for k, pn in enumerate(names)}
        pre = pcc < 2
        cond_out[name]["PRE_HOLDOUT"] = {"n": int(pre.sum()), "mean_resid_log": float(r60[ss, bb][pre].mean())
                                         if pre.any() else None}
    return {"model": LIVE_VOL_MODEL, "source": "M3.4 volatility.m34.v1 ATR model (fitted on DISCOVERY, frozen)",
            "windows": windows, "regime_grid_log_atr_pct": grid, "grid_percentiles": list(GRID_QS),
            "regime_grid_sample": "all 2,709 sessions (descriptive classification; not used for testing)",
            "session_range_grid_log_pct": srs_grid, "vol_regime_slot_terciles": cuts["vol_regime_slot_terciles"],
            "classification_validation": {"by_level": by_level, "by_trend": by_trend},
            "condition_adjustments_60m": cond_out,
            "level_cuts": list(K.VOL_LEVEL_CUTS), "trend_cuts": list(K.VOL_TREND_CUTS), "trend_lag_bars":
            K.VOL_TREND_LAG}


# ---------------------------------------------------------------------- program


@dataclass
class M35Program:
    abnormal_dates: tuple[str, ...]
    scan: BO.ScenarioScanConfig = BO.ScenarioScanConfig()
    cost_round_trip_pct: float = 0.60
    include_autonomous: bool = True
    only_ids: tuple[str, ...] = ()
    limitations: tuple[str, ...] = M35_LIMITATIONS
    _screen_summary: dict[str, Any] = field(default_factory=dict, repr=False)

    def describe(self) -> dict[str, Any]:
        return {"program": "M3.5", "version": M35_PROGRAM_VERSION, "breakouts": BO.describe(),
                "volatility_live_model": LIVE_VOL_MODEL, "abnormal_dates": sorted(self.abnormal_dates),
                "scenario_scan": {**asdict(self.scan), "metrics": list(self.scan.metrics)},
                "include_autonomous": self.include_autonomous, "only_ids": list(self.only_ids),
                "cost_round_trip_pct": self.cost_round_trip_pct,
                "prespecified_scenarios": [[f, w, t] for f, w, t in BO.PRESPECIFIED_SCENARIOS]}

    def prepare(self, frame: MarketFrame, ctx: Context, periods: Periods) -> None:
        ctx.cache["abnormal_dates"] = tuple(self.abnormal_dates)

    def build_specs(self, frame, periods, ctx, config) -> tuple[list[HypothesisSpec], list[dict[str, Any]]]:
        specs = BO.prespecified_m35()
        screening: list[dict[str, Any]] = []
        if self.include_autonomous:
            auto, screening, summary = BO.scan_scenarios(frame.head(periods.discovery_end), self.abnormal_dates,
                                                         self.scan)
            self._screen_summary = summary
            specs += auto
        if self.only_ids:
            specs = [s for s in specs if s.hypothesis_id in self.only_ids]
        for s in specs:
            s.validate()
        return specs, screening

    def descriptive(self, frame, periods, ctx) -> dict[str, Any]:
        return {"breakouts": BO.breakout_descriptive(frame, ctx, periods, self.cost_round_trip_pct),
                "volatility_live": volatility_live_evidence(frame, ctx, periods),
                "scenario_screen": dict(self._screen_summary)}


# ---------------------------------------------------------------------- live evidence pack


PACK_CELL_FIELDS = ("n", "n_incomplete", "sessions", "outcome", "flags", "dist", "times_median_bars",
                    "placebo_expected", "gross_mean_pct", "net_mean_pct_after_round_trip_cost")


def _hyp_index(results: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out = {}
    for r in results:
        p = (r.get("raw") or {}).get("params") or {}
        out[r["hypothesis_id"]] = {"status": r["status"], "title": r["title"], "domain": r["domain"],
                                   "fingerprint": r["fingerprint"], "params": p}
    return out


def build_live_evidence_pack(*, descriptive: dict[str, Any], results: list[dict[str, Any]],
                             specs: list[dict[str, Any]], run: dict[str, Any], m34: dict[str, Any],
                             cost: dict[str, Any]) -> dict[str, Any]:
    """Frozen parameters for live analysis. `specs` are the registered spec dicts of the run (params);
    `m34` carries the M3.4 run id / results hash and the statuses of the volatility hypotheses."""
    status = {r["hypothesis_id"]: r["status"] for r in results}
    by_param: dict[str, dict[str, Any]] = {}
    for sp in specs:
        hid, p = sp["hypothesis_id"], sp.get("params") or {}
        if sp.get("builder") == "m35_vs_placebo" and not p.get("where"):
            by_param.setdefault(p["family"], {}).setdefault(str(p["horizon"]), {})[p["metric"]] = {
                "hypothesis_id": hid, "status": status.get(hid)}
        elif sp.get("builder") == "m35_event":
            by_param.setdefault(p["family"], {}).setdefault(str(p["horizon"]), {})["TRADE_NET"] = {
                "hypothesis_id": hid, "status": status.get(hid)}
    scenarios = []
    for sp in specs:
        p = sp.get("params") or {}
        if sp.get("builder") == "m35_vs_placebo" and p.get("where"):
            scenarios.append({"hypothesis_id": sp["hypothesis_id"], "family": p["family"], "metric": p["metric"],
                              "horizon": p["horizon"], "where": p["where"], "status": status.get(sp["hypothesis_id"]),
                              "origin": sp.get("origin")})
    bo = descriptive["breakouts"]
    cond = {fam: {h: {cell: {k: v for k, v in stats.items() if k in PACK_CELL_FIELDS}
                      for cell, stats in cells.items()} for h, cells in by_h.items()}
            for fam, by_h in bo["conditional"].items()}
    vol = descriptive["volatility_live"]
    pack = {
        "schema": LIVE_PACK_SCHEMA,
        "generated_from": {"m35_run_id": run["run_id"], "m35_results_hash": run["results_hash"],
                           "dataset_id": run["dataset_id"], "dataset_content_hash": run["content_hash"],
                           "m34_run_id": m34["run_id"], "m34_results_hash": m34["results_hash"],
                           "program": M35_PROGRAM_VERSION, "breakouts": BO.BREAKOUTS_VERSION},
        "core_version": K.CORE_VERSION,
        "policy": asdict(K.BreakoutPolicy()),
        "volatility": {"model": vol["model"], "source": vol["source"],
                       "windows": {w: {k: v for k, v in d.items() if k in ("bars", "features", "beta", "winsor",
                                                                             "seasonal", "resid_quantiles",
                                                                             "abs_move_ratio", "coverage", "errors")}
                                   for w, d in vol["windows"].items()},
                       "regime_grid_log_atr_pct": vol["regime_grid_log_atr_pct"], "grid_percentiles":
                       vol["grid_percentiles"], "session_range_grid_log_pct": vol["session_range_grid_log_pct"],
                       "vol_regime_slot_terciles": vol["vol_regime_slot_terciles"],
                       "condition_adjustments_60m": vol["condition_adjustments_60m"],
                       "classification_validation": vol["classification_validation"],
                       "hypotheses": m34.get("volatility_statuses", {})},
        "breakouts": {"cuts": {k: v for k, v in bo["cuts"].items()}, "conditional": cond,
                      "calibration": bo["calibration"], "evidence": by_param, "scenarios": scenarios,
                      "conditions": K.condition_description()},
        "cost": cost,
        "limitations": list(M35_LIMITATIONS),
        "wording": {"frequency": "historical conditional frequency", "probability": "calibrated probability is "
                    "used only where the holdout calibration check is CONSISTENT; the live UI still shows "
                    "frequencies"},
    }
    pack["content_hash"] = K.canonical_hash(pack)
    return pack


__all__ = ["LIVE_PACK_SCHEMA", "LIVE_VOL_MODEL", "M35Program", "M35_LIMITATIONS", "M35_PROGRAM_VERSION",
           "build_live_evidence_pack", "volatility_live_evidence"]
