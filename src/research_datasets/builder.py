"""Deterministic, permission-gated dataset builder for QORVEX M2.5.

Pipeline: permission gate -> extract -> provenance validation -> series/range/as-of filter
-> duplicate handling -> canonical sort -> quality checks -> hashing -> atomic persistence.
The adapter is never called unless the source is authorised for every build use.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Mapping, Sequence

from .adapters import SourceAdapter
from .certification import assess_suitability
from .manifest import (
    build_config,
    canonical_row,
    config_hash,
    content_hash,
    dataset_id_for,
    sort_observations,
    source_revision_fingerprint,
    source_revision_ids,
)
from .models import (
    ALL_CALENDAR_POLICIES,
    ALL_PROVENANCES,
    ALL_PURPOSES,
    BUILD_BUILT,
    BUILD_PERMISSION_BLOCKED,
    BUILD_PROVENANCE_REJECTED,
    BUILD_SOURCE_UNAVAILABLE,
    BUILDER_VERSION,
    PARTITION_GENUINE,
    PARTITION_SYNTHETIC,
    PROV_SYNTHETIC_TEST_FIXTURE,
    SOURCE_TYPE_SYNTHETIC,
    USE_RESEARCH,
    BuildResult,
    DatasetManifest,
    DatasetObservation,
    DatasetSpec,
    DatasetValidationError,
    LineageStep,
    PurposeRequirements,
    RebuildComparison,
    SuitabilityAssessment,
    parse_utc,
    to_utc_iso,
)
from .permissions import required_build_uses
from .quality import BuildStats, run_quality_checks
from .store import ResearchDatasetStore


REBUILD_REPRODUCED = "REPRODUCED"
REBUILD_SOURCE_CHANGED = "SOURCE_CHANGED"
REBUILD_CONTENT_DIFFERS = "CONTENT_DIFFERS"
REBUILD_ADAPTER_MISMATCH = "ADAPTER_MISMATCH"
REBUILD_NOT_FOUND = "BUILD_NOT_FOUND"


def _validate_spec(spec: DatasetSpec, now: datetime) -> None:
    if not spec.dataset_name.strip():
        raise DatasetValidationError("dataset_name is required")
    if not spec.series_ids or any(not s.strip() for s in spec.series_ids):
        raise DatasetValidationError("series_ids must be non-empty")
    if len(set(spec.series_ids)) != len(spec.series_ids):
        raise DatasetValidationError("series_ids must be unique")
    if spec.calendar_policy not in ALL_CALENDAR_POLICIES:
        raise DatasetValidationError(f"Invalid calendar_policy: {spec.calendar_policy!r}")
    start, end, as_of = parse_utc(spec.start), parse_utc(spec.end), parse_utc(spec.as_of)
    if start >= end:
        raise DatasetValidationError("start must be before end (range is half-open [start, end))")
    if as_of > now:
        raise DatasetValidationError("as_of must not be in the future")


class DatasetBuilder:
    def __init__(
        self,
        store: ResearchDatasetStore,
        *,
        clock: Callable[[], datetime] | None = None,
        calendar: Any | None = None,
    ) -> None:
        self._store = store
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._calendar = calendar

    # ------------------------------------------------------------------ build

    def build(self, spec: DatasetSpec, adapter: SourceAdapter, *, persist: bool = True) -> BuildResult:
        now = parse_utc(self._clock())
        _validate_spec(spec, now)
        if adapter.source_id != spec.source_id:
            raise DatasetValidationError("adapter.source_id must match spec.source_id")
        source = self._store.get_source(spec.source_id)
        uses = required_build_uses(persist=persist)

        gate = self._store.check_permission(spec.source_id, uses=uses)
        if not gate.allowed:
            return BuildResult(BUILD_PERMISSION_BLOCKED, gate.reason, permission=gate)
        assert source is not None
        partition = PARTITION_SYNTHETIC if source.source_type == SOURCE_TYPE_SYNTHETIC else PARTITION_GENUINE

        start, end, as_of = parse_utc(spec.start), parse_utc(spec.end), parse_utc(spec.as_of)
        extract = adapter.extract(series_ids=spec.series_ids, timeframe=spec.timeframe, start=start, end=end, as_of=as_of)
        if extract.source_id != spec.source_id:
            return BuildResult(BUILD_PROVENANCE_REJECTED, "extract source_id does not match spec", permission=gate)
        if not extract.available:
            return BuildResult(BUILD_SOURCE_UNAVAILABLE, extract.unavailable_reason or "source unavailable",
                               permission=gate)

        provenances = {o.provenance for o in extract.observations}
        unknown = provenances - ALL_PROVENANCES
        if unknown:
            return BuildResult(BUILD_PROVENANCE_REJECTED, f"unknown provenance {sorted(unknown)}", permission=gate)
        if partition == PARTITION_SYNTHETIC and provenances - {PROV_SYNTHETIC_TEST_FIXTURE}:
            return BuildResult(BUILD_PROVENANCE_REJECTED,
                               "synthetic source returned non-synthetic observations", permission=gate)
        if partition == PARTITION_GENUINE and PROV_SYNTHETIC_TEST_FIXTURE in provenances:
            return BuildResult(BUILD_PROVENANCE_REJECTED,
                               "genuine source returned synthetic observations; partitions are never mixed",
                               permission=gate)
        if any(o.source_id != spec.source_id for o in extract.observations):
            return BuildResult(BUILD_PROVENANCE_REJECTED, "observation from a different source", permission=gate)
        permission = self._store.check_permission(spec.source_id, uses=uses, provenances=provenances)
        if not permission.allowed:
            return BuildResult(BUILD_PERMISSION_BLOCKED, permission.reason, permission=permission)
        research_permission = self._store.check_permission(spec.source_id, uses=(USE_RESEARCH,),
                                                           provenances=provenances)

        lineage: list[LineageStep] = []
        transformations: list[str] = [f"PERMISSION_GATE:{','.join(permission.uses)}", *extract.transformations]

        def step(operation: str, detail: str, n_in: int, n_out: int) -> None:
            lineage.append(LineageStep(len(lineage) + 1, operation, detail, n_in, n_out))

        extracted = len(extract.observations)
        step("PERMISSION_GATE", f"{permission.permission_status}; uses {list(permission.uses)}", 0, 0)
        step("EXTRACT", ";".join(extract.transformations) or "extract",
             extracted + len(extract.rejected), extracted)

        wanted = set(spec.series_ids)
        start_iso, end_iso, as_of_iso = to_utc_iso(start), to_utc_iso(end), to_utc_iso(as_of)
        in_range: list[DatasetObservation] = []
        out_of_range = 0
        for o in extract.observations:
            if o.series_id in wanted and start_iso <= o.observation_timestamp < end_iso:
                in_range.append(o)
            else:
                out_of_range += 1
        transformations.append(f"FILTER_SERIES_AND_RANGE:[{start_iso},{end_iso})")
        step("FILTER_SERIES_AND_RANGE", f"series {sorted(wanted)}; [{start_iso}, {end_iso})", extracted, len(in_range))

        known: list[DatasetObservation] = []
        future = not_yet = unknown_avail = 0
        for o in in_range:
            if o.observation_timestamp > as_of_iso:
                future += 1
            elif o.available_at is None:
                unknown_avail += 1
            elif o.available_at > as_of_iso:
                not_yet += 1
            else:
                known.append(o)
        transformations.append(f"AS_OF_FILTER:{as_of_iso}")
        step("AS_OF_FILTER", f"observation <= as_of and available_at <= as_of ({as_of_iso})", len(in_range), len(known))

        deduped, exact_dups, conflicts = self._deduplicate(known)
        transformations.append("DEDUPLICATE:collapse_exact;exclude_conflicting")
        step("DEDUPLICATE", f"{exact_dups} exact collapsed; {len(conflicts)} conflicting keys excluded",
             len(known), len(deduped))

        observations = sort_observations(deduped)
        transformations.append("SORT:series_id,observation_timestamp")
        step("CANONICAL_SORT", "ordered by (series_id, observation_timestamp)", len(deduped), len(observations))

        stats = BuildStats(
            extracted=extracted,
            rejected=extract.rejected,
            out_of_range=out_of_range,
            future_excluded=future,
            not_yet_available=not_yet,
            unknown_availability=unknown_avail,
            exact_duplicates=exact_dups,
            conflicting_keys=conflicts,
            utc_offsets=extract.utc_offsets_seen,
            out_of_order=extract.out_of_order_count,
        )
        quality, coverage = run_quality_checks(
            spec=spec,
            family=extract.family,
            observations=observations,
            stats=stats,
            permission=permission,
            research_permission=research_permission,
            source_registered=source is not None,
            transformations=transformations,
            calendar=self._calendar,
        )
        step("QUALITY_CHECKS", f"overall {quality.overall_status}", len(observations), len(observations))

        config = build_config(spec, family=extract.family, adapter_descriptor=adapter.descriptor())
        cfg_hash = config_hash(config)
        dataset_id = dataset_id_for(spec.dataset_name, cfg_hash, partition)
        previous = self._store.latest_build(dataset_id)
        version = 1 if previous is None else previous.build_version + 1
        c_hash = content_hash(observations)
        fingerprint = source_revision_fingerprint(observations)
        step("HASH", f"content {c_hash[:16]}; revisions {fingerprint[:16]}", len(observations), len(observations))

        current_perm = self._store.current_permission(spec.source_id)
        manifest = DatasetManifest(
            dataset_id=dataset_id,
            dataset_name=spec.dataset_name,
            description=spec.description,
            build_id=f"{dataset_id}:v{version:04d}",
            build_version=version,
            data_partition=partition,
            family=extract.family,
            source_ids=(spec.source_id,),
            series_ids=tuple(sorted(spec.series_ids)),
            timeframe=spec.timeframe,
            start=start_iso,
            end=end_iso,
            timezone=spec.timezone,
            calendar_policy=spec.calendar_policy,
            provenance_classifications=tuple(sorted({o.provenance for o in observations})),
            permission_evidence={
                "permission_status": permission.permission_status,
                "build_uses": list(permission.uses),
                "research_use_allowed": research_permission.allowed,
                "evidence_reference": permission.evidence_reference,
                "permission_effective_date": current_perm.effective_date if current_perm else None,
                "permission_last_reviewed_at": current_perm.last_reviewed_at if current_perm else None,
            },
            build_timestamp=to_utc_iso(now),
            as_of=as_of_iso,
            source_revision_ids=source_revision_ids(observations),
            source_revision_fingerprint=fingerprint,
            row_count=len(observations),
            observation_count=extracted,
            expected_observation_count=coverage.expected,
            missing_observation_count=coverage.missing,
            quality_status=quality.overall_status,
            content_hash=c_hash,
            builder_version=BUILDER_VERSION,
            config_hash=cfg_hash,
            config=config,
            transformations=tuple(transformations),
            previous_build_id=previous.build_id if previous else None,
            reproduces_build_id=previous.build_id if previous and previous.content_hash == c_hash else None,
            source_changed_since_previous=(
                None if previous is None else previous.source_revision_fingerprint != fingerprint
            ),
            first_observation=observations[0].observation_timestamp if observations else None,
            last_observation=max(o.observation_timestamp for o in observations) if observations else None,
        )
        if persist:
            self._store.save_build(manifest, observations, quality, lineage)
        return BuildResult(BUILD_BUILT, None, manifest, quality, observations, tuple(lineage), permission, persist)

    @staticmethod
    def _deduplicate(
        observations: Iterable[DatasetObservation],
    ) -> tuple[list[DatasetObservation], int, tuple[tuple[str, str], ...]]:
        groups: dict[tuple[str, str], list[DatasetObservation]] = {}
        for o in observations:
            groups.setdefault(o.key, []).append(o)
        kept: list[DatasetObservation] = []
        exact = 0
        conflicts: list[tuple[str, str]] = []
        for key, rows in groups.items():
            canon = {repr(canonical_row(r)) for r in rows}
            if len(canon) == 1:
                kept.append(rows[0])
                exact += len(rows) - 1
            else:
                conflicts.append(key)
        return kept, exact, tuple(sorted(conflicts))

    # ------------------------------------------------------------------ certification

    def certify(
        self,
        build_id: str,
        purposes: Sequence[str] = ALL_PURPOSES,
        *,
        requirements: Mapping[str, PurposeRequirements] | None = None,
        persist: bool = True,
    ) -> list[SuitabilityAssessment]:
        manifest = self._store.load_manifest(build_id)
        if manifest is None:
            raise DatasetValidationError(f"Unknown build: {build_id!r}")
        quality = self._store.load_quality(build_id)
        research_permission = self._store.check_permission(
            manifest.source_ids[0], uses=(USE_RESEARCH,), provenances=manifest.provenance_classifications
        )
        results = [
            assess_suitability(purpose=p, manifest=manifest, quality=quality,
                               research_permission=research_permission, requirements=requirements)
            for p in purposes
        ]
        if persist:
            self._store.save_certifications(results)
        return results

    # ------------------------------------------------------------------ reproducibility

    def verify_rebuild(self, build_id: str, adapter: SourceAdapter) -> RebuildComparison:
        manifest = self._store.load_manifest(build_id)
        if manifest is None:
            return RebuildComparison(build_id, False, "", None, "", None, (), (), (), REBUILD_NOT_FOUND,
                                     "unknown build")
        cfg = manifest.config
        if dict(adapter.descriptor()) != dict(cfg["adapter"]) or adapter.source_id != cfg["source_id"]:
            return RebuildComparison(build_id, False, manifest.content_hash, None,
                                     manifest.source_revision_fingerprint, None, (), (), (),
                                     REBUILD_ADAPTER_MISMATCH, "adapter descriptor differs from stored config")
        spec = DatasetSpec(
            dataset_name=cfg["dataset_name"],
            description=manifest.description,
            source_id=cfg["source_id"],
            series_ids=tuple(cfg["series_ids"]),
            timeframe=cfg["timeframe"],
            start=cfg["start"],
            end=cfg["end"],
            as_of=cfg["as_of"],
            timezone=cfg["timezone"],
            calendar_policy=cfg["calendar_policy"],
            stale_after_seconds=cfg["stale_after_seconds"],
        )
        result = self.build(spec, adapter, persist=False)
        if result.status != BUILD_BUILT or result.manifest is None:
            return RebuildComparison(build_id, False, manifest.content_hash, None,
                                     manifest.source_revision_fingerprint, None, (), (), (), result.status,
                                     result.reason)
        if result.manifest.config_hash != manifest.config_hash:
            return RebuildComparison(build_id, False, manifest.content_hash, result.manifest.content_hash,
                                     manifest.source_revision_fingerprint,
                                     result.manifest.source_revision_fingerprint, (), (), (),
                                     REBUILD_ADAPTER_MISMATCH, "rebuilt config hash differs")
        stored = {o.key: canonical_row(o) for o in self._store.load_observations(build_id)}
        rebuilt = {o.key: canonical_row(o) for o in result.observations}
        added = tuple(sorted(set(rebuilt) - set(stored)))
        removed = tuple(sorted(set(stored) - set(rebuilt)))
        changed = tuple(sorted(k for k in set(stored) & set(rebuilt) if stored[k] != rebuilt[k]))
        identical = result.manifest.content_hash == manifest.content_hash
        if identical:
            status, reason = REBUILD_REPRODUCED, None
        elif result.manifest.source_revision_fingerprint != manifest.source_revision_fingerprint:
            status, reason = REBUILD_SOURCE_CHANGED, "source revisions differ from the stored build"
        else:
            status, reason = REBUILD_CONTENT_DIFFERS, "content differs with identical source revisions"
        return RebuildComparison(
            build_id, identical, manifest.content_hash, result.manifest.content_hash,
            manifest.source_revision_fingerprint, result.manifest.source_revision_fingerprint,
            added, removed, changed, status, reason,
        )
