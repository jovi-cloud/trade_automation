"""Facade over the evidence pipeline and store for the Historical Lab (research only, Qt-free).

The evidence database is created only when a research run publishes evidence. Reading an absent
store returns empty results instead of creating it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .definitions import RegimeDefinition, TimeOfDayDefinition
from .evidence_pipeline import EvidencePipeline, ResearchRunConfig, RunReport
from .evidence_store import EvidenceStore, load_evidence_rows
from .outcomes import OutcomeConfig
from .patterns import PATTERNS

EVIDENCE_DB_NAME = "historical_evidence.sqlite"


class HistoricalEvidenceService:
    def __init__(self, lab_service: Any, db_path: Path | str | None = None) -> None:
        self.lab = lab_service
        self.db_path = Path(db_path) if db_path else Path(lab_service.store.db_path).parent / EVIDENCE_DB_NAME
        self._store: EvidenceStore | None = None

    def _writable(self) -> EvidenceStore:
        if self._store is None:
            self._store = EvidenceStore(self.db_path)
        return self._store

    @property
    def exists(self) -> bool:
        return self.db_path.is_file()

    @staticmethod
    def patterns() -> list[dict[str, Any]]:
        return [p.describe() for p in PATTERNS]

    @staticmethod
    def definitions() -> dict[str, Any]:
        return {"regime": RegimeDefinition().describe(), "time_of_day": TimeOfDayDefinition().describe()}

    def run(self, dataset_id: str, *, cost_bps: float | None, slippage_bps: float | None,
            horizons: tuple[int, ...] = (6, 12)) -> RunReport:
        config = ResearchRunConfig(outcome=OutcomeConfig(horizons=horizons, cost_bps=cost_bps,
                                                         slippage_bps=slippage_bps))
        return EvidencePipeline(self.lab, self._writable()).run(dataset_id, config)

    def runs(self) -> tuple[dict[str, Any], ...]:
        return self._writable().runs() if self.exists else ()

    def rows(self) -> list[dict[str, Any]]:
        if not self.exists:
            return []
        out = []
        for rec, status in load_evidence_rows(self.db_path, read_only=True):
            s = rec.outcome_summary
            v = rec.validation
            wf = [f for f in v.get("walk_forward", []) if f.get("evaluable")]
            out.append({
                "evidence_id": rec.evidence_id, "version": rec.version, "pattern_id": rec.pattern_id,
                "direction": rec.direction, "regime_key": rec.regime_key, "tod_segment": rec.tod_segment,
                "horizon": rec.horizon_bars, "sample_count": rec.sample_count, "status": status,
                "published_status": rec.validation_status,
                "mfe_median": s.get("mfe_pct", {}).get("median"), "mae_median": s.get("mae_pct", {}).get("median"),
                "fwd_median": s.get("forward_return_pct", {}).get("median"),
                "is_n": v.get("in_sample", {}).get("sample_count"),
                "oos_n": v.get("out_of_sample", {}).get("sample_count"),
                "wf": f"{sum(1 for f in wf if f.get('passed'))}/{len(wf)}",
                "partition": rec.dataset_partition, "dataset_id": rec.dataset_id, "run_id": rec.research_run_id,
                "created_at": rec.created_at,
            })
        return out

    def detail(self, evidence_id: str) -> dict[str, Any] | None:
        if not self.exists:
            return None
        store = self._writable()
        rec = store.record(evidence_id)
        if rec is None:
            return None
        return {"record": rec.to_dict(), "status_history": store.status_history(evidence_id)}

    def manifests(self) -> tuple[dict[str, Any], ...]:
        return self._writable().manifests() if self.exists else ()


__all__ = ["EVIDENCE_DB_NAME", "HistoricalEvidenceService"]
