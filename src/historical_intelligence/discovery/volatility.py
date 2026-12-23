"""Volatility forecasting and expansion / contraction research (M3.4, volatility.m34.v1).

Target: realised range of the next window after the close of bar (s, b), as a log fraction of that
close: y = log((max high - min low over bars b+1 .. b+w) / close[s, b]). Windows: 15 / 30 / 60
minutes (3 / 6 / 12 bars) and the REST of the session (bars b+1 .. 74). Every predictor uses data up
to the close of bar b (and earlier sessions); every fitted quantity (seasonal profile, regression
coefficients, quantile cut-offs) is estimated on DISCOVERY sessions only and then frozen.

Forecasts (log space):
  SEASONAL   discovery mean of y for the same bar slot (time-of-day baseline)
  PERSIST    the same-length window just completed (REST: the same period of the previous session),
             no fitting (naive persistence baseline)
  ATR        y ~ 1 + log ATR% + seasonal
  PARKINSON  y ~ 1 + log Parkinson(12 bars) + seasonal
  EWMA       y ~ 1 + log EWMA(|bar return|, lambda 0.94) + seasonal
  HAR        y ~ 1 + log trailing range + log ATR% + log previous-session range + log 20-session mean
             range + seasonal   (heterogeneous-horizon regression)
Loss: squared error in log space. "Beats a baseline" = mean loss differential > 0 out of sample,
tested like every other relation (cluster-by-session robust z, chronological split, Bonferroni).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from .frame import MarketFrame
from .library import Context
from .measures import RelationDef
from .stats import SE_CLUSTER

VOL_VERSION = "volatility.m34.v1"
WINDOWS = {"15m": 3, "30m": 6, "60m": 12, "REST": 0}
MODELS = ("SEASONAL", "PERSIST", "ATR", "PARKINSON", "EWMA", "HAR")
REST_SLOTS = (2, 5, 11, 23, 35, 47, 59)
EWMA_LAMBDA = 0.94
PARK_BARS = 12
_LN2 = float(np.log(2.0))


def describe() -> dict[str, Any]:
    return {"version": VOL_VERSION, "windows_bars": WINDOWS, "models": list(MODELS), "rest_slots": list(REST_SLOTS),
            "fixed_window_slots": "every 3rd bar from 09:25 while the window fits in the session",
            "ewma_lambda": EWMA_LAMBDA, "parkinson_bars": PARK_BARS, "loss": "squared error of log range",
            "fit": "OLS on DISCOVERY samples only; seasonal profile = DISCOVERY mean per bar slot",
            "winsorisation": "each predictor clipped to its DISCOVERY 0.5% / 99.5% quantiles"}


def _flat_rolling_mean(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(x.shape, np.nan)
    cs = np.concatenate([[0.0], np.cumsum(x)])
    out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def raw_measures(f: MarketFrame) -> dict[str, np.ndarray]:
    """Causal volatility measures at every bar, as log values, shape (S, 75)."""
    def build():
        fl = f.flat
        h, lo, c, o = fl["h"], fl["l"], fl["c"], fl["o"]
        lhl2 = np.log(h / lo) ** 2
        park = np.sqrt(_flat_rolling_mean(lhl2, PARK_BARS) / (4 * _LN2))
        gk = _flat_rolling_mean(0.5 * lhl2 - (2 * _LN2 - 1) * np.log(c / o) ** 2, PARK_BARS)
        r = np.abs(f.ret.ravel())
        ew = np.empty_like(r)
        v = float(np.nanmean(r[:75]))
        for i, x in enumerate(r.tolist()):
            v = EWMA_LAMBDA * v + (1 - EWMA_LAMBDA) * x
            ew[i] = v
        ret = f.ret.ravel()
        sd = np.sqrt(np.maximum(_flat_rolling_mean(ret ** 2, 12) - _flat_rolling_mean(ret, 12) ** 2, 0))
        shape = (f.S, f.B)
        eps = 1e-9
        with np.errstate(divide="ignore", invalid="ignore"):
            m = {
                "ATR": np.log(f.atr_pct),
                "TRAILING_RANGE_12": trailing(f, 12),
                "LAST_CANDLE_RANGE": np.log(f.rng / f.c + eps),
                "MEAN_ABS_RETURN_12": np.log(_flat_rolling_mean(r, 12).reshape(shape) + eps),
                "ROLLING_STD_12": np.log(sd.reshape(shape) + eps),
                "PARKINSON_12": np.log(park.reshape(shape) + eps),
                "GARMAN_KLASS_12": np.log(np.sqrt(np.maximum(gk, 0)).reshape(shape) + eps),
                "EWMA_ABS_RETURN": np.log(ew.reshape(shape) + eps),
                "PREV_SESSION_RANGE": f.bar_level(np.log(f.prev(f.s_range_pct))),
                "MEAN_RANGE_20_SESSIONS": f.bar_level(np.log(f.trailing_mean(f.s_range_pct, 20))),
            }
        return m
    return f._get("m34_vol_measures", build)


def target(f: MarketFrame, w: int) -> np.ndarray:
    """log forward range fraction after bar b; w=0 means the rest of the session."""
    def build():
        y = np.full((f.S, f.B), np.nan)
        if w:
            fh = np.full((f.S, f.B), np.nan)
            fl = np.full((f.S, f.B), np.nan)
            fh[:, :-w] = f.window_high(w)[:, w:]
            fl[:, :-w] = f.window_low(w)[:, w:]
        else:
            sh = np.maximum.accumulate(f.h[:, ::-1], axis=1)[:, ::-1]
            sl = np.minimum.accumulate(f.l[:, ::-1], axis=1)[:, ::-1]
            fh = np.full((f.S, f.B), np.nan)
            fl = np.full((f.S, f.B), np.nan)
            fh[:, :-1], fl[:, :-1] = sh[:, 1:], sl[:, 1:]
        with np.errstate(divide="ignore", invalid="ignore"):
            y[:] = np.log(np.maximum(fh - fl, 1e-4 * f.c) / f.c)
        return y
    return f._get(f"m34_vol_target{w}", build)


def trailing(f: MarketFrame, w: int) -> np.ndarray:
    """log range of the window just completed (same length w; REST: bars 0..b), scaled if shorter."""
    def build():
        if w == 0:
            return np.log((f.session_high_incl - f.session_low_incl) / f.c + 1e-9)
        out = np.log((f.window_high(w) - f.window_low(w)) / f.c + 1e-9)
        for b in range(min(w - 1, f.B)):
            n = b + 1
            out[:, b] = np.log((f.session_high_incl[:, b] - f.session_low_incl[:, b]) / f.c[:, b] + 1e-9) \
                + 0.5 * np.log(w / n)
        return out
    return f._get(f"m34_vol_trailing{w}", build)


def persistence(f: MarketFrame, w: int) -> np.ndarray:
    if w:
        return trailing(f, w)

    def build():
        y = target(f, 0)
        out = np.full(y.shape, np.nan)
        out[1:] = y[:-1]
        return out
    return f._get("m34_vol_persist_rest", build)


def slots(f: MarketFrame, w: int) -> np.ndarray:
    if w == 0:
        return np.asarray(REST_SLOTS)
    return np.arange(2, f.B - w, 3)


@dataclass
class VolModels:
    window: int
    seasonal: np.ndarray                  # (75,) discovery mean of y per slot
    coefs: dict[str, np.ndarray]
    features: dict[str, list[str]]
    pred: dict[str, np.ndarray]           # (S, 75) predictions per model
    y: np.ndarray
    clips: dict[str, list[list[float]]] = None  # type: ignore[assignment]

    def resid(self, model: str) -> np.ndarray:
        return self.y - self.pred[model]


_MODEL_FEATURES = {"ATR": ["ATR"], "PARKINSON": ["PARKINSON_12"], "EWMA": ["EWMA_ABS_RETURN"],
                   "HAR": ["TRAILING", "ATR", "PREV_SESSION_RANGE", "MEAN_RANGE_20_SESSIONS"]}


WINSOR = (0.005, 0.995)


def _design(f: MarketFrame, w: int, names: list[str], seasonal_bar: np.ndarray, d_end: int, sl: np.ndarray
            ) -> tuple[np.ndarray, list[list[float]]]:
    """Design matrix; each predictor is clipped to its DISCOVERY-sample quantiles WINSOR (zero-range bars)."""
    meas = raw_measures(f)
    cols = [np.ones((f.S, f.B))]
    bounds = []
    for n in names:
        x = trailing(f, w) if n == "TRAILING" else meas[n]
        ref = x[:d_end][:, sl]
        ref = ref[np.isfinite(ref)]
        lo, hi = (np.quantile(ref, WINSOR) if len(ref) else (-np.inf, np.inf))
        bounds.append([float(lo), float(hi)])
        cols.append(np.clip(x, lo, hi))
    cols.append(seasonal_bar)
    return np.stack(cols, axis=2), bounds


def fit_models(f: MarketFrame, ctx: Context, w: int, extra: dict[str, list[str]] | None = None) -> VolModels:
    key = ("volmodels", f._get("m34_content_hash", f.content_hash), w, ctx.discovery_end,
           tuple(sorted((k, tuple(v)) for k, v in (extra or {}).items())))
    if key in ctx.cache:
        return ctx.cache[key]
    y = target(f, w)
    d = ctx.discovery_end
    seasonal = np.full(f.B, np.nan)
    for b in range(f.B):
        col = y[:d, b]
        col = col[np.isfinite(col)]
        if len(col):
            seasonal[b] = col.mean()
    seas_bar = np.broadcast_to(seasonal[None, :], (f.S, f.B))
    pred = {"SEASONAL": np.array(seas_bar, dtype=float),
            "PERSIST": persistence(f, w).astype(float)}
    sl = slots(f, w)
    coefs, feats = {}, {}
    specs = dict(_MODEL_FEATURES)
    specs.update(extra or {})
    clips = {}
    for model, names in specs.items():
        X, clips[model] = _design(f, w, names, seas_bar, d, sl)
        Xs, ys = X[:d][:, sl].reshape(-1, X.shape[2]), y[:d][:, sl].ravel()
        ok = np.isfinite(ys) & np.isfinite(Xs).all(axis=1)
        beta = np.linalg.lstsq(Xs[ok], ys[ok], rcond=None)[0] if ok.sum() > X.shape[2] else np.full(X.shape[2], np.nan)
        coefs[model], feats[model] = beta, ["const"] + names + ["seasonal"]
        pred[model] = X @ beta
    vm = VolModels(w, seasonal, coefs, feats, pred, y, clips)
    ctx.cache[key] = vm
    return vm


def sample(f: MarketFrame, vm: VolModels, mask: np.ndarray | None = None, models: tuple[str, ...] = MODELS
           ) -> dict[str, np.ndarray]:
    sl = slots(f, vm.window)
    keep = np.zeros((f.S, f.B), dtype=bool)
    keep[:, sl] = True
    if mask is not None:
        keep &= mask
    keep &= np.isfinite(vm.y)
    for m in models:
        keep &= np.isfinite(vm.pred[m])
    s, b = np.nonzero(keep)
    return {"s": s, "b": b, "y": vm.y[s, b], **{m: vm.pred[m][s, b] for m in models}}


def forecast_gain_relation(f: MarketFrame, ctx: Context, p: dict[str, Any]) -> RelationDef:
    vm = fit_models(f, ctx, WINDOWS[p["window"]])
    smp = sample(f, vm, models=(p["model"], p["baseline"]))
    y = smp["y"]
    gain = (y - smp[p["baseline"]]) ** 2 - (y - smp[p["model"]]) ** 2
    return RelationDef(y=gain, session=smp["s"], se=SE_CLUSTER, unit="bar", mu0=0.0,
                       extra={"loss": "squared log error", "model": p["model"], "baseline": p["baseline"]})


def condition_residual_relation(f: MarketFrame, ctx: Context, mask: np.ndarray, model: str = "HAR",
                                window: str = "60m") -> RelationDef:
    """Realised minus forecast log range (window after the condition bar) at condition bars."""
    vm = fit_models(f, ctx, WINDOWS[window])
    r = vm.resid(model)
    m = np.asarray(mask, dtype=bool) & np.isfinite(r)
    s, b = np.nonzero(m)
    return RelationDef(y=r[s, b], session=s, se=SE_CLUSTER, unit="bar", mu0=0.0,
                       extra={"model": model, "window": window})


# ---------------------------------------------------------------------- descriptive evaluation


def _metrics(y: np.ndarray, p: np.ndarray, base: dict[str, np.ndarray]) -> dict[str, Any]:
    if len(y) == 0:
        return {"n": 0}
    e = p - y
    mse = float(np.mean(e ** 2))
    out = {"n": int(len(y)), "mse": mse, "mae": float(np.mean(np.abs(e))), "bias": float(np.mean(e)),
           "corr": float(np.corrcoef(y, p)[0, 1]) if np.std(p) > 0 else None,
           "mape_range": float(np.mean(np.abs(np.exp(p) / np.exp(y) - 1)))}
    for name, bp in base.items():
        bm = float(np.mean((bp - y) ** 2))
        out[f"oos_r2_vs_{name.lower()}"] = 1 - mse / bm if bm > 0 else None
    return out


def evaluate_forecasts(f: MarketFrame, ctx: Context, periods) -> dict[str, Any]:
    out: dict[str, Any] = {}
    pcode_names = ("DISCOVERY", "CONFIRMATION", "HOLDOUT")
    for wname, w in WINDOWS.items():
        vm = fit_models(f, ctx, w)
        smp = sample(f, vm)
        pc = periods.code(smp["s"])
        yr = f.year[smp["s"]]
        vr = f.vol_regime[smp["s"]]
        res: dict[str, Any] = {"coefficients": {m: {"features": vm.features[m], "beta": vm.coefs[m].tolist(),
                                                    "winsor_bounds": vm.clips.get(m)} for m in vm.coefs},
                               "seasonal_profile": vm.seasonal.tolist(), "models": {}}
        for m in MODELS:
            per = {}
            for k, name in enumerate(pcode_names):
                sel = pc == k
                per[name] = _metrics(smp["y"][sel], smp[m][sel],
                                     {"SEASONAL": smp["SEASONAL"][sel], "PERSIST": smp["PERSIST"][sel]})
            by_year = {}
            for y in sorted(set(yr.tolist())):
                sel = yr == y
                by_year[int(y)] = _metrics(smp["y"][sel], smp[m][sel], {"SEASONAL": smp["SEASONAL"][sel]})
            by_reg = {}
            for r in ("LOW", "MID", "HIGH"):
                sel = (pc == 2) & (vr == r)
                by_reg[r] = _metrics(smp["y"][sel], smp[m][sel], {"SEASONAL": smp["SEASONAL"][sel],
                                                                   "PERSIST": smp["PERSIST"][sel]})
            res["models"][m] = {"periods": per, "years": by_year, "holdout_regimes": by_reg}
        out[wname] = res
    return out


def measure_comparison(f: MarketFrame, ctx: Context, periods, window: str = "60m") -> dict[str, Any]:
    """Each raw measure alone (plus the seasonal profile), fitted on discovery, scored out of sample."""
    w = WINDOWS[window]
    names = list(raw_measures(f))
    extra = {f"ONLY_{n}": [n] for n in names}
    vm = fit_models(f, ctx, w, extra)
    smp = sample(f, vm, models=tuple(["SEASONAL", "PERSIST"] + list(extra)))
    pc = periods.code(smp["s"])
    out = {}
    for n in names:
        row = {}
        for k, name in enumerate(("DISCOVERY", "CONFIRMATION", "HOLDOUT")):
            sel = pc == k
            row[name] = _metrics(smp["y"][sel], smp[f"ONLY_{n}"][sel], {"SEASONAL": smp["SEASONAL"][sel]})
        out[n] = row
    return {"window": window, "measures": out}


def intervals_and_applications(f: MarketFrame, ctx: Context, periods, cost_round_trip_pct: float) -> dict[str, Any]:
    """Research-only evidence for risk applications (no live use): calibration, warnings, sizing, stops."""
    vm = fit_models(f, ctx, WINDOWS["60m"])
    smp = sample(f, vm)
    pc = periods.code(smp["s"])
    d = pc == 0
    resid = smp["y"] - smp["HAR"]
    q10, q90 = np.quantile(resid[d], [0.1, 0.9])
    inside = (resid >= q10) & (resid <= q90)
    yr = f.year[smp["s"]]
    vr = f.vol_regime[smp["s"]]
    cover = {name: float(inside[pc == k].mean()) for k, name in enumerate(("DISCOVERY", "CONFIRMATION", "HOLDOUT"))}
    cover_year = {int(y): float(inside[yr == y].mean()) for y in sorted(set(yr.tolist()))}
    cover_reg = {r: float(inside[(pc == 2) & (vr == r)].mean()) if ((pc == 2) & (vr == r)).any() else None
                 for r in ("LOW", "MID", "HIGH")}
    # warning: forecast in the discovery top decile -> realised in the discovery top decile
    f_cut = np.quantile(smp["HAR"][d], 0.9)
    y_cut = np.quantile(smp["y"][d], 0.9)
    warn = {}
    for k, name in enumerate(("DISCOVERY", "CONFIRMATION", "HOLDOUT")):
        sel = pc == k
        fw, yw = smp["HAR"][sel] >= f_cut, smp["y"][sel] >= y_cut
        warn[name] = {"warnings": int(fw.sum()), "precision": float(yw[fw].mean()) if fw.any() else None,
                      "recall": float(fw[yw].mean()) if yw.any() else None, "base_rate": float(yw.mean())}
    # cost coverage: P(next-60-minute range >= round-trip cost) by forecast quintile
    edges = np.quantile(smp["HAR"][d], [0.2, 0.4, 0.6, 0.8])
    qi = np.searchsorted(edges, smp["HAR"])
    rng_pct = np.exp(smp["y"]) * 100
    cost = {}
    for k, name in enumerate(("DISCOVERY", "CONFIRMATION", "HOLDOUT")):
        cost[name] = {f"Q{j + 1}": (float((rng_pct[(pc == k) & (qi == j)] >= cost_round_trip_pct).mean())
                                    if ((pc == k) & (qi == j)).any() else None) for j in range(5)}
    # sizing and stops on the 60-minute forward close-to-close move after the sample bar
    s, b = smp["s"], smp["b"]
    move = (f.c[s, b + 12] / f.c[s, b] - 1) * 100
    fr = np.exp(smp["HAR"]) * 100
    fwd_low = np.array([f.l[si, bi + 1:bi + 13].min() for si, bi in zip(s.tolist(), b.tolist())])
    adverse = (f.c[s, b] - fwd_low) / f.c[s, b] * 100
    fixed_stop = 0.25
    hit_fixed = adverse >= fixed_stop
    k_mult = float(np.quantile(adverse[d] / fr[d], 1 - hit_fixed[d].mean()))
    hit_adapt = adverse >= k_mult * fr

    def by(groups, vals):
        return {str(g): float(vals[groups == g].mean()) if (groups == g).any() else None for g in sorted(set(groups))}

    hold = pc == 2
    sizing = {"raw_move_std_by_regime": {r: float(np.std(move[hold & (vr == r)])) for r in ("LOW", "MID", "HIGH")
                                         if (hold & (vr == r)).any()},
              "scaled_move_std_by_regime": {r: float(np.std((move / fr)[hold & (vr == r)]))
                                            for r in ("LOW", "MID", "HIGH") if (hold & (vr == r)).any()}}
    for key in ("raw_move_std_by_regime", "scaled_move_std_by_regime"):
        v = list(sizing[key].values())
        sizing[key.replace("std_by_regime", "max_min_ratio")] = (max(v) / min(v)) if v and min(v) > 0 else None
    stops = {"fixed_stop_pct": fixed_stop, "adaptive_multiple_of_forecast_range": k_mult,
             "discovery_hit_rate_fixed": float(hit_fixed[d].mean()), "discovery_hit_rate_adaptive":
             float(hit_adapt[d].mean()),
             "holdout_hit_rate_by_regime_fixed": by(vr[hold], hit_fixed[hold].astype(float)),
             "holdout_hit_rate_by_regime_adaptive": by(vr[hold], hit_adapt[hold].astype(float)),
             "hit_rate_by_year_fixed": by(yr, hit_fixed.astype(float)),
             "hit_rate_by_year_adaptive": by(yr, hit_adapt.astype(float))}
    for key in ("hit_rate_by_year_fixed", "hit_rate_by_year_adaptive"):
        v = [x for x in stops[key].values() if x is not None]
        stops[key.replace("by_year", "year_std")] = float(np.std(v)) if v else None
    return {"interval_80pct": {"residual_quantiles_discovery": [float(q10), float(q90)], "coverage": cover,
                               "coverage_by_year": cover_year, "holdout_coverage_by_regime": cover_reg},
            "warning_top_decile": warn, "cost_coverage_by_forecast_quintile": {
                "round_trip_cost_pct": cost_round_trip_pct, "probability_range_at_least_cost": cost},
            "sizing": sizing, "stops": stops,
            "note": "Research evidence only. No live risk setting, stop rule, sizing or qualification is changed."}


__all__ = ["MODELS", "VOL_VERSION", "WINDOWS", "VolModels", "condition_residual_relation", "describe",
           "evaluate_forecasts", "fit_models", "forecast_gain_relation", "intervals_and_applications",
           "measure_comparison", "raw_measures", "sample", "slots", "target", "trailing"]
