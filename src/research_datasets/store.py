"""Independent SQLite WAL store for QORVEX M2.5 research datasets.

Owns its own database file only. Build, observation, quality, lineage, revision and
certification records are append-only: SQLite triggers abort any UPDATE or DELETE.
"""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import time
from typing import Any, Callable, Iterable, Sequence, TypeVar

from .manifest import canonical_json, observation_from_json, observation_to_json
from .models import (
    ALL_PERMISSION_STATUSES,
    ALL_SOURCE_TYPES,
    ALL_USES,
    PARTITION_SYNTHETIC,
    DatasetManifest,
    DatasetObservation,
    DatasetSource,
    DatasetStorageError,
    DatasetValidationError,
    LineageStep,
    PermissionDecision,
    QualityCheck,
    QualityReport,
    SourcePermission,
    SuitabilityAssessment,
    to_utc_iso,
    worst_check_status,
)
from .permissions import DEFAULT_SOURCES, evaluate_permission


T = TypeVar("T")

_IMMUTABLE_TABLES = (
    "dataset_manifests",
    "dataset_builds",
    "dataset_observations",
    "dataset_quality_checks",
    "dataset_lineage",
    "dataset_revisions",
    "dataset_certifications",
    "dataset_permissions",
)

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS dataset_sources (
        source_id TEXT PRIMARY KEY,
        source_name TEXT NOT NULL,
        source_type TEXT NOT NULL,
        description TEXT NOT NULL,
        known_findings TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dataset_permissions (
        permission_id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_id TEXT NOT NULL REFERENCES dataset_sources(source_id),
        permission_status TEXT NOT NULL CHECK (permission_status IN (
            'AVAILABLE_AND_AUTHORISED', 'AVAILABLE_PERMISSION_UNCONFIRMED',
            'PAID_SUBSCRIPTION_REQUIRED', 'BLOCKED', 'NOT_AVAILABLE')),
        grants_json TEXT NOT NULL,
        effective_date TEXT NOT NULL,
        evidence_reference TEXT NOT NULL,
        last_reviewed_at TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dataset_manifests (
        dataset_id TEXT PRIMARY KEY,
        dataset_name TEXT NOT NULL,
        description TEXT NOT NULL,
        data_partition TEXT NOT NULL CHECK (data_partition IN ('GENUINE', 'SYNTHETIC')),
        family TEXT NOT NULL,
        source_id TEXT NOT NULL REFERENCES dataset_sources(source_id),
        config_hash TEXT NOT NULL,
        config_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dataset_builds (
        build_id TEXT PRIMARY KEY,
        dataset_id TEXT NOT NULL REFERENCES dataset_manifests(dataset_id),
        build_version INTEGER NOT NULL CHECK (build_version >= 1),
        built_at TEXT NOT NULL,
        as_of TEXT NOT NULL,
        content_hash TEXT NOT NULL,
        source_revision_fingerprint TEXT NOT NULL,
        row_count INTEGER NOT NULL,
        quality_status TEXT NOT NULL,
        previous_build_id TEXT REFERENCES dataset_builds(build_id),
        manifest_json TEXT NOT NULL,
        UNIQUE (dataset_id, build_version)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dataset_observations (
        build_id TEXT NOT NULL REFERENCES dataset_builds(build_id),
        ordinal INTEGER NOT NULL,
        series_id TEXT NOT NULL,
        observation_timestamp TEXT NOT NULL,
        row_json TEXT NOT NULL,
        PRIMARY KEY (build_id, ordinal),
        UNIQUE (build_id, series_id, observation_timestamp)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dataset_quality_checks (
        build_id TEXT NOT NULL REFERENCES dataset_builds(build_id),
        check_id TEXT NOT NULL,
        category TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('PASS', 'WARN', 'FAIL', 'NOT_APPLICABLE')),
        metrics_json TEXT NOT NULL,
        detail TEXT NOT NULL,
        PRIMARY KEY (build_id, check_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dataset_lineage (
        build_id TEXT NOT NULL REFERENCES dataset_builds(build_id),
        step INTEGER NOT NULL,
        operation TEXT NOT NULL,
        detail TEXT NOT NULL,
        input_count INTEGER NOT NULL,
        output_count INTEGER NOT NULL,
        PRIMARY KEY (build_id, step)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dataset_revisions (
        build_id TEXT NOT NULL REFERENCES dataset_builds(build_id),
        series_id TEXT NOT NULL,
        revision_ids_json TEXT NOT NULL,
        PRIMARY KEY (build_id, series_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS dataset_certifications (
        certification_id INTEGER PRIMARY KEY AUTOINCREMENT,
        build_id TEXT NOT NULL REFERENCES dataset_builds(build_id),
        purpose TEXT NOT NULL,
        status TEXT NOT NULL,
        technical_status TEXT NOT NULL,
        permission_status TEXT NOT NULL,
        assessment_json TEXT NOT NULL,
        assessed_at TEXT NOT NULL
    )
    """,
) + tuple(
    stmt
    for table in _IMMUTABLE_TABLES
    for stmt in (
        f"CREATE TRIGGER IF NOT EXISTS {table}_no_update BEFORE UPDATE ON {table} "
        f"BEGIN SELECT RAISE(ABORT, 'immutable record: {table}'); END",
        f"CREATE TRIGGER IF NOT EXISTS {table}_no_delete BEFORE DELETE ON {table} "
        f"BEGIN SELECT RAISE(ABORT, 'immutable record: {table}'); END",
    )
)


def _assessment_to_dict(a: SuitabilityAssessment) -> dict[str, Any]:
    return {
        "build_id": a.build_id,
        "purpose": a.purpose,
        "status": a.status,
        "technical_status": a.technical_status,
        "permission_status": a.permission_status,
        "passed_checks": list(a.passed_checks),
        "failed_checks": list(a.failed_checks),
        "reasons": list(a.reasons),
        "limitations": list(a.limitations),
        "recommended_exclusions": list(a.recommended_exclusions),
        "disclaimer": a.disclaimer,
    }


def _assessment_from_dict(d: dict[str, Any]) -> SuitabilityAssessment:
    return SuitabilityAssessment(
        build_id=d["build_id"],
        purpose=d["purpose"],
        status=d["status"],
        technical_status=d["technical_status"],
        permission_status=d["permission_status"],
        passed_checks=tuple(d["passed_checks"]),
        failed_checks=tuple(d["failed_checks"]),
        reasons=tuple(d["reasons"]),
        limitations=tuple(d["limitations"]),
        recommended_exclusions=tuple(d["recommended_exclusions"]),
        disclaimer=d["disclaimer"],
    )


class ResearchDatasetStore:
    """Independent SQLite WAL store for dataset manifests, builds and certifications."""

    def __init__(
        self,
        db_path: Path,
        *,
        max_lock_retries: int = 10,
        lock_retry_delay_seconds: float = 0.05,
        busy_timeout_seconds: float = 5.0,
        seed_defaults: bool = True,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._db_path = Path(db_path)
        self._max_lock_retries = max(1, int(max_lock_retries))
        self._lock_retry_delay_seconds = max(0.0, float(lock_retry_delay_seconds))
        self._busy_timeout_seconds = max(0.0, float(busy_timeout_seconds))
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._init_db()
        if seed_defaults:
            for source, permission in DEFAULT_SOURCES:
                self._seed_source(source, permission)

    @property
    def db_path(self) -> Path:
        return self._db_path

    def now_iso(self) -> str:
        return to_utc_iso(self._clock())

    def connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path, timeout=self._busy_timeout_seconds, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _is_lock_error(exc: sqlite3.OperationalError) -> bool:
        text = str(exc).lower()
        return "locked" in text or "busy" in text

    def _write(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        """One IMMEDIATE transaction; bounded retries on lock contention; full rollback on any error."""
        last_exc: sqlite3.OperationalError | None = None
        for attempt in range(self._max_lock_retries):
            with closing(self.connect()) as conn:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                except sqlite3.OperationalError as exc:
                    if not self._is_lock_error(exc):
                        raise
                    last_exc = exc
                else:
                    try:
                        result = fn(conn)
                        conn.execute("COMMIT")
                        return result
                    except sqlite3.OperationalError as exc:
                        conn.execute("ROLLBACK")
                        if not self._is_lock_error(exc):
                            raise
                        last_exc = exc
                    except BaseException:
                        conn.execute("ROLLBACK")
                        raise
            if attempt < self._max_lock_retries - 1 and self._lock_retry_delay_seconds > 0:
                time.sleep(self._lock_retry_delay_seconds)
        raise DatasetStorageError(f"dataset_store_locked_after_{self._max_lock_retries}_attempts:{last_exc}")

    def _init_db(self) -> None:
        for attempt in range(self._max_lock_retries):
            try:
                with closing(self.connect()) as conn:
                    mode = conn.execute("PRAGMA journal_mode=WAL").fetchone()
                    if not mode or str(mode[0]).lower() != "wal":
                        raise DatasetStorageError(f"failed_to_enable_wal:{mode}")
                    conn.execute("BEGIN IMMEDIATE")
                    try:
                        for stmt in _SCHEMA:
                            conn.execute(stmt)
                        conn.execute("COMMIT")
                    except BaseException:
                        conn.execute("ROLLBACK")
                        raise
                return
            except sqlite3.OperationalError as exc:
                if not self._is_lock_error(exc) or attempt == self._max_lock_retries - 1:
                    raise DatasetStorageError(f"dataset_wal_init_failed:{exc}") from exc
                if self._lock_retry_delay_seconds > 0:
                    time.sleep(self._lock_retry_delay_seconds)

    def journal_mode(self) -> str:
        with closing(self.connect()) as conn:
            return str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower()

    def table_count(self, table: str) -> int:
        allowed = set(_IMMUTABLE_TABLES) | {"dataset_sources"}
        if table not in allowed:
            raise DatasetValidationError(f"Unknown table: {table!r}")
        with closing(self.connect()) as conn:
            return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])

    # ------------------------------------------------------------------ sources & permissions

    @staticmethod
    def _validate_permission(permission: SourcePermission) -> None:
        if permission.permission_status not in ALL_PERMISSION_STATUSES:
            raise DatasetValidationError(f"Invalid permission_status: {permission.permission_status!r}")
        unknown = set(permission.grants) - set(ALL_USES)
        if unknown:
            raise DatasetValidationError(f"Unknown uses in grants: {sorted(unknown)}")
        to_utc_iso(permission.effective_date)
        to_utc_iso(permission.last_reviewed_at)

    def _insert_source(self, conn: sqlite3.Connection, source: DatasetSource) -> None:
        if source.source_type not in ALL_SOURCE_TYPES:
            raise DatasetValidationError(f"Invalid source_type: {source.source_type!r}")
        conn.execute(
            "INSERT INTO dataset_sources (source_id, source_name, source_type, description, known_findings, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (source.source_id, source.source_name, source.source_type, source.description, source.known_findings,
             self.now_iso()),
        )

    def _insert_permission(self, conn: sqlite3.Connection, p: SourcePermission) -> None:
        conn.execute(
            "INSERT INTO dataset_permissions (source_id, permission_status, grants_json, effective_date, "
            "evidence_reference, last_reviewed_at, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                p.source_id,
                p.permission_status,
                canonical_json({u: bool(p.grants.get(u, False)) for u in ALL_USES}),
                to_utc_iso(p.effective_date),
                p.evidence_reference,
                to_utc_iso(p.last_reviewed_at),
                self.now_iso(),
            ),
        )

    def _seed_source(self, source: DatasetSource, permission: SourcePermission) -> None:
        def op(conn: sqlite3.Connection) -> None:
            if conn.execute("SELECT 1 FROM dataset_sources WHERE source_id = ?", (source.source_id,)).fetchone():
                return
            self._insert_source(conn, source)
            self._insert_permission(conn, permission)

        self._write(op)

    def register_source(self, source: DatasetSource, permission: SourcePermission) -> None:
        self._validate_permission(permission)
        if permission.source_id != source.source_id:
            raise DatasetValidationError("permission.source_id must match source.source_id")

        def op(conn: sqlite3.Connection) -> None:
            if conn.execute("SELECT 1 FROM dataset_sources WHERE source_id = ?", (source.source_id,)).fetchone():
                raise DatasetValidationError(f"Source already registered: {source.source_id!r}")
            self._insert_source(conn, source)
            self._insert_permission(conn, permission)

        self._write(op)

    def record_permission(self, permission: SourcePermission) -> None:
        self._validate_permission(permission)

        def op(conn: sqlite3.Connection) -> None:
            if not conn.execute("SELECT 1 FROM dataset_sources WHERE source_id = ?", (permission.source_id,)).fetchone():
                raise DatasetValidationError(f"Unknown source: {permission.source_id!r}")
            self._insert_permission(conn, permission)

        self._write(op)

    @staticmethod
    def _source_from_row(r: sqlite3.Row) -> DatasetSource:
        return DatasetSource(str(r["source_id"]), str(r["source_name"]), str(r["source_type"]),
                             str(r["description"]), str(r["known_findings"]))

    @staticmethod
    def _permission_from_row(r: sqlite3.Row) -> SourcePermission:
        return SourcePermission(
            source_id=str(r["source_id"]),
            permission_status=str(r["permission_status"]),
            grants=json.loads(r["grants_json"]),
            effective_date=str(r["effective_date"]),
            evidence_reference=str(r["evidence_reference"]),
            last_reviewed_at=str(r["last_reviewed_at"]),
        )

    def get_source(self, source_id: str) -> DatasetSource | None:
        with closing(self.connect()) as conn:
            r = conn.execute("SELECT * FROM dataset_sources WHERE source_id = ?", (source_id,)).fetchone()
        return None if r is None else self._source_from_row(r)

    def list_sources(self) -> list[DatasetSource]:
        with closing(self.connect()) as conn:
            rows = conn.execute("SELECT * FROM dataset_sources ORDER BY source_id").fetchall()
        return [self._source_from_row(r) for r in rows]

    def current_permission(self, source_id: str) -> SourcePermission | None:
        with closing(self.connect()) as conn:
            r = conn.execute(
                "SELECT * FROM dataset_permissions WHERE source_id = ? AND effective_date <= ? "
                "ORDER BY effective_date DESC, permission_id DESC LIMIT 1",
                (source_id, self.now_iso()),
            ).fetchone()
        return None if r is None else self._permission_from_row(r)

    def permission_history(self, source_id: str) -> list[SourcePermission]:
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM dataset_permissions WHERE source_id = ? ORDER BY effective_date, permission_id",
                (source_id,),
            ).fetchall()
        return [self._permission_from_row(r) for r in rows]

    def check_permission(
        self, source_id: str, *, uses: Iterable[str], provenances: Iterable[str] = ()
    ) -> PermissionDecision:
        source = self.get_source(source_id)
        permission = None if source is None else self.current_permission(source_id)
        return evaluate_permission(source, permission, uses=uses, provenances=provenances)

    # ------------------------------------------------------------------ builds

    def latest_build(self, dataset_id: str) -> DatasetManifest | None:
        with closing(self.connect()) as conn:
            r = conn.execute(
                "SELECT manifest_json FROM dataset_builds WHERE dataset_id = ? ORDER BY build_version DESC LIMIT 1",
                (dataset_id,),
            ).fetchone()
        return None if r is None else DatasetManifest.from_dict(json.loads(r["manifest_json"]))

    def save_build(
        self,
        manifest: DatasetManifest,
        observations: Sequence[DatasetObservation],
        quality: QualityReport,
        lineage: Sequence[LineageStep],
    ) -> None:
        """Persist a complete build atomically. Any failure leaves no trace of the build."""

        def op(conn: sqlite3.Connection) -> None:
            existing = conn.execute(
                "SELECT config_hash FROM dataset_manifests WHERE dataset_id = ?", (manifest.dataset_id,)
            ).fetchone()
            if existing is None:
                conn.execute(
                    "INSERT INTO dataset_manifests (dataset_id, dataset_name, description, data_partition, family, "
                    "source_id, config_hash, config_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (manifest.dataset_id, manifest.dataset_name, manifest.description, manifest.data_partition,
                     manifest.family, manifest.source_ids[0], manifest.config_hash, canonical_json(dict(manifest.config)),
                     self.now_iso()),
                )
            elif str(existing["config_hash"]) != manifest.config_hash:
                raise DatasetValidationError(f"{manifest.dataset_id}: config hash differs from registered dataset")
            current = conn.execute(
                "SELECT COALESCE(MAX(build_version), 0) FROM dataset_builds WHERE dataset_id = ?", (manifest.dataset_id,)
            ).fetchone()[0]
            if manifest.build_version != int(current) + 1:
                raise DatasetStorageError(
                    f"{manifest.dataset_id}: build_version {manifest.build_version} is not next ({int(current) + 1})"
                )
            conn.execute(
                "INSERT INTO dataset_builds (build_id, dataset_id, build_version, built_at, as_of, content_hash, "
                "source_revision_fingerprint, row_count, quality_status, previous_build_id, manifest_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (manifest.build_id, manifest.dataset_id, manifest.build_version, manifest.build_timestamp,
                 manifest.as_of, manifest.content_hash, manifest.source_revision_fingerprint, manifest.row_count,
                 manifest.quality_status, manifest.previous_build_id, canonical_json(manifest.to_dict())),
            )
            conn.executemany(
                "INSERT INTO dataset_observations (build_id, ordinal, series_id, observation_timestamp, row_json) "
                "VALUES (?, ?, ?, ?, ?)",
                [(manifest.build_id, i, o.series_id, o.observation_timestamp, observation_to_json(o))
                 for i, o in enumerate(observations)],
            )
            conn.executemany(
                "INSERT INTO dataset_quality_checks (build_id, check_id, category, status, metrics_json, detail) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [(manifest.build_id, c.check_id, c.category, c.status, canonical_json(dict(c.metrics)), c.detail)
                 for c in quality.checks],
            )
            conn.executemany(
                "INSERT INTO dataset_lineage (build_id, step, operation, detail, input_count, output_count) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [(manifest.build_id, s.step, s.operation, s.detail, s.input_count, s.output_count) for s in lineage],
            )
            conn.executemany(
                "INSERT INTO dataset_revisions (build_id, series_id, revision_ids_json) VALUES (?, ?, ?)",
                [(manifest.build_id, sid, canonical_json(list(revs)))
                 for sid, revs in sorted(manifest.source_revision_ids.items())],
            )

        self._write(op)

    def save_certifications(self, assessments: Sequence[SuitabilityAssessment]) -> None:
        now = self.now_iso()

        def op(conn: sqlite3.Connection) -> None:
            conn.executemany(
                "INSERT INTO dataset_certifications (build_id, purpose, status, technical_status, permission_status, "
                "assessment_json, assessed_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(a.build_id, a.purpose, a.status, a.technical_status, a.permission_status,
                  canonical_json(_assessment_to_dict(a)), now) for a in assessments],
            )

        self._write(op)

    # ------------------------------------------------------------------ reads

    def load_manifest(self, build_id: str) -> DatasetManifest | None:
        with closing(self.connect()) as conn:
            r = conn.execute("SELECT manifest_json FROM dataset_builds WHERE build_id = ?", (build_id,)).fetchone()
        return None if r is None else DatasetManifest.from_dict(json.loads(r["manifest_json"]))

    def load_observations(self, build_id: str) -> tuple[DatasetObservation, ...]:
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT row_json FROM dataset_observations WHERE build_id = ? ORDER BY ordinal", (build_id,)
            ).fetchall()
        return tuple(observation_from_json(r["row_json"]) for r in rows)

    def load_quality(self, build_id: str) -> QualityReport | None:
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM dataset_quality_checks WHERE build_id = ? ORDER BY category, check_id", (build_id,)
            ).fetchall()
        if not rows:
            return None
        checks = tuple(
            QualityCheck(str(r["check_id"]), str(r["category"]), str(r["status"]), json.loads(r["metrics_json"]),
                         str(r["detail"]))
            for r in rows
        )
        return QualityReport(worst_check_status([c.status for c in checks]), checks)

    def load_lineage(self, build_id: str) -> tuple[LineageStep, ...]:
        with closing(self.connect()) as conn:
            rows = conn.execute("SELECT * FROM dataset_lineage WHERE build_id = ? ORDER BY step", (build_id,)).fetchall()
        return tuple(LineageStep(int(r["step"]), str(r["operation"]), str(r["detail"]), int(r["input_count"]),
                                 int(r["output_count"])) for r in rows)

    def list_builds(self, dataset_id: str) -> list[DatasetManifest]:
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT manifest_json FROM dataset_builds WHERE dataset_id = ? ORDER BY build_version", (dataset_id,)
            ).fetchall()
        return [DatasetManifest.from_dict(json.loads(r["manifest_json"])) for r in rows]

    def list_datasets(self, *, include_synthetic: bool = False) -> list[dict[str, Any]]:
        q = "SELECT * FROM dataset_manifests"
        params: tuple[Any, ...] = ()
        if not include_synthetic:
            q += " WHERE data_partition != ?"
            params = (PARTITION_SYNTHETIC,)
        with closing(self.connect()) as conn:
            rows = conn.execute(q + " ORDER BY dataset_id", params).fetchall()
        return [
            {k: r[k] for k in ("dataset_id", "dataset_name", "description", "data_partition", "family", "source_id",
                               "config_hash", "created_at")}
            for r in rows
        ]

    def list_certifications(self, build_id: str) -> list[SuitabilityAssessment]:
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT assessment_json FROM dataset_certifications WHERE build_id = ? ORDER BY certification_id",
                (build_id,),
            ).fetchall()
        return [_assessment_from_dict(json.loads(r["assessment_json"])) for r in rows]
