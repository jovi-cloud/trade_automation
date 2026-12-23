"""Deterministic unified assessment for QORVEX M2.6.

Combines department results into one evidence-driven description. Genuine and
synthetic evidence are never combined: in GENUINE mode every synthetic item is
excluded (and counted); in SYNTHETIC_TEST_FIXTURE mode every non-synthetic item is.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Iterable

from .confidence import CORE_DEPARTMENTS, assess_confidence
from .conflict_analysis import agreement_matrix, detect_conflicts, overall_stance
from .evidence import EvidenceCatalogue
from .scenario_engine import evaluate_scenarios
from .models import (
    ENGINE_VERSION,
    LAYER_DERIVED,
    LAYER_HYPOTHESIS,
    LAYER_INTERPRETATION,
    LAYER_OBSERVATION,
    MODE_GENUINE,
    MODE_SYNTHETIC,
    RESEARCH_DISCLAIMER,
    STALE,
    STANCE_UNKNOWN,
    STATUS_PERMISSION_BLOCKED,
    STATUS_STALE,
    STATUS_SYNTHETIC_EXCLUDED,
    STATUS_UNAVAILABLE,
    SYNTHETIC_DISCLAIMER,
    DEPT_BREADTH,
    DEPT_MACRO,
    DEPT_PRICE,
    DEPT_SECTOR,
    DEPT_VOLATILITY,
    DepartmentAssessment,
    DepartmentResult,
    EvidenceItem,
    EvidenceQualityReport,
    InstitutionalIntelligenceError,
    UnifiedAssessment,
    to_utc_iso,
)


def _partition(mode: str, items: Iterable[EvidenceItem]) -> tuple[list[EvidenceItem], int, int]:
    """Keep only items of the requested partition; drop anything resting on a dropped item."""
    items = list(items)
    keep_synthetic = mode == MODE_SYNTHETIC
    kept = {e.evidence_id: e for e in items if e.is_synthetic == keep_synthetic}
    dropped_syn = sum(1 for e in items if e.is_synthetic and not keep_synthetic)
    dropped_gen = sum(1 for e in items if not e.is_synthetic and keep_synthetic)
    changed = True
    while changed:
        changed = False
        for eid, e in list(kept.items()):
            if any(ref not in kept for ref in e.supports):
                del kept[eid]
                changed = True
                if e.is_synthetic:
                    dropped_syn += 1
                else:
                    dropped_gen += 1
    return list(kept.values()), dropped_syn, dropped_gen


def _reconcile(mode: str, a: DepartmentAssessment, kept_ids: set[str]) -> DepartmentAssessment:
    ids = tuple(e for e in a.evidence_ids if e in kept_ids)
    if ids == a.evidence_ids:
        return a
    if a.usable and not ids:
        status = STATUS_SYNTHETIC_EXCLUDED if mode == MODE_GENUINE else STATUS_UNAVAILABLE
        return replace(a, status=status, stance=STANCE_UNKNOWN, condition=status, evidence_ids=(), key_metrics={},
                       unavailable_reason="EVIDENCE_OUTSIDE_REQUESTED_PARTITION",
                       limitations=a.limitations + ("ALL_EVIDENCE_EXCLUDED_BY_MODE_PARTITION",))
    return replace(a, evidence_ids=ids, limitations=a.limitations + ("SOME_EVIDENCE_EXCLUDED_BY_MODE_PARTITION",))


def _condition_of(departments: dict[str, DepartmentAssessment], dept: str, value) -> str:
    d = departments.get(dept)
    if d is None:
        return "NOT_CONFIGURED"
    if not d.usable:
        return f"UNAVAILABLE:{d.status}"
    return str(value(d)) if value(d) is not None else "UNKNOWN"


def market_condition(departments: dict[str, DepartmentAssessment]) -> dict[str, str]:
    return {
        "direction": _condition_of(departments, DEPT_PRICE, lambda d: d.stance),
        "structure": _condition_of(departments, DEPT_PRICE, lambda d: d.key_metrics.get("swing_structure")),
        "regime": _condition_of(departments, DEPT_PRICE, lambda d: d.condition),
        "trend": _condition_of(departments, DEPT_PRICE, lambda d: d.key_metrics.get("direction_15m")),
        "volatility": _condition_of(departments, DEPT_VOLATILITY, lambda d: d.condition),
        "breadth": _condition_of(departments, DEPT_BREADTH, lambda d: d.condition),
        "sector": _condition_of(departments, DEPT_SECTOR, lambda d: d.condition),
        "macro": _condition_of(departments, DEPT_MACRO, lambda d: d.stance),
    }


def _quality(departments: dict[str, DepartmentAssessment], items: list[EvidenceItem], used_syn: int,
             excl_syn: int, excl_gen: int) -> EvidenceQualityReport:
    count = lambda layer: sum(1 for e in items if e.layer == layer and not e.is_synthetic)  # noqa: E731
    by = lambda pred: tuple(sorted(k for k, d in departments.items() if pred(d)))  # noqa: E731
    configured_core = [k for k in CORE_DEPARTMENTS if k in departments]
    usable_core = [k for k in configured_core if departments[k].usable and departments[k].freshness != STALE]
    n = len(usable_core)
    completeness = "COMPLETE" if n == len(CORE_DEPARTMENTS) else ("PARTIAL" if n else "NONE")
    return EvidenceQualityReport(
        genuine_observations=count(LAYER_OBSERVATION),
        derived_measurements=count(LAYER_DERIVED),
        interpretations=count(LAYER_INTERPRETATION),
        hypotheses=count(LAYER_HYPOTHESIS),
        synthetic_items_used=used_syn,
        synthetic_items_excluded=excl_syn,
        genuine_items_excluded=excl_gen,
        available_departments=by(lambda d: d.usable),
        stale_departments=by(lambda d: d.status == STATUS_STALE or d.freshness == STALE),
        missing_departments=tuple(sorted(set(by(lambda d: d.status == STATUS_UNAVAILABLE))
                                         | {k for k in CORE_DEPARTMENTS if k not in departments})),
        permission_blocked_departments=by(lambda d: d.status == STATUS_PERMISSION_BLOCKED),
        synthetic_excluded_departments=by(lambda d: d.status == STATUS_SYNTHETIC_EXCLUDED),
        completeness=completeness,
        completeness_ratio=f"{n}/{len(CORE_DEPARTMENTS)}",
    )


def build_assessment(*, as_of: str, mode: str, generated_at: str,
                     results: Iterable[DepartmentResult]) -> tuple[UnifiedAssessment, EvidenceCatalogue]:
    as_of_iso = to_utc_iso(as_of)
    departments: dict[str, DepartmentAssessment] = {}
    raw: list[EvidenceItem] = []
    for r in results:
        a = r.assessment
        if a.department in departments:
            raise InstitutionalIntelligenceError(f"duplicate department result: {a.department}")
        if a.data_mode != mode:
            raise InstitutionalIntelligenceError(f"{a.department} adapter mode {a.data_mode} != assessment mode {mode}")
        for e in r.evidence:
            if to_utc_iso(e.as_of) != as_of_iso:
                raise InstitutionalIntelligenceError(f"{e.evidence_id}: as_of {e.as_of} inconsistent with {as_of_iso}")
        departments[a.department] = a
        raw.extend(r.evidence)

    kept, excl_syn, excl_gen = _partition(mode, raw)
    kept_ids = {e.evidence_id for e in kept}
    departments = {k: _reconcile(mode, d, kept_ids) for k, d in departments.items()}
    catalogue = EvidenceCatalogue(kept)
    for d in departments.values():
        for eid in d.evidence_ids:
            if eid not in catalogue:
                raise InstitutionalIntelligenceError(f"{d.department} cites unknown evidence {eid}")

    used_syn = sum(1 for e in kept if e.is_synthetic)
    agreement = agreement_matrix(departments)
    conflicts = detect_conflicts(departments)
    scenarios = evaluate_scenarios(departments)
    confidence = assess_confidence(mode=mode, departments=departments, agreement=agreement,
                                   conflicts=conflicts, scenarios=scenarios)
    disclaimers = (RESEARCH_DISCLAIMER,) + ((SYNTHETIC_DISCLAIMER,) if mode == MODE_SYNTHETIC else ())
    assessment = UnifiedAssessment(
        as_of=as_of_iso,
        mode=mode,
        generated_at=to_utc_iso(generated_at),
        engine_version=ENGINE_VERSION,
        overall_stance=overall_stance(departments),
        market_condition=market_condition(departments),
        departments=dict(sorted(departments.items())),
        evidence=catalogue.items(),
        agreement=agreement,
        conflicts=conflicts,
        scenarios=scenarios,
        quality=_quality(departments, kept, used_syn, excl_syn, excl_gen),
        confidence=confidence,
        disclaimers=disclaimers,
    )
    return assessment, catalogue
