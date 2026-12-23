"""Statistical methods for M3.3 discovery research (numpy only, deterministic).

* Exact one-sided sign test: reused from validation.sign_test_p (M3.1/M3.2 method).
* Mean and slope tests with dependence-robust standard errors:
  - CLUSTER: cluster-robust (sandwich) variance with one cluster per session, for intraday
    observations that may be correlated within a session (small-sample factor G/(G-1)).
  - HAC: Newey-West variance with Bartlett weights for session-level time series that may be
    serially correlated across sessions; lag L = floor(4 * (n/100)^(2/9)).
  One-sided p-values use the normal approximation (samples here are in the hundreds or more).
* Multiple testing: Bonferroni alpha/m (decision rule) and Benjamini-Hochberg q-values (reported).
"""

from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np

from ..validation import sign_test_p

STATS_METHOD_VERSION = "discovery_stats.v1"
SE_CLUSTER = "CLUSTER_SESSION"
SE_HAC = "HAC_NEWEY_WEST"


def norm_sf(z: float) -> float:
    """Upper-tail probability of the standard normal."""
    return 0.5 * math.erfc(z / math.sqrt(2))


def one_sided_p(z: float | None, sign: int) -> float | None:
    if z is None or not np.isfinite(z):
        return None
    return norm_sf(sign * z)


def nw_lag(n: int) -> int:
    return max(1, int(4 * (n / 100.0) ** (2.0 / 9.0)))


def _robust_var(scores: np.ndarray, clusters: np.ndarray | None, se: str) -> float:
    """Variance of sum(scores) under the chosen dependence model."""
    n = len(scores)
    if se == SE_HAC:
        L = nw_lag(n)
        v = float(scores @ scores)
        for lag in range(1, min(L, n - 1) + 1):
            w = 1 - lag / (L + 1)
            v += 2 * w * float(scores[lag:] @ scores[:-lag])
        return v
    if clusters is None:
        return float(scores @ scores) * n / max(1, n - 1)
    order = np.argsort(clusters, kind="stable")
    cl, sc = clusters[order], scores[order]
    edges = np.flatnonzero(np.diff(cl)) + 1
    sums = np.add.reduceat(sc, np.concatenate([[0], edges])) if len(sc) else np.array([])
    g = len(sums)
    return float(sums @ sums) * g / max(1, g - 1)


def mean_test(y: Sequence[float], *, mu0: float = 0.0, clusters: Sequence[Any] | None = None,
              se: str = SE_CLUSTER) -> dict[str, Any]:
    """Mean of y against mu0 with a dependence-robust standard error."""
    y = np.asarray(y, dtype=float)
    cl = None if clusters is None else np.asarray(clusters)
    m = np.isfinite(y)
    y = y[m]
    cl = None if cl is None else cl[m]
    n = len(y)
    if n < 2:
        return {"n": n, "mean": float(y.mean()) if n else None, "se": None, "z": None}
    e = y - y.mean()
    var = _robust_var(e, cl, se) / n ** 2
    sd = math.sqrt(var) if var > 0 else None
    mean = float(y.mean())
    return {"n": n, "mean": mean, "se": sd, "z": (mean - mu0) / sd if sd else None, "mu0": mu0, "se_method": se}


def slope_test(x: Sequence[float], y: Sequence[float], *, clusters: Sequence[Any] | None = None,
               se: str = SE_CLUSTER) -> dict[str, Any]:
    """OLS slope of y on x with a robust standard error; also the Pearson correlation."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    cl = None if clusters is None else np.asarray(clusters)
    m = np.isfinite(x) & np.isfinite(y)
    x, y = x[m], y[m]
    cl = None if cl is None else cl[m]
    n = len(x)
    if n < 3:
        return {"n": n, "slope": None, "se": None, "z": None, "corr": None}
    xd, yd = x - x.mean(), y - y.mean()
    sxx = float(xd @ xd)
    if sxx <= 0:
        return {"n": n, "slope": None, "se": None, "z": None, "corr": None}
    beta = float(xd @ yd) / sxx
    e = yd - beta * xd
    var = _robust_var(xd * e, cl, se) / sxx ** 2
    sd = math.sqrt(var) if var > 0 else None
    syy = float(yd @ yd)
    corr = float(xd @ yd) / math.sqrt(sxx * syy) if syy > 0 else None
    return {"n": n, "slope": beta, "se": sd, "z": beta / sd if sd else None, "corr": corr, "se_method": se,
            "x_mean": float(x.mean()), "y_mean": float(y.mean())}


def sign_test(values: Sequence[float], sign: int) -> dict[str, Any]:
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    pos, neg = int((v > 0).sum()), int((v < 0).sum())
    hits, misses = (pos, neg) if sign > 0 else (neg, pos)
    return {"positive": pos, "negative": neg, "p": sign_test_p(hits, misses)}


def bonferroni(alpha: float, m: int) -> float:
    return alpha / max(1, m)


def bh_qvalues(pvalues: Sequence[float | None]) -> list[float | None]:
    """Benjamini-Hochberg adjusted q-values (None stays None)."""
    idx = [i for i, p in enumerate(pvalues) if p is not None]
    m = len(idx)
    q: list[float | None] = [None] * len(pvalues)
    if not m:
        return q
    order = sorted(idx, key=lambda i: pvalues[i])
    running = 1.0
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        running = min(running, pvalues[i] * m / rank)
        q[i] = running
    return q


def moments(values: Sequence[float]) -> dict[str, Any]:
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 4:
        return {"n": n}
    mu, sd = float(v.mean()), float(v.std())
    z = (v - mu) / sd if sd > 0 else np.zeros_like(v)
    q = np.quantile(v, [0.001, 0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99, 0.999])
    tail = lambda k: float(np.mean(np.abs(z) > k))  # noqa: E731
    return {"n": n, "mean": mu, "stdev": sd, "skewness": float(np.mean(z ** 3)),
            "excess_kurtosis": float(np.mean(z ** 4) - 3),
            "quantiles": dict(zip(["p0.1", "p1", "p5", "p25", "p50", "p75", "p95", "p99", "p99.9"],
                                  [float(x) for x in q])),
            "share_beyond_3sd": tail(3), "share_beyond_5sd": tail(5),
            "normal_share_beyond_3sd": 0.0027, "normal_share_beyond_5sd": 5.7e-7,
            "down_share_of_beyond_3sd": (float(np.mean(z[np.abs(z) > 3] < 0)) if np.any(np.abs(z) > 3) else None)}


def autocorr_grouped(values: np.ndarray, lags: Sequence[int]) -> dict[int, float | None]:
    """Pooled autocorrelation of a (groups x time) matrix; pairs never cross a group (session)."""
    out = {}
    v = values - np.nanmean(values)
    den = np.nanmean(v ** 2)
    for k in lags:
        prod = v[:, k:] * v[:, :-k]
        out[k] = float(np.nanmean(prod) / den) if den > 0 else None
    return out


def transition_matrix(states: Sequence[Any], labels: Sequence[Any]) -> dict[str, Any]:
    idx = {s: i for i, s in enumerate(labels)}
    m = np.zeros((len(labels), len(labels)), dtype=int)
    for a, b in zip(states, states[1:]):
        if a in idx and b in idx:
            m[idx[a], idx[b]] += 1
    probs = (m / np.maximum(1, m.sum(axis=1, keepdims=True))).round(4)
    return {"labels": list(labels), "counts": m.tolist(), "probabilities": probs.tolist()}


def run_lengths(states: Sequence[Any]) -> dict[Any, dict[str, float]]:
    runs: dict[Any, list[int]] = {}
    i = 0
    states = list(states)
    while i < len(states):
        j = i
        while j < len(states) and states[j] == states[i]:
            j += 1
        runs.setdefault(states[i], []).append(j - i)
        i = j
    return {k: {"runs": len(v), "mean": float(np.mean(v)), "median": float(np.median(v)), "max": int(max(v))}
            for k, v in runs.items()}


def kmeans(x: np.ndarray, k: int, *, seed: int = 20261222, iterations: int = 100) -> tuple[np.ndarray, np.ndarray]:
    """Deterministic k-means (k-means++ seeding). Returns (centroids, labels)."""
    rng = np.random.default_rng(seed)
    n = len(x)
    cents = [x[rng.integers(n)]]
    for _ in range(1, k):
        d = np.min([((x - c) ** 2).sum(axis=1) for c in cents], axis=0)
        cents.append(x[rng.choice(n, p=d / d.sum())])
    c = np.array(cents)
    labels = np.zeros(n, dtype=int)
    for _ in range(iterations):
        d = ((x[:, None, :] - c[None, :, :]) ** 2).sum(axis=2)
        new = d.argmin(axis=1)
        if np.array_equal(new, labels) and _ > 0:
            break
        labels = new
        for j in range(k):
            if np.any(labels == j):
                c[j] = x[labels == j].mean(axis=0)
    order = np.argsort(c[:, 0])
    remap = np.empty(k, dtype=int)
    remap[order] = np.arange(k)
    return c[order], remap[labels]


def assign(x: np.ndarray, centroids: np.ndarray) -> np.ndarray:
    return ((x[:, None, :] - centroids[None, :, :]) ** 2).sum(axis=2).argmin(axis=1)


__all__ = ["SE_CLUSTER", "SE_HAC", "STATS_METHOD_VERSION", "assign", "autocorr_grouped", "bh_qvalues",
           "bonferroni", "kmeans", "mean_test", "moments", "norm_sf", "nw_lag", "one_sided_p", "run_lengths",
           "sign_test", "slope_test", "transition_matrix"]
