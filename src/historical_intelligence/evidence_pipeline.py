"""Historical evidence pipeline: detection -> outcome measurement -> statistics -> validation -> publication.

Each stage is a separate function over immutable inputs, so every stage can be tested and reproduced
on its own. The pipeline runs only on clean candles of a stored dataset whose permission was checked
at ingestion; genuine datasets are re-checked against the current permission record before a run.
Evidence from SYNTHETIC_TEST_FIXTURE datasets is published with its synthetic partition and label
and is never eligible as live evidence (the provider rejects it).

Cells: one per (pattern, direction, horizon, regime key | ALL, time-of-day segment | ALL). Every cell
with at least one outcome counts toward the multiple-testing denominator m.

Reproducibility: every run carries a configuration fingerprint and a results hash over the
deterministic content of its records (identifiers and timestamps excluded). Re-running the same
dataset with the same configuration reproduces the results hash and does not publish a duplicate
version. A run publishes with a supersede scope, so keys an earlier run produced but this run did not
are marked STALE.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from typing import Any, Sequence

from .definitions import ALL, RegimeDefinition, TimeOfDayDefinition, regime_from_context
from .evidence import (
    CONFIDENCE_NOT_ASSESSED,
    STATUS_EXPLORATORY,
    STATUS_STALE,
    STATUS_VALIDATED,
    STATUS_VALIDATING,
    EvidenceRecord,
)
from .evidence_store import EvidenceStore
from .models import ENGINE_VERSION, PARTITION_GENUINE, SYNTHETIC_INSTRUMENT, Candle, HistoricalLabError
from .outcomes import Outcome, OutcomeConfig, measure_all, summarise
from .patterns import DIRECTION_LABEL, PATTERNS, FeatureCache, PatternDefinition, SetupEvent
from .permissions import evaluate_permission
from .validation import (
    METRIC_GROSS_FORWARD,
    VALIDATION_METHOD_VERSION,
    Hypothesis,
    ValidationConfig,
    split_blocks,
    validate_cell,
)

PIPELINE_VERSION = "evidence_pipeline.v2"
UNDERLYING_INDEX_LIMITATION = (
    "UNDERLYING_INDEX_RESEARCH: outcomes are measured on NIFTY 50 index candles with the approved cost model "
    "applied to a notional index position. They are not option contract prices, spreads, fills or realised "
    "NIFTY options strategy returns, and do not establish executable options profitability.")
_NON_DETERMINISTIC = ("evidence_id", "version", "lineage_parent", "research_run_id", "created_at")


@dataclass(frozen=True)
class ResearchRunConfig:
    instrument: str | None = None
    timeframe: str = "5m"
    pattern_ids: tuple[str, ...] = ()
    outcome: OutcomeConfig = field(default_factory=OutcomeConfig)
    validation: ValidationConfig = field(default_factory=ValidationConfig)
    regime: RegimeDefinition = field(default_factory=RegimeDefinition)
    tod: TimeOfDayDefinition = field(default_factory=TimeOfDayDefinition)
    condition_on_regime: bool = True
    condition_on_tod: bool = True

    def describe(self) -> dict[str, Any]:
        return {"instrument": self.instrument, "timeframe": self.timeframe, "pattern_ids": list(self.pattern_ids),
                "outcome": asdict(self.outcome), "validation": asdict(self.validation),
                "regime": self.regime.describe(), "tod": self.tod.describe(),
                "condition_on_regime": self.condition_on_regime, "condition_on_tod": self.condition_on_tod,
                "pipeline_version": PIPELINE_VERSION, "validation_method_version": VALIDATION_METHOD_VERSION}

    def fingerprint(self) -> str:
        return hashlib.sha256(json.dumps(self.describe(), sort_keys=True, default=str).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CellKey:
    pattern_id: str
    direction: str
    horizon: int
    regime_key: str
    tod_segment: str


@dataclass(frozen=True)
class RunReport:
    run_id: str
    dataset_id: str
    partition: str
    events_by_pattern: dict[str, int]
    cells_evaluated: int
    status_counts: dict[str, int]
    evidence_ids: tuple[str, ...]
    published: bool
    config_fingerprint: str = ""
    results_hash: str = ""
    duplicate_of: str | None = None
    candles: int = 0
    sessions: int = 0


def record_material(rec: EvidenceRecord) -> dict[str, Any]:
    """The deterministic content of a record (identifiers, versions and timestamps removed)."""
    return {k: v for k, v in rec.to_dict().items() if k not in _NON_DETERMINISTIC}


def results_hash(records: Sequence[EvidenceRecord]) -> str:
    material = sorted(json.dumps(record_material(r), sort_keys=True, default=str) for r in records)
    return hashlib.sha256("\n".join(material).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------- stage 1: detection


def detect(candles: Sequence[Candle], patterns: Sequence[PatternDefinition], features: FeatureCache
           ) -> dict[str, list[SetupEvent]]:
    return {p.pattern_id: p.detect(features) for p in patterns}


# ---------------------------------------------------------------------- stage 2/3: outcomes and cells


def build_cells(candles: Sequence[Candle], events: dict[str, list[SetupEvent]], features: FeatureCache,
                config: ResearchRunConfig) -> tuple[dict[CellKey, list[Outcome]], dict[CellKey, Any]]:
    contexts = features.contexts
    regimes = [regime_from_context(ctx, config.regime) for ctx in contexts]
    segments = features.segments
    cells: dict[CellKey, list[Outcome]] = defaultdict(list)
    excluded: dict[CellKey, Any] = {}
    for pid, evs in events.items():
        outcomes, excl = measure_all(candles, evs, config.outcome)
        for h, outs in outcomes.items():
            for o in outs:
                direction = DIRECTION_LABEL[o.direction]
                rk = regimes[o.setup_index].key
                seg = segments[o.setup_index]
                keys = {CellKey(pid, direction, h, ALL, ALL)}
                if config.condition_on_regime:
                    keys.add(CellKey(pid, direction, h, rk, ALL))
                if config.condition_on_tod:
                    keys.add(CellKey(pid, direction, h, ALL, seg))
                for k in keys:
                    cells[k].append(o)
            for direction in ("LONG", "SHORT"):
                excluded[CellKey(pid, direction, h, ALL, ALL)] = excl[h]
    return cells, excluded


def _failure_conditions(pattern: PatternDefinition, cfg: OutcomeConfig, summary: dict[str, Any],
                        horizon: int) -> tuple[str, ...]:
    return (
        f"Pattern invalidation: {pattern.invalidation}",
        f"FAILURE: adverse excursion of {cfg.adverse_atr} x ATR({cfg.atr_period}) reached before the favourable "
        f"{cfg.favourable_atr} x ATR level (observed {summary['failure_count']} of {summary['sample_count']}).",
        f"NEITHER: no threshold reached within {horizon} bars (observed {summary['neither_count']}).",
        "Outcome windows end at the session close; truncated windows are excluded.",
    )


class EvidencePipeline:
    """Runs the pipeline for one stored dataset and publishes append-only evidence records."""

    def __init__(self, lab_service: Any, store: EvidenceStore) -> None:
        self.lab = lab_service
        self.store = store

    def _check_dataset(self, dataset_id: str):
        info = self.lab.store.dataset(dataset_id)
        if info is None:
            raise HistoricalLabError(f"dataset {dataset_id} not found")
        if info.partition == PARTITION_GENUINE:
            decision = evaluate_permission(self.lab.store.latest_permission(info.source_id), info.source_id)
            if not decision.allowed:
                raise HistoricalLabError(f"dataset {dataset_id} permission no longer authorised: "
                                         f"{'; '.join(decision.reasons)}")
        return info

    def run(self, dataset_id: str, config: ResearchRunConfig = ResearchRunConfig(), *, publish: bool = True,
            hypothesis_sign: int = 1) -> RunReport:
        config.outcome.validate()
        config.validation.validate()
        info = self._check_dataset(dataset_id)
        qa = self.lab.assess(dataset_id)
        candles = list(qa.clean_candles)
        if len(candles) < 50:
            raise HistoricalLabError(f"only {len(candles)} clean candles; the pipeline needs at least 50")
        instrument = SYNTHETIC_INSTRUMENT if info.is_synthetic else (config.instrument or info.name)
        patterns = [p for p in PATTERNS if not config.pattern_ids or p.pattern_id in config.pattern_ids]
        if not patterns:
            raise HistoricalLabError("no registered pattern selected")
        features = FeatureCache(candles, instrument=instrument, timeframe=config.timeframe, tod=config.tod)
        events = detect(candles, patterns, features)
        cells, excluded = build_cells(candles, events, features, config)
        sessions = sorted({c.session_date.isoformat() for c in candles})
        m = sum(1 for outs in cells.values() if outs)
        run_id = f"R-{uuid.uuid4().hex[:12]}"
        by_id = {p.pattern_id: p for p in patterns}
        status_counts: dict[str, int] = defaultdict(int)
        records: list[tuple[EvidenceRecord, str, str]] = []
        created = self.store.now_iso()
        provenance = {"source_id": info.source_id, "permission_status": info.permission_status,
                      "permission_snapshot": dict(info.permission_snapshot), "label": info.label,
                      "file_sha256": info.file_sha256, "dataset_version": info.version,
                      "first_timestamp": info.first_timestamp, "last_timestamp": info.last_timestamp}
        provenance["dataset_fingerprint"] = {"file_sha256": info.file_sha256, "content_hash": info.content_hash}
        provenance["quality_report_hash"] = qa.report.report_hash
        limitations = list(qa.report.limitations)
        limitations.append("Descriptive historical statistics; not a forecast and not a trading signal.")
        limitations.append(UNDERLYING_INDEX_LIMITATION)
        if not config.outcome.costs_known:
            limitations.append("Costs and/or slippage unknown: net results unavailable; evidence cannot be validated.")
        cfp = config.fingerprint()
        lineage_meta = {"pipeline_version": PIPELINE_VERSION, "outcome_method_version": config.outcome.method_version,
                        "validation_method_version": VALIDATION_METHOD_VERSION, "config_fingerprint": cfp,
                        "cost_model_version": getattr(config.outcome.cost_model, "version", None),
                        "result_basis": getattr(config.outcome.cost_model, "result_basis", "UNDERLYING_INDEX_RESEARCH"),
                        "non_overlapping_samples": config.outcome.non_overlapping}
        for key in sorted(cells, key=lambda k: (k.pattern_id, k.direction, k.horizon, k.regime_key, k.tod_segment)):
            outs = sorted(cells[key], key=lambda o: o.setup_ts)
            if not outs:
                continue
            pattern = by_id[key.pattern_id]
            summary = summarise(outs, costs_known=config.outcome.costs_known,
                                excluded=excluded.get(CellKey(key.pattern_id, key.direction, key.horizon, ALL, ALL)))
            hyp = Hypothesis(f"{key.pattern_id} {key.direction}: mean net forward return over {key.horizon} bars "
                             f"is {'positive' if hypothesis_sign > 0 else 'negative'}", expected_sign=hypothesis_sign)
            verdict = validate_cell(outs, sessions=sessions, hypothesis=hyp, config=config.validation,
                                    hypotheses_in_run=m, costs_known=config.outcome.costs_known)
            status_counts[verdict.status] += 1
            gross_is, gross_oos = split_blocks(outs, sessions=sessions, config=config.validation,
                                               metric=METRIC_GROSS_FORWARD)
            draft = EvidenceRecord(
                evidence_id=f"EV-{uuid.uuid4().hex[:16]}", version=1, lineage_parent=None,
                pattern_id=pattern.pattern_id, pattern_version=pattern.version,
                pattern_fingerprint=pattern.fingerprint(), dataset_id=info.dataset_id,
                dataset_partition=info.partition, dataset_content_hash=info.content_hash,
                quality_report_hash=qa.report.report_hash, provenance=provenance, instrument=instrument,
                timeframe=config.timeframe, direction=key.direction, regime_key=key.regime_key,
                tod_segment=key.tod_segment, regime_definition_version=config.regime.version,
                regime_definition_fingerprint=config.regime.fingerprint(),
                tod_definition_version=config.tod.version, horizon_bars=key.horizon,
                observation_window=("setup decided at the close of bar t from candles[0..t]; underlying "
                                    "assessment over the trailing 20 bars"),
                forward_window=f"entry at open of t+1; {key.horizon} bars, session-bounded",
                sample_count=summary["sample_count"], occurrence_first=summary["first_occurrence"],
                occurrence_last=summary["last_occurrence"], outcome_summary=summary,
                failure_conditions=_failure_conditions(pattern, config.outcome, summary, key.horizon),
                statistical_summary={"hypothesis": asdict(hyp), "in_sample": verdict.in_sample,
                                     "out_of_sample": verdict.out_of_sample,
                                     "gross_in_sample": gross_is, "gross_out_of_sample": gross_oos,
                                     "oos_sign_test_p": verdict.oos_sign_test_p,
                                     "hypotheses_in_run": verdict.hypotheses_in_run,
                                     "adjusted_alpha": verdict.adjusted_alpha},
                validation_status=verdict.status, validation=verdict.to_dict(),
                cost_assumptions=config.outcome.cost_assumptions(),
                confidence_classification=verdict.confidence_classification or CONFIDENCE_NOT_ASSESSED,
                research_run_id=run_id, created_at=created, engine_version=ENGINE_VERSION,
                limitations=tuple(limitations),
                metadata={"validation_config": asdict(config.validation), "max_evidence_age_days":
                          config.validation.max_evidence_age_days, "pattern": pattern.describe(), **lineage_meta},
            )
            records.append((draft, verdict.status, "; ".join(verdict.reasons)))

        report_counts = {p.pattern_id: len(events[p.pattern_id]) for p in patterns}
        rhash = results_hash([r for r, _, _ in records])
        base = dict(run_id=run_id, dataset_id=dataset_id, partition=info.partition, events_by_pattern=report_counts,
                    cells_evaluated=m, status_counts=dict(status_counts), config_fingerprint=cfp, results_hash=rhash,
                    candles=len(candles), sessions=len(sessions))
        if not publish:
            return RunReport(**base, evidence_ids=(), published=False)
        for prior in self.store.runs():
            s = prior["summary"]
            if (prior["dataset_id"] == dataset_id and s.get("config_fingerprint") == cfp
                    and s.get("results_hash") == rhash):
                return RunReport(**base, evidence_ids=(), published=False, duplicate_of=prior["run_id"])
        drafts = []
        for draft, status, reason in records:
            events_seq = ((STATUS_EXPLORATORY, reason),) if status == STATUS_EXPLORATORY else (
                (STATUS_VALIDATING, f"validation run {run_id}"), (status, reason))
            drafts.append((draft, events_seq))
        published = self.store.publish_run(
            run_id, dataset_id=dataset_id, dataset_partition=info.partition, config=config.describe(),
            summary={"events": report_counts, "cells": m, "status_counts": dict(status_counts),
                     "sessions": len(sessions), "candles": len(candles), "config_fingerprint": cfp,
                     "results_hash": rhash, "first_session": sessions[0], "last_session": sessions[-1],
                     **lineage_meta},
            engine_version=ENGINE_VERSION, drafts=drafts,
            supersede_scope=(instrument, config.timeframe, tuple(p.pattern_id for p in patterns)))
        return RunReport(**base, evidence_ids=tuple(r.evidence_id for r in published), published=True)


def mark_stale_for_definition_change(store: EvidenceStore, *, regime: RegimeDefinition,
                                     tod: TimeOfDayDefinition) -> list[str]:
    """Append STALE to validated evidence built on a different regime/time-of-day definition."""
    changed = []
    for rec, status in store.records():
        if status != STATUS_VALIDATED:
            continue
        if (rec.regime_definition_fingerprint != regime.fingerprint() or rec.tod_definition_version != tod.version):
            store.append_status(rec.evidence_id, STATUS_STALE, "definition version changed")
            changed.append(rec.evidence_id)
    return changed


__all__ = ["CellKey", "EvidencePipeline", "ResearchRunConfig", "RunReport", "build_cells", "detect",
           "mark_stale_for_definition_change"]
