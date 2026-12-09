"""Pure standard-library, Decimal-first statistical math and resampling for L7.5."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
import random
from typing import Sequence

from src.research.lab.exceptions import StatisticalValidationError
from src.research.lab.stats_models import (
    BOOTSTRAP_METHOD_IID,
    BOOTSTRAP_METHOD_MOVING_BLOCK,
    BOOTSTRAP_METHOD_SESSION_BLOCK,
    CORRECTION_BENJAMINI_HOCHBERG,
    CORRECTION_BONFERRONI,
    CORRECTION_HOLM,
    ConfidenceIntervalResult,
    DescriptiveSummary,
    EffectSizeResult,
    HypothesisTestResult,
    MultipleTestingResult,
    VALID_BOOTSTRAP_METHODS,
    VALID_CORRECTION_METHODS,
)

ZERO = Decimal("0")
ONE = Decimal("1")
TWO = Decimal("2")


def to_decimal_sequence(values: Sequence[Decimal | int | float | str]) -> tuple[Decimal, ...]:
    """Validate and convert a sequence of numeric observations to finite Decimals."""
    out: list[Decimal] = []
    for item in values:
        if isinstance(item, bool):
            raise StatisticalValidationError("Boolean values are not valid numeric observations.")
        try:
            dec = item if isinstance(item, Decimal) else Decimal(str(item))
        except (InvalidOperation, ValueError) as error:
            raise StatisticalValidationError(f"Invalid numeric observation {item!r}: {error}") from error
        if not dec.is_finite():
            raise StatisticalValidationError(f"Non-finite numeric observation: {item!r}")
        out.append(dec)
    return tuple(out)


def decimal_mean(values: Sequence[Decimal]) -> Decimal | None:
    if not values:
        return None
    return sum(values, ZERO) / Decimal(len(values))


def decimal_quantile(sorted_values: Sequence[Decimal], q: Decimal) -> Decimal | None:
    """Linear-interpolation quantile (R type 7 / NumPy linear) in Decimal."""
    n = len(sorted_values)
    if n == 0:
        return None
    if n == 1:
        return sorted_values[0]
    pos = q * Decimal(n - 1)
    lo = int(pos)
    hi = min(lo + 1, n - 1)
    frac = pos - Decimal(lo)
    return sorted_values[lo] + frac * (sorted_values[hi] - sorted_values[lo])


def decimal_median(sorted_values: Sequence[Decimal]) -> Decimal | None:
    return decimal_quantile(sorted_values, Decimal("0.5"))


def decimal_sample_variance(values: Sequence[Decimal]) -> Decimal | None:
    """Unbiased sample variance (N - 1 denominator) in Decimal."""
    n = len(values)
    if n < 2:
        return None
    m = decimal_mean(values)
    assert m is not None
    ss = sum(((x - m) * (x - m) for x in values), ZERO)
    return ss / Decimal(n - 1)


def decimal_sample_std(values: Sequence[Decimal]) -> Decimal | None:
    """Sample standard deviation using Decimal.sqrt() (no float conversion)."""
    var = decimal_sample_variance(values)
    if var is None:
        return None
    return var.sqrt()


def compute_descriptive_summary(
    name: str,
    values: Sequence[Decimal | int | float | str],
    *,
    missing_count: int = 0,
) -> DescriptiveSummary:
    """Compute Decimal-first descriptive statistics and IQR outlier count."""
    decs = to_decimal_sequence(values)
    n = len(decs)
    if n == 0:
        return DescriptiveSummary(
            name=name,
            count=0,
            missing_count=missing_count,
            mean=None,
            median=None,
            std_dev=None,
            variance=None,
            minimum=None,
            maximum=None,
            q25=None,
            q75=None,
            iqr=None,
            p05=None,
            p95=None,
            iqr_outlier_count=0,
        )
    ordered = sorted(decs)
    q25 = decimal_quantile(ordered, Decimal("0.25"))
    q75 = decimal_quantile(ordered, Decimal("0.75"))
    assert q25 is not None and q75 is not None
    iqr = q75 - q25
    lower_fence = q25 - Decimal("1.5") * iqr
    upper_fence = q75 + Decimal("1.5") * iqr
    outliers = sum(1 for x in ordered if x < lower_fence or x > upper_fence)

    return DescriptiveSummary(
        name=name,
        count=n,
        missing_count=missing_count,
        mean=decimal_mean(ordered),
        median=decimal_median(ordered),
        std_dev=decimal_sample_std(ordered),
        variance=decimal_sample_variance(ordered),
        minimum=ordered[0],
        maximum=ordered[-1],
        q25=q25,
        q75=q75,
        iqr=iqr,
        p05=decimal_quantile(ordered, Decimal("0.05")),
        p95=decimal_quantile(ordered, Decimal("0.95")),
        iqr_outlier_count=outliers,
    )


def compute_effect_sizes(
    comparison_name: str,
    group_a_name: str,
    group_a: Sequence[Decimal],
    group_b_name: str,
    group_b: Sequence[Decimal],
) -> EffectSizeResult:
    """Compute parametric (Cohen's d, Hedges' g) and non-parametric (Cliff's delta) effect sizes."""
    notes: list[str] = []
    if not group_a or not group_b:
        return EffectSizeResult(
            comparison_name=comparison_name,
            group_a_name=group_a_name,
            group_b_name=group_b_name,
            mean_difference=None,
            relative_difference_pct=None,
            cohens_d=None,
            hedges_g=None,
            cliffs_delta=None,
            notes=("empty_group_effect_size_undefined",),
        )

    mean_a = decimal_mean(group_a)
    mean_b = decimal_mean(group_b)
    assert mean_a is not None and mean_b is not None
    mean_diff = mean_a - mean_b

    if mean_b == ZERO:
        rel_diff = None
        notes.append("relative_difference_undefined_when_reference_mean_is_zero")
    else:
        rel_diff = (mean_diff / abs(mean_b)) * Decimal("100")

    na, nb = len(group_a), len(group_b)
    cohens_d: Decimal | None = None
    hedges_g: Decimal | None = None
    if na >= 2 and nb >= 2:
        var_a = decimal_sample_variance(group_a)
        var_b = decimal_sample_variance(group_b)
        assert var_a is not None and var_b is not None
        pooled_var = (Decimal(na - 1) * var_a + Decimal(nb - 1) * var_b) / Decimal(na + nb - 2)
        if pooled_var == ZERO:
            notes.append("zero_pooled_variance_standardized_effect_undefined")
        else:
            pooled_sd = pooled_var.sqrt()
            cohens_d = mean_diff / pooled_sd
            df = na + nb - 2
            correction = ONE - (Decimal("3") / Decimal(4 * df - 1)) if df > 1 else ONE
            hedges_g = cohens_d * correction
    else:
        notes.append("insufficient_group_size_for_standardized_mean_difference")

    # Cliff's delta: ( #(a > b) - #(a < b) ) / (na * nb)
    greater = 0
    less = 0
    for a in group_a:
        for b in group_b:
            if a > b:
                greater += 1
            elif a < b:
                less += 1
    cliffs_delta = Decimal(greater - less) / Decimal(na * nb)

    return EffectSizeResult(
        comparison_name=comparison_name,
        group_a_name=group_a_name,
        group_b_name=group_b_name,
        mean_difference=mean_diff,
        relative_difference_pct=rel_diff,
        cohens_d=cohens_d,
        hedges_g=hedges_g,
        cliffs_delta=cliffs_delta,
        notes=tuple(notes),
    )


def lag1_autocorrelation(values: Sequence[Decimal]) -> Decimal | None:
    """Compute sample lag-1 autocorrelation r_1 in Decimal."""
    n = len(values)
    if n < 3:
        return None
    m = decimal_mean(values)
    assert m is not None
    denom = sum(((x - m) * (x - m) for x in values), ZERO)
    if denom == ZERO:
        return None
    num = sum(((values[i] - m) * (values[i - 1] - m) for i in range(1, n)), ZERO)
    return num / denom


def _session_blocks(session_labels: Sequence[str]) -> list[list[int]]:
    """Partition indices into contiguous same-session runs (never crossing session boundaries)."""
    blocks: list[list[int]] = []
    current_label: str | None = None
    current_indices: list[int] = []
    for idx, label in enumerate(session_labels):
        if current_label is None or label == current_label:
            current_label = label
            current_indices.append(idx)
        else:
            blocks.append(current_indices)
            current_label = label
            current_indices = [idx]
    if current_indices:
        blocks.append(current_indices)
    return blocks


def _resample_indices(
    n: int,
    rng: random.Random,
    method: str,
    block_size: int,
    session_labels: Sequence[str] | None = None,
) -> list[int]:
    if method == BOOTSTRAP_METHOD_IID or block_size <= 1 or n <= 2:
        return [rng.randrange(n) for _ in range(n)]

    if session_labels is not None and len(session_labels) == n:
        # Session-aware block resampling: sample contiguous blocks strictly within sessions.
        sessions = _session_blocks(session_labels)
        candidate_blocks: list[list[int]] = []
        for sess_idxs in sessions:
            s_len = len(sess_idxs)
            eff = min(block_size, s_len)
            if s_len == eff:
                candidate_blocks.append(sess_idxs)
            else:
                for start in range(s_len - eff + 1):
                    candidate_blocks.append(sess_idxs[start : start + eff])
        indices: list[int] = []
        while len(indices) < n:
            chosen = candidate_blocks[rng.randrange(len(candidate_blocks))]
            for idx in chosen:
                indices.append(idx)
                if len(indices) == n:
                    break
        return indices

    # Non-wrapping moving-block bootstrap within a single contiguous series
    eff_block = min(block_size, n)
    max_start = max(0, n - eff_block)
    indices = []
    while len(indices) < n:
        start = rng.randrange(max_start + 1)
        for offset in range(eff_block):
            indices.append(start + offset)
            if len(indices) == n:
                break
    return indices


def bootstrap_confidence_interval(
    target_name: str,
    values: Sequence[Decimal],
    *,
    statistic_name: str = "mean",
    confidence_level: Decimal = Decimal("0.95"),
    resamples: int = 1000,
    seed: int = 42,
    method: str = BOOTSTRAP_METHOD_MOVING_BLOCK,
    block_size: int | None = None,
    session_labels: Sequence[str] | None = None,
) -> ConfidenceIntervalResult:
    """Compute a deterministic seeded bootstrap confidence interval."""
    if method not in VALID_BOOTSTRAP_METHODS:
        raise StatisticalValidationError(f"Unsupported bootstrap method: {method!r}")
    if not (ZERO < confidence_level < ONE):
        raise StatisticalValidationError("confidence_level must be strictly between 0 and 1.")
    if resamples < 1:
        raise StatisticalValidationError("bootstrap_resamples must be >= 1.")
    if session_labels is not None and len(session_labels) != len(values):
        raise StatisticalValidationError("session_labels length must match values length.")

    n = len(values)
    eff_block = block_size if block_size is not None else max(2, int(n ** (1 / 3))) if n >= 4 else 1
    stat_fn = decimal_mean if statistic_name == "mean" else lambda seq: decimal_median(sorted(seq))
    point = stat_fn(values)

    if n < 5:
        return ConfidenceIntervalResult(
            target_name=target_name,
            statistic_name=statistic_name,
            method=method,
            confidence_level=confidence_level,
            point_estimate=point,
            lower_bound=None,
            upper_bound=None,
            resamples=resamples,
            seed=seed,
            block_size=eff_block if method != BOOTSTRAP_METHOD_IID else None,
            is_valid=False,
            warnings=(f"insufficient_sample_for_bootstrap:n={n}",),
        )

    if method == BOOTSTRAP_METHOD_SESSION_BLOCK and session_labels is not None:
        sessions = _session_blocks(session_labels)
        if max(len(s) for s in sessions) < 2:
            return ConfidenceIntervalResult(
                target_name=target_name,
                statistic_name=statistic_name,
                method=method,
                confidence_level=confidence_level,
                point_estimate=point,
                lower_bound=None,
                upper_bound=None,
                resamples=resamples,
                seed=seed,
                block_size=eff_block,
                is_valid=False,
                warnings=("insufficient_within_session_observations_for_block_bootstrap",),
            )

    rng = random.Random(seed)
    estimates: list[Decimal] = []
    for _ in range(resamples):
        idxs = _resample_indices(n, rng, method, eff_block, session_labels=session_labels)
        sample = [values[i] for i in idxs]
        est = stat_fn(sample)
        assert est is not None
        estimates.append(est)

    estimates.sort()
    alpha_half = (ONE - confidence_level) / TWO
    lower = decimal_quantile(estimates, alpha_half)
    upper = decimal_quantile(estimates, ONE - alpha_half)
    warnings: list[str] = []
    if n < 30:
        warnings.append(f"small_sample_bootstrap_warning:n={n}")
    if len(set(values)) == 1:
        warnings.append("constant_sample_degenerate_interval")

    return ConfidenceIntervalResult(
        target_name=target_name,
        statistic_name=statistic_name,
        method=method,
        confidence_level=confidence_level,
        point_estimate=point,
        lower_bound=lower,
        upper_bound=upper,
        resamples=resamples,
        seed=seed,
        block_size=eff_block if method != BOOTSTRAP_METHOD_IID else None,
        is_valid=True,
        warnings=tuple(warnings),
    )


def two_sample_permutation_test(
    test_name: str,
    group_a: Sequence[Decimal],
    group_b: Sequence[Decimal],
    *,
    null_hypothesis: str,
    alternative_hypothesis: str,
    resamples: int = 1000,
    seed: int = 42,
) -> HypothesisTestResult:
    """Two-sided seeded permutation test on difference in group means."""
    if resamples < 1:
        raise StatisticalValidationError("permutation_resamples must be >= 1.")
    na, nb = len(group_a), len(group_b)
    limitations: list[str] = []
    if na < 2 or nb < 2:
        limitations.append(f"insufficient_group_sizes:na={na},nb={nb}")
        return HypothesisTestResult(
            test_name=test_name,
            null_hypothesis=null_hypothesis,
            alternative_hypothesis=alternative_hypothesis,
            assumptions=(
                "Exchangeability of observations across groups under H0.",
                "Two-sided test statistic: |mean(A) - mean(B)|.",
            ),
            test_statistic=None,
            p_value=None,
            resamples=resamples,
            seed=seed,
            sample_size_limitations=tuple(limitations),
            interpretation_restrictions=(
                "Statistical significance does not establish causality or trading profitability.",
            ),
        )

    mean_a = decimal_mean(group_a)
    mean_b = decimal_mean(group_b)
    assert mean_a is not None and mean_b is not None
    obs_diff = mean_a - mean_b
    abs_obs = abs(obs_diff)

    combined = list(group_a) + list(group_b)
    total_sum = sum(combined, ZERO)
    rng = random.Random(seed)
    extreme_count = 0

    for _ in range(resamples):
        perm = list(combined)
        rng.shuffle(perm)
        sum_a = sum(perm[:na], ZERO)
        sum_b = total_sum - sum_a
        perm_diff = (sum_a / Decimal(na)) - (sum_b / Decimal(nb))
        if abs(perm_diff) >= abs_obs:
            extreme_count += 1

    # Phipson & Smyth (2010) finite-sample valid p-value: (k + 1) / (R + 1)
    p_val = Decimal(extreme_count + 1) / Decimal(resamples + 1)

    if na < 10 or nb < 10:
        limitations.append(f"small_group_sizes:na={na},nb={nb}")
    if na != nb:
        limitations.append(f"unequal_group_sizes:na={na},nb={nb}")

    return HypothesisTestResult(
        test_name=test_name,
        null_hypothesis=null_hypothesis,
        alternative_hypothesis=alternative_hypothesis,
        assumptions=(
            "Exchangeability of group labels under the null hypothesis.",
            "Time-series dependence or overlapping windows may violate exchangeability.",
            "Two-sided test statistic: mean(A) - mean(B); p-value = (k + 1) / (R + 1).",
        ),
        test_statistic=obs_diff,
        p_value=p_val,
        resamples=resamples,
        seed=seed,
        sample_size_limitations=tuple(limitations),
        interpretation_restrictions=(
            "P-value is conditional on exchangeability under H0.",
            "Statistical significance does not imply practical importance, causality, or trading profitability.",
        ),
    )


def adjust_p_values(
    *,
    family_name: str,
    family_rationale: str,
    test_names: Sequence[str],
    p_values: Sequence[Decimal | float | str],
    method: str = CORRECTION_HOLM,
    alpha: Decimal = Decimal("0.05"),
) -> MultipleTestingResult:
    """Apply Bonferroni, Holm, or Benjamini-Hochberg adjustment to an explicit test family."""
    if method not in VALID_CORRECTION_METHODS:
        raise StatisticalValidationError(f"Unsupported correction method: {method!r}")
    if len(test_names) != len(p_values):
        raise StatisticalValidationError("test_names and p_values must have equal length.")
    if not test_names:
        raise StatisticalValidationError("Multiple-testing family must contain at least one test.")

    raw_ps = to_decimal_sequence(p_values)
    for p in raw_ps:
        if p < ZERO or p > ONE:
            raise StatisticalValidationError(f"P-value must be in [0, 1], got {p}.")

    m = len(raw_ps)
    adjusted = [ZERO] * m

    if method == CORRECTION_BONFERRONI:
        for i, p in enumerate(raw_ps):
            adjusted[i] = min(ONE, p * Decimal(m))
    elif method == CORRECTION_HOLM:
        indexed = sorted(enumerate(raw_ps), key=lambda pair: pair[1])
        running_max = ZERO
        for rank, (orig_idx, p) in enumerate(indexed):
            val = min(ONE, p * Decimal(m - rank))
            running_max = max(running_max, val)
            adjusted[orig_idx] = running_max
    elif method == CORRECTION_BENJAMINI_HOCHBERG:
        indexed = sorted(enumerate(raw_ps), key=lambda pair: pair[1], reverse=True)
        running_min = ONE
        for rev_pos, (orig_idx, p) in enumerate(indexed):
            rank = m - rev_pos  # m down to 1
            val = min(ONE, (p * Decimal(m)) / Decimal(rank))
            running_min = min(running_min, val)
            adjusted[orig_idx] = running_min

    rejected = tuple(adj <= alpha for adj in adjusted)
    return MultipleTestingResult(
        family_name=family_name,
        family_rationale=family_rationale,
        method=method,
        alpha=alpha,
        test_count=m,
        test_names=tuple(test_names),
        original_p_values=raw_ps,
        adjusted_p_values=tuple(adjusted),
        rejected=rejected,
    )


__all__ = [
    "adjust_p_values",
    "bootstrap_confidence_interval",
    "compute_descriptive_summary",
    "compute_effect_sizes",
    "decimal_mean",
    "decimal_median",
    "decimal_quantile",
    "decimal_sample_std",
    "decimal_sample_variance",
    "lag1_autocorrelation",
    "to_decimal_sequence",
    "two_sample_permutation_test",
]
