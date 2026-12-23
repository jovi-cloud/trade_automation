"""Historical labelled regime validation interface for Market Regime Intelligence v1."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Sequence

from src.market_data.models import MarketBar
from src.market_regime.classifier import MarketRegimeClassifier, _bar_completion
from src.market_regime.models import (
    ALL_PRIMARY_REGIMES,
    REGIME_TRANSITIONAL_UNCERTAIN,
    REGIME_TRENDING_BEARISH,
    REGIME_TRENDING_BULLISH,
    REGIME_UNKNOWN_STALE_OR_UNAVAILABLE,
    RegimeConfig,
)

LABEL_VERIFIED = "VERIFIED"
LABEL_PROVISIONAL = "PROVISIONAL"
LABEL_UNLABELLED = "UNLABELLED"


@dataclass(frozen=True)
class LabelledRegimeSample:
    eval_time: datetime
    reference_regime: str
    label_status: str = LABEL_PROVISIONAL


@dataclass(frozen=True)
class RegimeValidationMetrics:
    total_samples: int
    verified_label_count: int
    provisional_label_count: int
    unlabelled_count: int
    confusion_matrix: dict[str, dict[str, int]]
    precision_by_regime: dict[str, float]
    recall_by_regime: dict[str, float]
    f1_by_regime: dict[str, float]
    overall_accuracy: float
    false_directional_classifications: int
    false_regime_transitions: int
    unknown_stale_count: int
    timeframe_agreement_counts: dict[str, int]
    mean_predicted_persistence: float
    uncertain_or_unknown_share: float
    reference_labels_verified: bool


def evaluate_regime_predictions(
    bars_5m: Sequence[MarketBar],
    samples: Sequence[LabelledRegimeSample],
    *,
    config: RegimeConfig = RegimeConfig(),
    reference_labels_verified: bool = False,
) -> RegimeValidationMetrics:
    """Chronologically evaluate MarketRegimeClassifier against labelled samples (causal)."""
    ordered = sorted(samples, key=lambda s: s.eval_time)
    clf = MarketRegimeClassifier(config=config)
    confusion: dict[str, dict[str, int]] = {}
    tp = Counter()
    pred_counts = Counter()
    true_counts = Counter()
    agreement_counts = Counter()
    preds: list[str] = []
    trues: list[str] = []
    persistences: list[int] = []

    verified_cnt = 0
    provisional_cnt = 0
    unlabelled_cnt = 0
    false_directional = 0
    unknown_cnt = 0

    for s in ordered:
        if s.label_status == LABEL_VERIFIED:
            verified_cnt += 1
        elif s.label_status == LABEL_PROVISIONAL:
            provisional_cnt += 1
        else:
            unlabelled_cnt += 1

        causal_bars = [b for b in bars_5m if b.is_complete and _bar_completion(b) <= s.eval_time]
        ctx = clf.classify(causal_bars, now=s.eval_time)
        p = ctx.regime
        t = s.reference_regime
        if t not in ALL_PRIMARY_REGIMES and s.label_status != LABEL_UNLABELLED:
            raise ValueError(f"Unknown reference regime label: {t}")

        agreement_counts[ctx.timeframe_agreement] += 1
        if p == REGIME_UNKNOWN_STALE_OR_UNAVAILABLE:
            unknown_cnt += 1

        if s.label_status != LABEL_UNLABELLED:
            confusion.setdefault(t, {})
            confusion[t][p] = confusion[t].get(p, 0) + 1
            pred_counts[p] += 1
            true_counts[t] += 1
            if p == t:
                tp[t] += 1
            if (p == REGIME_TRENDING_BULLISH and t == REGIME_TRENDING_BEARISH) or (
                p == REGIME_TRENDING_BEARISH and t == REGIME_TRENDING_BULLISH
            ):
                false_directional += 1
            preds.append(p)
            trues.append(t)
        persistences.append(ctx.regime_persistence)

    precision: dict[str, float] = {}
    recall: dict[str, float] = {}
    f1: dict[str, float] = {}
    for reg in sorted(set(pred_counts.keys()) | set(true_counts.keys())):
        pr = tp[reg] / pred_counts[reg] if pred_counts[reg] else 0.0
        rc = tp[reg] / true_counts[reg] if true_counts[reg] else 0.0
        f1_val = (2 * pr * rc / (pr + rc)) if (pr + rc) > 0 else 0.0
        precision[reg] = round(pr, 4)
        recall[reg] = round(rc, 4)
        f1[reg] = round(f1_val, 4)

    false_transitions = 0
    for i in range(1, len(preds)):
        if trues[i] == trues[i - 1] and preds[i] != preds[i - 1]:
            false_transitions += 1

    labelled_n = len(preds)
    correct_n = sum(tp.values())
    overall_acc = round(correct_n / labelled_n, 4) if labelled_n else 0.0
    uncertain_count = sum(
        1
        for p in preds
        if p in (REGIME_TRANSITIONAL_UNCERTAIN, REGIME_UNKNOWN_STALE_OR_UNAVAILABLE)
    )
    all_n = len(ordered)
    return RegimeValidationMetrics(
        total_samples=all_n,
        verified_label_count=verified_cnt,
        provisional_label_count=provisional_cnt,
        unlabelled_count=unlabelled_cnt,
        confusion_matrix=confusion,
        precision_by_regime=precision,
        recall_by_regime=recall,
        f1_by_regime=f1,
        overall_accuracy=overall_acc,
        false_directional_classifications=false_directional,
        false_regime_transitions=false_transitions,
        unknown_stale_count=unknown_cnt,
        timeframe_agreement_counts=dict(agreement_counts),
        mean_predicted_persistence=round(sum(persistences) / all_n, 2) if all_n else 0.0,
        uncertain_or_unknown_share=round(uncertain_count / labelled_n, 4) if labelled_n else 0.0,
        reference_labels_verified=bool(reference_labels_verified and verified_cnt == all_n and all_n > 0),
    )
