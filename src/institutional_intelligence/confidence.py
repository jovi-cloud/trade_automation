"""Transparent, ordinal confidence and uncertainty for QORVEX M2.6.

No averaging of unrelated indicators and no numeric scores. Every level comes from
explicit rules, and every rule that fired is listed as a factor. Synthetic evidence
never contributes to confidence in a genuine-market assessment.
"""

from __future__ import annotations

from typing import Mapping, Sequence

from .models import (
    AGREE,
    AGREEMENT_UNAVAILABLE,
    CONF_HIGH,
    CONF_LOW,
    CONF_MODERATE,
    CONF_SYNTHETIC,
    CONF_UNAVAILABLE,
    CONF_VERY_LOW,
    CONFIDENCE_ORDER,
    CONFLICT,
    DEPT_BREADTH,
    DEPT_MACRO,
    DEPT_PRICE,
    DEPT_SECTOR,
    DEPT_VOLATILITY,
    MODE_SYNTHETIC,
    SCENARIO_INSUFFICIENT,
    STALE,
    STATUS_AVAILABLE,
    STATUS_PARTIAL,
    STATUS_PERMISSION_BLOCKED,
    STATUS_STALE,
    STATUS_SYNTHETIC_EXCLUDED,
    AgreementPair,
    ConfidenceFactor,
    ConfidenceReport,
    Conflict,
    DepartmentAssessment,
    Scenario,
)


CORE_DEPARTMENTS = (DEPT_PRICE, DEPT_BREADTH, DEPT_SECTOR, DEPT_VOLATILITY, DEPT_MACRO)
SCENARIO_CAP = CONF_MODERATE


def _rank(level: str) -> int:
    return CONFIDENCE_ORDER.index(level)


def _down(level: str, steps: int = 1) -> str:
    if level == CONF_UNAVAILABLE:
        return level
    return CONFIDENCE_ORDER[max(_rank(CONF_VERY_LOW), _rank(level) - steps)]


def _cap(level: str, ceiling: str) -> str:
    return level if _rank(level) <= _rank(ceiling) else ceiling


def assess_confidence(
    *,
    mode: str,
    departments: Mapping[str, DepartmentAssessment],
    agreement: Sequence[AgreementPair],
    conflicts: Sequence[Conflict],
    scenarios: Sequence[Scenario],
) -> ConfidenceReport:
    if mode == MODE_SYNTHETIC:
        return ConfidenceReport(
            data_confidence=CONF_SYNTHETIC,
            analytical_confidence=CONF_SYNTHETIC,
            scenario_confidence={s.scenario_id: CONF_SYNTHETIC for s in scenarios},
            factors=(ConfidenceFactor("SYNTHETIC_MODE", "ALL", "NOT_APPLICABLE",
                                      "Synthetic fixtures exercise logic only and carry no market confidence"),),
            explanation=("Assessment built only from SYNTHETIC_TEST_FIXTURE evidence; confidence is not applicable.",),
        )

    factors: list[ConfidenceFactor] = []
    explanation: list[str] = []

    usable = []
    for dept in CORE_DEPARTMENTS:
        d = departments.get(dept)
        if d is None:
            factors.append(ConfidenceFactor(f"NOT_CONFIGURED:{dept}", "DATA", "REDUCES_COVERAGE",
                                            f"{dept} adapter not configured"))
        elif d.status in (STATUS_AVAILABLE, STATUS_PARTIAL) and d.freshness != STALE:
            usable.append(dept)
        elif d.status == STATUS_PERMISSION_BLOCKED:
            factors.append(ConfidenceFactor(f"PERMISSION_BLOCKED:{dept}", "DATA", "REDUCES_COVERAGE",
                                            d.unavailable_reason or "source not authorised"))
        elif d.status == STATUS_SYNTHETIC_EXCLUDED:
            factors.append(ConfidenceFactor(f"SYNTHETIC_EXCLUDED:{dept}", "DATA", "NO_CONTRIBUTION",
                                            "Synthetic evidence excluded; it can never raise genuine confidence"))
        elif d.status == STATUS_STALE or d.freshness == STALE:
            factors.append(ConfidenceFactor(f"STALE:{dept}", "DATA", "REDUCES_COVERAGE",
                                            "Latest evidence older than the freshness threshold"))
        else:
            factors.append(ConfidenceFactor(f"MISSING:{dept}", "DATA", "REDUCES_COVERAGE",
                                            d.unavailable_reason or d.status))

    n = len(usable)
    data = {0: CONF_UNAVAILABLE, 1: CONF_VERY_LOW, 2: CONF_LOW, 3: CONF_MODERATE}.get(n, CONF_HIGH)
    explanation.append(f"Base data confidence {data}: {n} of {len(CORE_DEPARTMENTS)} core departments usable and "
                       f"not stale ({', '.join(usable) or 'none'}). Rule: 0=UNAVAILABLE, 1=VERY_LOW, 2=LOW, "
                       f"3=MODERATE, 4-5=HIGH.")
    if data != CONF_UNAVAILABLE:
        if DEPT_PRICE not in usable:
            capped = _cap(data, CONF_LOW)
            factors.append(ConfidenceFactor("PRICE_ANCHOR_MISSING", "DATA", f"CAP_{CONF_LOW}",
                                            "Without usable NIFTY price evidence the market condition is not anchored"))
            explanation.append(f"Capped at {CONF_LOW}: price department unusable -> {capped}.")
            data = capped
        partial = [d for d in usable if departments[d].status == STATUS_PARTIAL]
        if partial:
            data = _down(data)
            factors.append(ConfidenceFactor("PARTIAL_COVERAGE", "DATA", "DOWNGRADE_1",
                                            f"Departments with partial coverage or certification limitations: {partial}"))
            explanation.append(f"Downgraded one level for partial coverage ({partial}) -> {data}.")
        stale = [k for k, d in departments.items() if k in CORE_DEPARTMENTS and (d.status == STATUS_STALE or d.freshness == STALE)]
        if stale:
            data = _down(data)
            factors.append(ConfidenceFactor("STALE_EVIDENCE_PRESENT", "DATA", "DOWNGRADE_1",
                                            f"Stale departments excluded from coverage: {stale}"))
            explanation.append(f"Downgraded one level because stale evidence exists ({stale}) -> {data}.")

    comparable = [p for p in agreement if p.relationship != AGREEMENT_UNAVAILABLE]
    if data == CONF_UNAVAILABLE or not comparable:
        analytical = CONF_UNAVAILABLE
        explanation.append("Analytical confidence UNAVAILABLE: fewer than two directional departments can be cross-checked.")
    else:
        meaningful = [c for c in conflicts if c.meaningful]
        direct = [p for p in comparable if p.relationship == CONFLICT]
        partial_pairs = [p for p in comparable if p.relationship not in (AGREE, CONFLICT)]
        if meaningful:
            analytical = _down(data, 2)
            factors.append(ConfidenceFactor("MEANINGFUL_CONFLICTS", "ANALYTICAL", "DOWNGRADE_2",
                                            f"{[c.conflict_id for c in meaningful]}"))
        elif conflicts or direct or partial_pairs:
            analytical = _down(data)
            factors.append(ConfidenceFactor("PARTIAL_AGREEMENT_OR_LOW_QUALITY_CONFLICTS", "ANALYTICAL", "DOWNGRADE_1",
                                            f"{len(partial_pairs)} partial pair(s); conflicts "
                                            f"{[c.conflict_id for c in conflicts]}"))
        else:
            analytical = data
            factors.append(ConfidenceFactor("DEPARTMENTS_AGREE", "ANALYTICAL", "NO_CHANGE",
                                            f"{len(comparable)} comparable pair(s) all agree"))
        analytical = _cap(analytical, data)
        explanation.append(f"Analytical confidence {analytical}: starts at data confidence and is reduced by "
                           f"disagreement; it never exceeds data confidence.")

    scenario_conf: dict[str, str] = {}
    for s in scenarios:
        if s.status == SCENARIO_INSUFFICIENT or data == CONF_UNAVAILABLE:
            scenario_conf[s.scenario_id] = CONF_UNAVAILABLE
            continue
        level = analytical if analytical != CONF_UNAVAILABLE else _down(data)
        if any(departments.get(d) is None or departments[d].status != STATUS_AVAILABLE for d in s.departments):
            level = _down(level)
        scenario_conf[s.scenario_id] = _cap(level, SCENARIO_CAP)
    factors.append(ConfidenceFactor("SCENARIO_CAP", "SCENARIO", f"CAP_{SCENARIO_CAP}",
                                    "No scenario outcome has been empirically validated on genuine history"))
    explanation.append(f"Scenario confidence: analytical level, one lower if any involved department is not fully "
                       f"AVAILABLE, capped at {SCENARIO_CAP}; UNAVAILABLE when preconditions lack evidence.")
    return ConfidenceReport(data, analytical, scenario_conf, tuple(factors), tuple(explanation))


__all__ = ["assess_confidence", "CORE_DEPARTMENTS"]
