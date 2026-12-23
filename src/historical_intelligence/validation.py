"""Hypothesis validation for one evidence cell (pipeline stage 4).

Method (documented, deterministic):

* Hypothesis: the mean of `metric` (default net forward return %) over the cell's outcomes has the
  `expected_sign`. Parameters are fixed in advance; nothing is optimised, so the in-sample period is
  a discovery/description period and the out-of-sample period tests whether the same fixed rule
  keeps the same sign.
* Split by SESSION in chronological order: the first `is_fraction` of the dataset's sessions are
  in-sample (IS), the rest out-of-sample (OOS). Outcome windows never cross a session, so no IS
  outcome can observe an OOS candle; any outcome whose exit falls after its period is purged.
* Walk-forward: anchored folds over the same sessions (train = all earlier blocks, test = next
  block). A fold passes when its test block has >= min_samples_per_fold outcomes and the mean has the
  expected sign. Folds with too few samples are not evaluable.
* Multiple testing: every cell evaluated in a run counts as one hypothesis (m). The OOS one-sided
  exact sign test p-value must be <= alpha / m (Bonferroni).
* Overfitting check: OOS mean must retain at least `min_oos_retention` of the IS mean.
* Costs: with require_costs, a cell without both cost and slippage assumptions is EXPLORATORY.

Verdicts: EXPLORATORY when a verdict cannot be reached (costs missing, IS or OOS sample below the
minimum, fewer than 2 evaluable walk-forward folds); VALIDATED when every check passes; REJECTED
otherwise. All minimums and thresholds are configurable and their defaults are PROVISIONAL.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass
from statistics import mean
from typing import Any, Sequence

from .evidence import (
    CONFIDENCE_BELOW_MINIMUM,
    CONFIDENCE_MEETS_MINIMUM,
    STATUS_EXPLORATORY,
    STATUS_REJECTED,
    STATUS_VALIDATED,
)
from .models import HistoricalLabError
from .outcomes import Outcome

METRIC_NET_FORWARD = "net_forward_return_pct"
METRIC_GROSS_FORWARD = "forward_return_pct"
VALIDATION_METHOD_VERSION = "validation.v1"


@dataclass(frozen=True)
class ValidationConfig:
    min_samples_in_sample: int = 30
    min_samples_out_of_sample: int = 20
    is_fraction: float = 0.7
    walk_forward_folds: int = 4
    min_samples_per_fold: int = 5
    min_walk_forward_pass_fraction: float = 0.75
    alpha: float = 0.05
    min_oos_retention: float = 0.5
    require_costs: bool = True
    max_evidence_age_days: int = 90
    parameter_status: str = "PROVISIONAL"

    def validate(self) -> None:
        if self.min_samples_in_sample < 1 or self.min_samples_out_of_sample < 1 or self.min_samples_per_fold < 1:
            raise HistoricalLabError("sample minimums must be >= 1")
        if not 0.3 <= self.is_fraction <= 0.9:
            raise HistoricalLabError("is_fraction must be between 0.3 and 0.9")
        if not 2 <= self.walk_forward_folds <= 10:
            raise HistoricalLabError("walk_forward_folds must be between 2 and 10")
        if not 0 < self.alpha < 1 or not 0 <= self.min_walk_forward_pass_fraction <= 1:
            raise HistoricalLabError("alpha and pass fraction must be within (0, 1)")
        if self.max_evidence_age_days < 1:
            raise HistoricalLabError("max_evidence_age_days must be >= 1")

    def fingerprint(self) -> str:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class Hypothesis:
    statement: str
    metric: str = METRIC_NET_FORWARD
    expected_sign: int = 1

    def validate(self) -> None:
        if not self.statement.strip():
            raise HistoricalLabError("hypothesis statement is required")
        if self.metric not in (METRIC_NET_FORWARD, METRIC_GROSS_FORWARD):
            raise HistoricalLabError(f"unknown metric {self.metric!r}")
        if self.expected_sign not in (1, -1):
            raise HistoricalLabError("expected_sign must be +1 or -1")


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class ValidationResult:
    status: str
    reasons: tuple[str, ...]
    checks: tuple[Check, ...]
    in_sample: dict[str, Any]
    out_of_sample: dict[str, Any]
    walk_forward: tuple[dict[str, Any], ...]
    hypotheses_in_run: int
    adjusted_alpha: float
    oos_sign_test_p: float | None
    confidence_classification: str
    config_fingerprint: str
    purged: int

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["checks"] = [asdict(c) for c in self.checks]
        return d


def sign_test_p(positives: int, negatives: int) -> float | None:
    """One-sided exact binomial P(X >= positives | n, 0.5); zeros are dropped."""
    n = positives + negatives
    if n == 0:
        return None
    return sum(math.comb(n, k) for k in range(positives, n + 1)) / 2 ** n


def _values(outcomes: Sequence[Outcome], metric: str) -> list[float]:
    return [v for v in (getattr(o, metric) for o in outcomes) if v is not None]


def _block(outcomes: Sequence[Outcome], metric: str, sessions: Sequence[str]) -> dict[str, Any]:
    vals = _values(outcomes, metric)
    return {"first_session": sessions[0] if sessions else None, "last_session": sessions[-1] if sessions else None,
            "session_count": len(sessions), "sample_count": len(vals),
            "mean": round(mean(vals), 6) if vals else None,
            "positive": sum(1 for v in vals if v > 0), "negative": sum(1 for v in vals if v < 0)}


def _in_period(outcomes: Sequence[Outcome], sessions: Sequence[str]) -> tuple[list[Outcome], int]:
    if not sessions:
        return [], 0
    first, last = sessions[0], sessions[-1]
    kept, purged = [], 0
    for o in outcomes:
        if first <= o.session <= last:
            if o.exit_ts[:10] > last:
                purged += 1
                continue
            kept.append(o)
    return kept, purged


def split_blocks(outcomes: Sequence[Outcome], *, sessions: Sequence[str], config: ValidationConfig,
                 metric: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """IS and OOS descriptive blocks for `metric` on the same chronological split validate_cell uses."""
    sessions = sorted(set(sessions))
    k = max(1, int(len(sessions) * config.is_fraction))
    is_out, _ = _in_period(outcomes, sessions[:k])
    oos_out, _ = _in_period(outcomes, sessions[k:])
    return _block(is_out, metric, sessions[:k]), _block(oos_out, metric, sessions[k:])


def walk_forward_blocks(sessions: Sequence[str], folds: int) -> list[tuple[list[str], list[str]]]:
    blocks = folds + 1
    size = max(1, len(sessions) // blocks)
    out = []
    for i in range(folds):
        train = list(sessions[: size * (i + 1)])
        test = list(sessions[size * (i + 1): size * (i + 2)] if i < folds - 1 else sessions[size * (i + 1):])
        out.append((train, test))
    return out


def validate_cell(outcomes: Sequence[Outcome], *, sessions: Sequence[str], hypothesis: Hypothesis,
                  config: ValidationConfig, hypotheses_in_run: int, costs_known: bool) -> ValidationResult:
    config.validate()
    hypothesis.validate()
    sessions = sorted(set(sessions))
    sign = hypothesis.expected_sign
    m = max(1, hypotheses_in_run)
    adj_alpha = config.alpha / m
    k = max(1, int(len(sessions) * config.is_fraction))
    is_sessions, oos_sessions = sessions[:k], sessions[k:]
    is_out, p1 = _in_period(outcomes, is_sessions)
    oos_out, p2 = _in_period(outcomes, oos_sessions)
    is_b = _block(is_out, hypothesis.metric, is_sessions)
    oos_b = _block(oos_out, hypothesis.metric, oos_sessions)

    wf = []
    for i, (train, test) in enumerate(walk_forward_blocks(sessions, config.walk_forward_folds), start=1):
        test_out, _ = _in_period(outcomes, test)
        tb = _block(test_out, hypothesis.metric, test)
        evaluable = tb["sample_count"] >= config.min_samples_per_fold
        tb.update({"fold": i, "train_sessions": len(train), "evaluable": evaluable,
                   "passed": bool(evaluable and tb["mean"] is not None and tb["mean"] * sign > 0)})
        wf.append(tb)

    n_total = is_b["sample_count"] + oos_b["sample_count"]
    confidence = (CONFIDENCE_MEETS_MINIMUM
                  if is_b["sample_count"] >= config.min_samples_in_sample
                  and oos_b["sample_count"] >= config.min_samples_out_of_sample else CONFIDENCE_BELOW_MINIMUM)
    pos, neg = (oos_b["positive"], oos_b["negative"]) if sign > 0 else (oos_b["negative"], oos_b["positive"])
    p_value = sign_test_p(pos, neg)

    def result(status: str, reasons: list[str], checks: list[Check]) -> ValidationResult:
        return ValidationResult(status, tuple(reasons), tuple(checks), is_b, oos_b, tuple(wf), m, adj_alpha,
                                None if p_value is None else round(p_value, 8), confidence, config.fingerprint(),
                                p1 + p2)

    pending: list[str] = []
    if config.require_costs and not costs_known:
        pending.append("cost and slippage assumptions not supplied; net results unavailable")
    if hypothesis.metric == "net_forward_return_pct" and not costs_known:
        pending.append("hypothesis metric is net return but costs are unknown")
    if is_b["sample_count"] < config.min_samples_in_sample:
        pending.append(f"in-sample n={is_b['sample_count']} < {config.min_samples_in_sample} (PROVISIONAL minimum)")
    if oos_b["sample_count"] < config.min_samples_out_of_sample:
        pending.append(f"out-of-sample n={oos_b['sample_count']} < {config.min_samples_out_of_sample} "
                       "(PROVISIONAL minimum)")
    evaluable = [f for f in wf if f["evaluable"]]
    if len(evaluable) < 2:
        pending.append(f"only {len(evaluable)} walk-forward fold(s) have >= {config.min_samples_per_fold} samples")
    if pending:
        return result(STATUS_EXPLORATORY, pending + [f"total n={n_total}"], [])

    checks = [
        Check("in_sample_direction", is_b["mean"] * sign > 0, f"IS mean {is_b['mean']} (expected sign {sign:+d})"),
        Check("out_of_sample_direction", oos_b["mean"] * sign > 0,
              f"OOS mean {oos_b['mean']} (expected sign {sign:+d})"),
        Check("oos_sign_test_bonferroni", p_value is not None and p_value <= adj_alpha,
              f"one-sided sign test p={p_value:.6g} vs alpha/m={adj_alpha:.6g} (m={m})"),
    ]
    if is_b["mean"] * sign > 0:
        retention = (oos_b["mean"] * sign) / (is_b["mean"] * sign)
        checks.append(Check("oos_retention", retention >= config.min_oos_retention,
                            f"OOS/IS retention {retention:.3f} vs minimum {config.min_oos_retention}"))
    passed_frac = sum(1 for f in evaluable if f["passed"]) / len(evaluable)
    checks.append(Check("walk_forward_consistency", passed_frac >= config.min_walk_forward_pass_fraction,
                        f"{sum(1 for f in evaluable if f['passed'])}/{len(evaluable)} evaluable folds hold the "
                        f"expected sign (minimum fraction {config.min_walk_forward_pass_fraction})"))
    failed = [c for c in checks if not c.passed]
    if failed:
        return result(STATUS_REJECTED, [f"{c.name}: {c.detail}" for c in failed], checks)
    return result(STATUS_VALIDATED, ["all configured checks passed (thresholds PROVISIONAL)"], checks)


__all__ = ["Check", "Hypothesis", "METRIC_GROSS_FORWARD", "METRIC_NET_FORWARD", "VALIDATION_METHOD_VERSION",
           "ValidationConfig", "split_blocks",
           "ValidationResult", "sign_test_p", "validate_cell", "walk_forward_blocks"]
