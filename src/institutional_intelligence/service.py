"""Read-only InstitutionalIntelligenceService for QORVEX M2.6.

Research only. This service has no execution, order, risk-gate, broker or UI
dependency and its output must not be routed into TradeDecisionEngine.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Iterable

from .adapters import DepartmentAdapter, _unavailable
from .assessment import build_assessment
from .evidence import EvidenceCatalogue
from .models import (
    ALL_MODES,
    AgreementPair,
    ConfidenceReport,
    Conflict,
    DepartmentAssessment,
    EvidenceItem,
    EvidenceValidationError,
    InstitutionalIntelligenceError,
    Scenario,
    STATUS_UNAVAILABLE,
    UnifiedAssessment,
    parse_utc,
    to_utc_iso,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class InstitutionalIntelligenceService:
    """Unified, evidence-driven NIFTY research assessment as of an explicit timestamp."""

    def __init__(self, adapters: Iterable[DepartmentAdapter], *, mode: str,
                 clock: Callable[[], datetime] = _utc_now) -> None:
        if mode not in ALL_MODES:
            raise InstitutionalIntelligenceError(f"Unknown mode: {mode!r}")
        self.mode = mode
        self._clock = clock
        self._adapters = list(adapters)
        seen: set[str] = set()
        for a in self._adapters:
            if getattr(a, "mode", None) != mode:
                raise InstitutionalIntelligenceError(
                    f"{type(a).__name__} runs in mode {getattr(a, 'mode', None)!r}; service mode is {mode!r}")
            if a.department in seen:
                raise InstitutionalIntelligenceError(f"duplicate adapter for {a.department}")
            seen.add(a.department)
        self._cache: dict[str, tuple[UnifiedAssessment, EvidenceCatalogue]] = {}

    # ------------------------------------------------------------------ core

    def _validated_as_of(self, as_of: datetime | str) -> datetime:
        if as_of is None:
            raise InstitutionalIntelligenceError("an explicit as_of timestamp is required")
        ts = parse_utc(as_of)
        now = parse_utc(self._clock())
        if ts > now:
            raise InstitutionalIntelligenceError(f"as_of {to_utc_iso(ts)} is in the future relative to {to_utc_iso(now)}")
        return ts

    def _run(self, as_of: datetime | str) -> tuple[UnifiedAssessment, EvidenceCatalogue]:
        ts = self._validated_as_of(as_of)
        key = to_utc_iso(ts)
        if key in self._cache:
            return self._cache[key]
        retrieved = parse_utc(self._clock())
        results = []
        for adapter in self._adapters:
            try:
                results.append(adapter.assess(ts, retrieved))
            except EvidenceValidationError:
                raise
            except Exception as exc:  # fail closed: a broken department is reported, never guessed
                results.append(_unavailable(adapter.department, STATUS_UNAVAILABLE,
                                            f"ADAPTER_ERROR:{type(exc).__name__}", self.mode, "UNKNOWN",
                                            (f"ADAPTER_ERROR_DETAIL:{str(exc)[:200]}",)))
        built = build_assessment(as_of=key, mode=self.mode, generated_at=to_utc_iso(retrieved), results=results)
        self._cache[key] = built
        return built

    # ------------------------------------------------------------------ public read API

    def assess(self, as_of: datetime | str) -> UnifiedAssessment:
        return self._run(as_of)[0]

    def historical_assessment(self, as_of: datetime | str) -> UnifiedAssessment:
        """Identical rules to `assess`; departments only see evidence available at `as_of`."""
        return self._run(as_of)[0]

    def department_assessments(self, as_of: datetime | str) -> dict[str, DepartmentAssessment]:
        return dict(self._run(as_of)[0].departments)

    def department_assessment(self, as_of: datetime | str, department: str) -> DepartmentAssessment:
        depts = self._run(as_of)[0].departments
        if department not in depts:
            raise InstitutionalIntelligenceError(f"department not configured: {department}")
        return depts[department]

    def evidence_catalogue(self, as_of: datetime | str) -> tuple[EvidenceItem, ...]:
        return self._run(as_of)[1].items()

    def trace_evidence(self, as_of: datetime | str, evidence_id: str) -> tuple[EvidenceItem, ...]:
        return self._run(as_of)[1].trace(evidence_id)

    def agreement(self, as_of: datetime | str) -> tuple[AgreementPair, ...]:
        return self._run(as_of)[0].agreement

    def conflicts(self, as_of: datetime | str) -> tuple[Conflict, ...]:
        return self._run(as_of)[0].conflicts

    def scenarios(self, as_of: datetime | str) -> tuple[Scenario, ...]:
        return self._run(as_of)[0].scenarios

    def confidence_report(self, as_of: datetime | str) -> ConfidenceReport:
        return self._run(as_of)[0].confidence

    def data_availability_report(self, as_of: datetime | str) -> dict[str, Any]:
        assessment, catalogue = self._run(as_of)
        return {
            "as_of": assessment.as_of,
            "mode": assessment.mode,
            "departments": {
                k: {
                    "status": d.status,
                    "freshness": d.freshness,
                    "permission_status": d.permission_status,
                    "unavailable_reason": d.unavailable_reason,
                    "evidence_count": len(catalogue.by_department(k)),
                    "limitations": list(d.limitations),
                }
                for k, d in assessment.departments.items()
            },
            "quality": assessment.quality,
        }
