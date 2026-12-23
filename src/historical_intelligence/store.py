"""Dedicated SQLite (WAL) store for the M3 Historical Intelligence Lab.

This database is separate from every live, paper and other research database.
Datasets, candles, permissions, quality reports, experiments and journal revisions
are append-only (enforced by triggers); corrections create new versions.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Sequence

from .models import (
    DatasetInfo,
    LabStorageError,
    PermissionRecord,
    RawRecord,
)
from .permissions import default_permission_records


DEFAULT_DB_RELATIVE = Path("data") / "historical_intelligence" / "historical_lab.sqlite"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS permissions (
    permission_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    status TEXT NOT NULL,
    granted_uses TEXT NOT NULL,
    evidence TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS datasets (
    dataset_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    version INTEGER NOT NULL,
    source_id TEXT NOT NULL,
    partition TEXT NOT NULL,
    permission_status TEXT NOT NULL,
    permission_snapshot TEXT NOT NULL,
    file_name TEXT,
    file_sha256 TEXT,
    file_size INTEGER,
    content_hash TEXT NOT NULL,
    ingested_at TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    timezone TEXT NOT NULL,
    row_count INTEGER NOT NULL,
    first_timestamp TEXT,
    last_timestamp TEXT,
    label TEXT NOT NULL,
    generator TEXT NOT NULL,
    UNIQUE (name, version)
);
CREATE TABLE IF NOT EXISTS raw_records (
    dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id),
    row_no INTEGER NOT NULL,
    raw_timestamp TEXT NOT NULL,
    open_raw TEXT NOT NULL,
    high_raw TEXT NOT NULL,
    low_raw TEXT NOT NULL,
    close_raw TEXT NOT NULL,
    volume_raw TEXT,
    PRIMARY KEY (dataset_id, row_no)
);
CREATE TABLE IF NOT EXISTS quality_reports (
    report_id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id),
    report_hash TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    report_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS experiments (
    experiment_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    title TEXT NOT NULL,
    dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id),
    spec_json TEXT NOT NULL,
    reproducibility_hash TEXT NOT NULL,
    result_json TEXT NOT NULL,
    result_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (experiment_id, version)
);
CREATE TABLE IF NOT EXISTS journal_revisions (
    entry_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (entry_id, revision)
);
"""

_IMMUTABLE = ("permissions", "datasets", "raw_records", "quality_reports", "experiments", "journal_revisions")


def _triggers() -> str:
    parts = []
    for table in _IMMUTABLE:
        for op in ("UPDATE", "DELETE"):
            parts.append(
                f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table} "
                f"BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END;"
            )
    return "\n".join(parts)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class HistoricalLabStore:
    def __init__(self, db_path: Path | str, *, clock: Callable[[], datetime] = _utc_now) -> None:
        self.db_path = Path(db_path)
        self._clock = clock
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(_SCHEMA + _triggers())
            if conn.execute("SELECT COUNT(*) FROM permissions").fetchone()[0] == 0:
                for rec in default_permission_records():
                    self._insert_permission(conn, rec)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def now_iso(self) -> str:
        return self._clock().astimezone(timezone.utc).isoformat(timespec="microseconds")

    # ------------------------------------------------------------------ permissions

    @staticmethod
    def _insert_permission(conn: sqlite3.Connection, rec: PermissionRecord) -> None:
        conn.execute(
            "INSERT INTO permissions (source_id, status, granted_uses, evidence, recorded_at) VALUES (?,?,?,?,?)",
            (rec.source_id, rec.status, json.dumps(sorted(rec.granted_uses)), rec.evidence, rec.recorded_at),
        )

    def record_permission(self, rec: PermissionRecord) -> None:
        """Append a permission review. Only an owner-documented review should call this."""
        if not rec.evidence.strip():
            raise LabStorageError("permission evidence reference is required")
        with self._connect() as conn:
            self._insert_permission(conn, rec)

    def latest_permission(self, source_id: str) -> PermissionRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT source_id, status, granted_uses, evidence, recorded_at FROM permissions "
                "WHERE source_id=? ORDER BY permission_id DESC LIMIT 1", (source_id,)).fetchone()
        if row is None:
            return None
        return PermissionRecord(row[0], row[1], tuple(json.loads(row[2])), row[3], row[4])

    def permission_history(self, source_id: str) -> tuple[PermissionRecord, ...]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT source_id, status, granted_uses, evidence, recorded_at FROM permissions "
                "WHERE source_id=? ORDER BY permission_id", (source_id,)).fetchall()
        return tuple(PermissionRecord(r[0], r[1], tuple(json.loads(r[2])), r[3], r[4]) for r in rows)

    # ------------------------------------------------------------------ datasets

    def next_version(self, name: str) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT MAX(version) FROM datasets WHERE name=?", (name,)).fetchone()
        return (row[0] or 0) + 1

    def save_dataset(self, info: DatasetInfo, records: Sequence[RawRecord]) -> None:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            current = conn.execute("SELECT MAX(version) FROM datasets WHERE name=?", (info.name,)).fetchone()[0] or 0
            if info.version != current + 1:
                raise LabStorageError(f"dataset version must be {current + 1}, got {info.version}")
            conn.execute(
                "INSERT INTO datasets VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (info.dataset_id, info.name, info.version, info.source_id, info.partition, info.permission_status,
                 json.dumps(dict(info.permission_snapshot), sort_keys=True), info.file_name, info.file_sha256,
                 info.file_size, info.content_hash, info.ingested_at, info.timeframe, info.timezone, info.row_count,
                 info.first_timestamp, info.last_timestamp, info.label, json.dumps(dict(info.generator), sort_keys=True)),
            )
            conn.executemany(
                "INSERT INTO raw_records VALUES (?,?,?,?,?,?,?,?)",
                [(info.dataset_id, r.row_no, r.raw_timestamp, r.open_raw, r.high_raw, r.low_raw, r.close_raw,
                  r.volume_raw) for r in records],
            )

    @staticmethod
    def _dataset_from_row(row: Sequence[Any]) -> DatasetInfo:
        return DatasetInfo(
            dataset_id=row[0], name=row[1], version=row[2], source_id=row[3], partition=row[4],
            permission_status=row[5], permission_snapshot=json.loads(row[6]), file_name=row[7], file_sha256=row[8],
            file_size=row[9], content_hash=row[10], ingested_at=row[11], timeframe=row[12], timezone=row[13],
            row_count=row[14], first_timestamp=row[15], last_timestamp=row[16], label=row[17],
            generator=json.loads(row[18]),
        )

    def datasets(self) -> tuple[DatasetInfo, ...]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM datasets ORDER BY ingested_at, dataset_id").fetchall()
        return tuple(self._dataset_from_row(r) for r in rows)

    def dataset(self, dataset_id: str) -> DatasetInfo | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM datasets WHERE dataset_id=?", (dataset_id,)).fetchone()
        return None if row is None else self._dataset_from_row(row)

    def raw_records(self, dataset_id: str) -> tuple[RawRecord, ...]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT row_no, raw_timestamp, open_raw, high_raw, low_raw, close_raw, volume_raw FROM raw_records "
                "WHERE dataset_id=? ORDER BY row_no", (dataset_id,)).fetchall()
        return tuple(RawRecord(*r) for r in rows)

    # ------------------------------------------------------------------ quality reports

    def save_quality_report(self, dataset_id: str, report_hash: str, report_json: str) -> None:
        with self._connect() as conn:
            conn.execute("INSERT INTO quality_reports (dataset_id, report_hash, generated_at, report_json) VALUES (?,?,?,?)",
                         (dataset_id, report_hash, self.now_iso(), report_json))

    def quality_reports(self, dataset_id: str) -> tuple[tuple[str, str], ...]:
        with self._connect() as conn:
            rows = conn.execute("SELECT report_hash, generated_at FROM quality_reports WHERE dataset_id=? "
                                "ORDER BY report_id", (dataset_id,)).fetchall()
        return tuple((r[0], r[1]) for r in rows)

    # ------------------------------------------------------------------ experiments

    def save_experiment(self, experiment_id: str, title: str, dataset_id: str, spec_json: str,
                        reproducibility_hash: str, result_json: str, result_hash: str) -> int:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            current = conn.execute("SELECT MAX(version) FROM experiments WHERE experiment_id=?",
                                   (experiment_id,)).fetchone()[0] or 0
            version = current + 1
            conn.execute("INSERT INTO experiments VALUES (?,?,?,?,?,?,?,?,?)",
                         (experiment_id, version, title, dataset_id, spec_json, reproducibility_hash, result_json,
                          result_hash, self.now_iso()))
        return version

    def experiment_versions(self, experiment_id: str) -> tuple[dict[str, Any], ...]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT experiment_id, version, title, dataset_id, spec_json, reproducibility_hash, result_json, "
                "result_hash, created_at FROM experiments WHERE experiment_id=? ORDER BY version",
                (experiment_id,)).fetchall()
        keys = ("experiment_id", "version", "title", "dataset_id", "spec_json", "reproducibility_hash", "result_json",
                "result_hash", "created_at")
        return tuple(dict(zip(keys, r)) for r in rows)

    def experiments(self) -> tuple[dict[str, Any], ...]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT experiment_id, MAX(version), title, dataset_id, reproducibility_hash, created_at FROM experiments "
                "GROUP BY experiment_id ORDER BY created_at").fetchall()
        return tuple(dict(zip(("experiment_id", "version", "title", "dataset_id", "reproducibility_hash",
                                "created_at"), r)) for r in rows)

    # ------------------------------------------------------------------ journal

    def append_journal_revision(self, entry_id: str, payload: dict[str, Any]) -> int:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            current = conn.execute("SELECT MAX(revision) FROM journal_revisions WHERE entry_id=?",
                                   (entry_id,)).fetchone()[0] or 0
            conn.execute("INSERT INTO journal_revisions VALUES (?,?,?,?)",
                         (entry_id, current + 1, json.dumps(payload, sort_keys=True), self.now_iso()))
        return current + 1

    def journal_revisions(self, entry_id: str) -> tuple[tuple[int, dict[str, Any], str], ...]:
        with self._connect() as conn:
            rows = conn.execute("SELECT revision, payload_json, created_at FROM journal_revisions WHERE entry_id=? "
                                "ORDER BY revision", (entry_id,)).fetchall()
        return tuple((r[0], json.loads(r[1]), r[2]) for r in rows)

    def journal_entry_ids(self) -> tuple[str, ...]:
        with self._connect() as conn:
            rows = conn.execute("SELECT entry_id, MIN(created_at) AS c FROM journal_revisions GROUP BY entry_id "
                                "ORDER BY c").fetchall()
        return tuple(r[0] for r in rows)

    def table_counts(self, tables: Iterable[str] = _IMMUTABLE) -> dict[str, int]:
        with self._connect() as conn:
            return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
