# M2.5 Reproducible Dataset Builder — Implementation

Status: implemented, awaiting owner review. Research only. No connection to `TradeDecisionEngine`, execution, risk logic or the desktop UI.

## 1. Module layout

All code lives in the independent package `src/research_datasets/`. Nothing outside the package and its test file imports it.

| File | Responsibility |
| :--- | :--- |
| `models.py` | Constants (permission states, uses, provenance, families, calendar policies, check and certification statuses, purposes), errors and frozen dataclasses (`DatasetSpec`, `DatasetObservation`, `DatasetManifest`, `QualityReport`, `SuitabilityAssessment`, `RebuildComparison`, ...). |
| `permissions.py` | Default source register and the fail-closed, per-use gate `evaluate_permission`. |
| `manifest.py` | Canonical JSON, canonical decimal strings, SHA-256 content/config/revision hashes, dataset identity. |
| `adapters.py` | Read-only source adapters: `InMemoryRecordsAdapter`, `CsvOhlcAdapter`, `MacroStoreAdapter` (M2.1), `SectorStoreAdapter` (M2.2), `VolatilityStoreAdapter` (M2.3), `BreadthStoreAdapter` (M2.4). |
| `quality.py` | Deterministic structural, temporal, OHLC, volume, provenance and coverage checks. Checks never repair data. |
| `certification.py` | Purpose-specific suitability assessment. |
| `store.py` | `ResearchDatasetStore`: independent SQLite WAL store with append-only records. |
| `builder.py` | `DatasetBuilder`: build, certify and rebuild verification. |
| `service.py` | `ResearchDatasetService`: read-only access. |

## 2. Build pipeline

`DatasetBuilder.build(spec, adapter, persist=True)` runs these steps in order. Each step is recorded as a lineage row.

1. **Spec validation.** Requires a name, unique non-empty series IDs, a known calendar policy, `start < end` (the range is half-open `[start, end)`) and `as_of` no later than the builder clock. All timestamps must be timezone-aware.
2. **Permission gate before extraction.** The gate requires `READ` and `LOCAL_TEMPORARY_PROCESSING`, plus `PERMANENT_STORAGE` when persisting. If the gate denies, the build returns `PERMISSION_BLOCKED` and **the adapter is never called**, so a blocked source such as the historical CSV is never opened.
3. **Extraction.** An unavailable source returns `SOURCE_UNAVAILABLE` with the adapter's reason, for example `FILE_NOT_FOUND` or `NO_OBSERVATIONS_IN_SOURCE`. Nothing is substituted or filled.
4. **Provenance validation.** Unknown provenance is rejected. A synthetic source that supplies non-synthetic rows, a genuine source that supplies synthetic rows, or a row from another source each return `PROVENANCE_REJECTED`. The gate is then re-evaluated with the observed provenance, so `GENUINE_HISTORICAL` rows also need `HISTORICAL_REPLAY`.
5. **Series and range filter.** Keeps only the requested series inside `[start, end)`.
6. **As-of filter (no look-ahead).** Excludes three kinds of row, each counted separately: rows observed after `as_of`, rows whose `available_at` is after `as_of`, and rows with unknown availability. A bar's `available_at` defaults to its open time plus the timeframe, because a bar is only knowable once it closes.
7. **Duplicates.** Exact duplicates collapse to one row. When rows share a key but differ in content, **all** rows for that key are excluded and `STRUCT_DUPLICATES` fails.
8. **Canonical sort** by `(series_id, observation_timestamp)`.
9. **Quality checks** (see `M2_5_DATA_QUALITY_AND_CERTIFICATION.md`).
10. **Hashing and manifest.** The builder computes the content hash, source-revision fingerprint, config hash, dataset ID, build version, previous-build link, reproduction link and source-change flag.
11. **Atomic persistence.** One `BEGIN IMMEDIATE` transaction writes the dataset definition (first build only), the build, observations, quality checks, lineage and revisions. Any error rolls back everything.

`persist=False` produces an in-memory preview. It needs only `READ` and `LOCAL_TEMPORARY_PROCESSING`, and writes nothing.

## 3. Manifest

Each build stores a complete `DatasetManifest`. It records:

- Identity and versioning: dataset ID, name, description, build ID (`<dataset_id>:vNNNN`) and build version.
- Partition and family: data partition (`GENUINE` or `SYNTHETIC`) and family.
- Scope: source IDs, series IDs, timeframe, `[start, end)`, timezone and calendar policy.
- Permission evidence: provenance classifications, status, uses, research-use flag, evidence reference, and effective and review dates.
- Timing: build timestamp, `as_of`, and first and last observation.
- Source revisions: revision IDs per series and the revision fingerprint.
- Counts: row count, extracted count, and expected and missing observation counts. Expected and missing are `None` when no schedule exists, never `0`.
- Hashes and configuration: overall quality status, content hash, builder version, config hash, the full configuration and the transformation list.
- Links: `previous_build_id`, `reproduces_build_id` and `source_changed_since_previous`.

## 4. Reproducibility design

- **Canonical rows.** Each row is `[series_id, timestamp, available_at, provenance, source_id, source_revision, quality_flag, [[field, canonical_decimal]...]]`. Timestamps are fixed-width UTC ISO strings with microseconds. Decimals go through `src.research.manifest.canonical_decimal_str`, so `1.5` and `1.50000` serialise identically.
- **Content hash.** SHA-256 of canonical JSON (sorted keys, compact separators, ASCII) over the sorted rows plus a hash schema version. It does not depend on build time, source row order or the timezone offset used in the source.
- **Config hash.** SHA-256 of the build configuration: builder version, dataset name, source, family, adapter descriptor, sorted series, timeframe, range, `as_of`, timezone, calendar policy and stale threshold. The dataset ID is a slug of the name plus the first 12 hex characters of the config hash, prefixed `synthetic-` for the synthetic partition. A different `as_of` or adapter therefore gives a different dataset.
- **Source-revision fingerprint.** SHA-256 over `(series, timestamp, source_revision)`. Upstream revision IDs come from M2.1 and M2.3 revisions, M2.4 `revision_id`, or `file-sha256:<hex>` for CSV files. The M2.2 sector store has no revisions, so its rows are labelled `UNREVISIONED` and flagged.
- **Versioning.** Build versions are sequential per dataset, and the store rejects any version other than `max + 1` inside the write transaction. Earlier builds are never modified.
- **Rebuild verification.** `verify_rebuild(build_id, adapter)` reconstructs the spec from the stored configuration and rebuilds in memory with `persist=False`. It then compares hashes and per-key canonical rows. Possible outcomes:
  - `REPRODUCED`: identical content hash.
  - `SOURCE_CHANGED`: the revision fingerprint differs.
  - `CONTENT_DIFFERS`: same revisions but different content.
  - `ADAPTER_MISMATCH`: the adapter descriptor or config differs.
  - `PERMISSION_BLOCKED` or `SOURCE_UNAVAILABLE`.

  Added, removed and changed keys are listed.

## 5. Store

`ResearchDatasetStore(db_path, ...)` opens only the file it is given. Behaviour:

- `journal_mode=WAL` is verified at start-up.
- `foreign_keys=ON`.
- Every write runs in a `BEGIN IMMEDIATE` transaction with bounded retries (`max_lock_retries`, `lock_retry_delay_seconds`, `busy_timeout_seconds`). When retries run out it raises `DatasetStorageError`.
- The clock can be injected.

| Table | Purpose |
| :--- | :--- |
| `dataset_sources` | Registered sources and recorded findings |
| `dataset_permissions` | Append-only permission reviews; the newest effective review applies |
| `dataset_manifests` | Dataset definitions (config and config hash) |
| `dataset_builds` | One row per build; `UNIQUE(dataset_id, build_version)`; full manifest JSON |
| `dataset_observations` | Canonical rows; `UNIQUE(build_id, series_id, observation_timestamp)` |
| `dataset_quality_checks` | One row per check per build |
| `dataset_lineage` | Ordered transformation steps |
| `dataset_revisions` | Source revision IDs per series per build |
| `dataset_certifications` | Append-only suitability assessments |

Triggers abort any `UPDATE` or `DELETE` on every table except `dataset_sources`. Seeding inserts default sources only when they are absent.

## 6. Service (read-only)

`ResearchDatasetService` provides:

- `catalogue`: excludes the synthetic partition unless explicitly asked.
- Source and permission: `source_provenance` and `permission_status`, which evaluates each use separately.
- Build records: `manifest`, `quality_report`, `build_history`, `content_hash`, `compare_builds`, `lineage` and `certification_history`.
- `suitability`: computed on read and never persisted.
- `observations(build_id, as_of=...)`: returns only rows observed and available by `as_of`.

## 7. Adapters and genuine sources

- **`CsvOhlcAdapter`** reads the file only inside `extract`, which happens after the gate. The historical NIFTY CSV source (`NIFTY_HISTORICAL_CSV_5M`) is `AVAILABLE_PERMISSION_UNCONFIRMED` with no grants, so every build against it is blocked before the file is opened.
- **Upstream store adapters** call only the existing read APIs (`query_as_of`, `list_candles`, `list_vix_observations`, `price_history`) with `as_of`. The sector and volatility adapters also refuse genuine rows whose upstream permission is not `AVAILABLE_AND_AUTHORISED`.
- **No research database exists on disk** for M1 to M2.4. Only `data/compliance_audit.sqlite` and `data/paper_session.sqlite` exist, and M2.5 does not open them.
- **The M1 knowledge library is not an adapter.** It holds documents, not time-series observations.
- **No PostgreSQL adapter exists.** `KITE_NIFTY_POSTGRES_BARS` is registered as unconfirmed, and M2.5 never connects to PostgreSQL.

## 8. Usage sketch

```python
store = ResearchDatasetStore(Path("<explicit research path>.sqlite"))
builder = DatasetBuilder(store, calendar=NseMarketCalendar.from_json_file())
result = builder.build(spec, adapter)                 # BUILT / PERMISSION_BLOCKED / ...
assessments = builder.certify(result.manifest.build_id)
comparison = builder.verify_rebuild(result.manifest.build_id, adapter)
```

No production dataset database was created during this milestone. All builds ran in temporary test directories.
