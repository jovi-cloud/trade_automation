"""Read-only access to QORVEX M2.5 research datasets.

Research-only. Not connected to TradeDecisionEngine, execution, risk or the desktop UI.
Suitability is computed on read and never persisted by this service.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from .certification import assess_suitability
from .manifest import canonical_row
from .models import (
    ALL_PURPOSES,
    ALL_USES,
    USE_RESEARCH,
    DatasetManifest,
    DatasetObservation,
    LineageStep,
    PurposeRequirements,
    QualityReport,
    SuitabilityAssessment,
    to_utc_iso,
)
from .store import ResearchDatasetStore


DISCLAIMER = "RESEARCH_DATASETS_ONLY_NO_TRADING_AUTHORITY"


class ResearchDatasetService:
    def __init__(self, store: ResearchDatasetStore) -> None:
        self._store = store

    def catalogue(self, *, include_synthetic: bool = False) -> list[dict[str, Any]]:
        out = []
        for ds in self._store.list_datasets(include_synthetic=include_synthetic):
            latest = self._store.latest_build(ds["dataset_id"])
            out.append({
                **ds,
                "latest_build_id": latest.build_id if latest else None,
                "latest_build_version": latest.build_version if latest else None,
                "latest_content_hash": latest.content_hash if latest else None,
                "latest_quality_status": latest.quality_status if latest else None,
                "row_count": latest.row_count if latest else None,
                "disclaimer": DISCLAIMER,
            })
        return out

    def source_provenance(self, source_id: str) -> dict[str, Any] | None:
        source = self._store.get_source(source_id)
        if source is None:
            return None
        return {
            "source_id": source.source_id,
            "source_name": source.source_name,
            "source_type": source.source_type,
            "description": source.description,
            "known_findings": source.known_findings,
        }

    def permission_status(self, source_id: str) -> dict[str, Any]:
        permission = self._store.current_permission(source_id)
        if permission is None:
            return {"source_id": source_id, "permission_status": "NO_PERMISSION_RECORD",
                    "uses": {u: False for u in ALL_USES}, "evidence_reference": None}
        decisions = {u: self._store.check_permission(source_id, uses=(u,)).allowed for u in ALL_USES}
        return {
            "source_id": source_id,
            "permission_status": permission.permission_status,
            "uses": decisions,
            "evidence_reference": permission.evidence_reference,
            "effective_date": permission.effective_date,
            "last_reviewed_at": permission.last_reviewed_at,
            "history_length": len(self._store.permission_history(source_id)),
        }

    def manifest(self, build_id: str) -> DatasetManifest | None:
        return self._store.load_manifest(build_id)

    def quality_report(self, build_id: str) -> QualityReport | None:
        return self._store.load_quality(build_id)

    def suitability(
        self,
        build_id: str,
        purposes: Sequence[str] = ALL_PURPOSES,
        *,
        requirements: Mapping[str, PurposeRequirements] | None = None,
    ) -> list[SuitabilityAssessment]:
        manifest = self._store.load_manifest(build_id)
        quality = self._store.load_quality(build_id) if manifest else None
        research = (
            self._store.check_permission(manifest.source_ids[0], uses=(USE_RESEARCH,),
                                         provenances=manifest.provenance_classifications)
            if manifest else None
        )
        return [assess_suitability(purpose=p, manifest=manifest, quality=quality, research_permission=research,
                                   requirements=requirements) for p in purposes]

    def certification_history(self, build_id: str) -> list[SuitabilityAssessment]:
        return self._store.list_certifications(build_id)

    def build_history(self, dataset_id: str) -> list[dict[str, Any]]:
        return [
            {
                "build_id": m.build_id,
                "build_version": m.build_version,
                "build_timestamp": m.build_timestamp,
                "as_of": m.as_of,
                "content_hash": m.content_hash,
                "source_revision_fingerprint": m.source_revision_fingerprint,
                "row_count": m.row_count,
                "quality_status": m.quality_status,
                "previous_build_id": m.previous_build_id,
                "reproduces_build_id": m.reproduces_build_id,
                "source_changed_since_previous": m.source_changed_since_previous,
            }
            for m in self._store.list_builds(dataset_id)
        ]

    def content_hash(self, build_id: str) -> dict[str, Any] | None:
        m = self._store.load_manifest(build_id)
        if m is None:
            return None
        return {"build_id": build_id, "content_hash": m.content_hash, "config_hash": m.config_hash,
                "source_revision_fingerprint": m.source_revision_fingerprint, "builder_version": m.builder_version}

    def compare_builds(self, build_a: str, build_b: str) -> dict[str, Any]:
        a = {o.key: canonical_row(o) for o in self._store.load_observations(build_a)}
        b = {o.key: canonical_row(o) for o in self._store.load_observations(build_b)}
        ma, mb = self._store.load_manifest(build_a), self._store.load_manifest(build_b)
        return {
            "build_a": build_a,
            "build_b": build_b,
            "identical_content": bool(ma and mb and ma.content_hash == mb.content_hash),
            "same_source_revisions": bool(ma and mb and ma.source_revision_fingerprint == mb.source_revision_fingerprint),
            "added_keys": sorted(set(b) - set(a)),
            "removed_keys": sorted(set(a) - set(b)),
            "changed_keys": sorted(k for k in set(a) & set(b) if a[k] != b[k]),
        }

    def lineage(self, build_id: str) -> tuple[LineageStep, ...]:
        return self._store.load_lineage(build_id)

    def observations(self, build_id: str, *, as_of: str | None = None) -> tuple[DatasetObservation, ...]:
        """Stored observations; with `as_of`, only rows observed and available by that instant."""
        rows = self._store.load_observations(build_id)
        if as_of is None:
            return rows
        cutoff = to_utc_iso(as_of)
        return tuple(o for o in rows if o.observation_timestamp <= cutoff
                     and o.available_at is not None and o.available_at <= cutoff)
