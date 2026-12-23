"""Append-only SQLite (WAL) store for published historical evidence.

Kept in its own file beside the lab database (data/historical_intelligence/historical_evidence.sqlite)
so the existing lab database schema is never migrated. It follows the lab store's conventions:
every table is append-only (UPDATE and DELETE abort via triggers), writes use BEGIN IMMEDIATE
transactions, and corrections are new versions or new status events.

Only research code writes here. The live evidence provider opens the file read-only
(`mode=ro`) and never creates it.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

from .evidence import EvidenceRecord, transition_allowed
from .models import LabStorageError

DEFAULT_EVIDENCE_DB_RELATIVE = Path("data") / "historical_intelligence" / "historical_evidence.sqlite"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS research_runs (
    run_id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    dataset_partition TEXT NOT NULL,
    config_json TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    engine_version TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evidence_records (
    evidence_id TEXT PRIMARY KEY,
    key_hash TEXT NOT NULL,
    version INTEGER NOT NULL,
    lineage_parent TEXT,
    pattern_id TEXT NOT NULL,
    instrument TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    research_run_id TEXT NOT NULL REFERENCES research_runs(run_id),
    record_json TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (key_hash, version)
);
CREATE INDEX IF NOT EXISTS evidence_lookup ON evidence_records (instrument, timeframe, pattern_id);
CREATE TABLE IF NOT EXISTS evidence_status_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    evidence_id TEXT NOT NULL REFERENCES evidence_records(evidence_id),
    from_status TEXT NOT NULL,
    to_status TEXT NOT NULL,
    reason TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dataset_manifests (
    manifest_id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id TEXT NOT NULL,
    manifest_hash TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

_IMMUTABLE = ("research_runs", "evidence_records", "evidence_status_events", "dataset_manifests")


def _triggers() -> str:
    return "\n".join(
        f"CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t} "
        f"BEGIN SELECT RAISE(ABORT, '{t} is append-only'); END;"
        for t in _IMMUTABLE for op in ("UPDATE", "DELETE"))


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class EvidenceStore:
    def __init__(self, db_path: Path | str, *, clock: Callable[[], datetime] = _utc_now) -> None:
        self.db_path = Path(db_path)
        self._clock = clock
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(_SCHEMA + _triggers())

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

    # ------------------------------------------------------------------ runs

    def save_run(self, run_id: str, *, dataset_id: str, dataset_partition: str, config: dict[str, Any],
                 summary: dict[str, Any], engine_version: str) -> None:
        with self._connect() as conn:
            conn.execute("INSERT INTO research_runs VALUES (?,?,?,?,?,?,?)",
                         (run_id, dataset_id, dataset_partition, json.dumps(config, sort_keys=True, default=str),
                          json.dumps(summary, sort_keys=True, default=str), engine_version, self.now_iso()))

    def runs(self) -> tuple[dict[str, Any], ...]:
        with self._connect() as conn:
            rows = conn.execute("SELECT run_id, dataset_id, dataset_partition, config_json, summary_json, "
                                "engine_version, created_at FROM research_runs ORDER BY created_at").fetchall()
        keys = ("run_id", "dataset_id", "dataset_partition", "config", "summary", "engine_version", "created_at")
        return tuple({**dict(zip(keys, r)), "config": json.loads(r[3]), "summary": json.loads(r[4])} for r in rows)

    # ------------------------------------------------------------------ evidence

    def next_version(self, key_hash: str) -> tuple[int, str | None]:
        with self._connect() as conn:
            row = conn.execute("SELECT version, evidence_id FROM evidence_records WHERE key_hash=? "
                               "ORDER BY version DESC LIMIT 1", (key_hash,)).fetchone()
        return (1, None) if row is None else (row[0] + 1, row[1])

    def append_evidence(self, record: EvidenceRecord, *, initial_events: tuple[tuple[str, str], ...] = ()) -> None:
        """Insert a record plus its first status events in one transaction."""
        record.validate()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT MAX(version) FROM evidence_records WHERE key_hash=?",
                               (record.key_hash(),)).fetchone()
            current = row[0] or 0
            if record.version != current + 1:
                raise LabStorageError(f"evidence version must be {current + 1}, got {record.version}")
            conn.execute("INSERT INTO evidence_records VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                         (record.evidence_id, record.key_hash(), record.version, record.lineage_parent,
                          record.pattern_id, record.instrument, record.timeframe, record.research_run_id,
                          record.to_json(), record.payload_hash(), record.created_at))
            status = ""
            for to_status, reason in (("UNVALIDATED", "record created"),) + tuple(initial_events):
                self._append_status(conn, record.evidence_id, status, to_status, reason)
                status = to_status

    def publish_run(self, run_id: str, *, dataset_id: str, dataset_partition: str, config: dict[str, Any],
                    summary: dict[str, Any], engine_version: str,
                    drafts: list[tuple[EvidenceRecord, tuple[tuple[str, str], ...]]],
                    supersede_scope: tuple[str, str, tuple[str, ...]] | None = None) -> list[EvidenceRecord]:
        """Publish a run atomically: the run row, every record (versioned against the latest record for its
        key, with lineage) and their status events, and STALE events for superseded records.

        With `supersede_scope` = (instrument, timeframe, pattern_ids), the latest record of every key in
        that scope that this run did not reproduce is also marked STALE, so evidence from an earlier
        dataset version or methodology never remains current silently."""
        published = []
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("INSERT INTO research_runs VALUES (?,?,?,?,?,?,?)",
                         (run_id, dataset_id, dataset_partition, json.dumps(config, sort_keys=True, default=str),
                          json.dumps(summary, sort_keys=True, default=str), engine_version, self.now_iso()))
            for draft, events in drafts:
                row = conn.execute("SELECT version, evidence_id FROM evidence_records WHERE key_hash=? "
                                   "ORDER BY version DESC LIMIT 1", (draft.key_hash(),)).fetchone()
                version, parent = (1, None) if row is None else (row[0] + 1, row[1])
                rec = EvidenceRecord(**{**draft.__dict__, "version": version, "lineage_parent": parent})
                rec.validate()
                if parent is not None:
                    cur = conn.execute("SELECT to_status FROM evidence_status_events WHERE evidence_id=? "
                                       "ORDER BY event_id DESC LIMIT 1", (parent,)).fetchone()
                    cur_status = cur[0] if cur else ""
                    if transition_allowed(cur_status, "STALE"):
                        self._append_status(conn, parent, cur_status, "STALE", f"superseded by {rec.evidence_id}")
                conn.execute("INSERT INTO evidence_records VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                             (rec.evidence_id, rec.key_hash(), rec.version, rec.lineage_parent, rec.pattern_id,
                              rec.instrument, rec.timeframe, rec.research_run_id, rec.to_json(), rec.payload_hash(),
                              rec.created_at))
                status = ""
                for to_status, reason in (("UNVALIDATED", "record created"),) + tuple(events):
                    self._append_status(conn, rec.evidence_id, status, to_status, reason)
                    status = to_status
                published.append(rec)
            if supersede_scope is not None:
                instrument, timeframe, pattern_ids = supersede_scope
                fresh = {r.key_hash() for r in published}
                marks = ",".join("?" * len(pattern_ids))
                rows = conn.execute(
                    "SELECT key_hash, evidence_id, MAX(version) FROM evidence_records WHERE instrument=? AND "
                    f"timeframe=? AND pattern_id IN ({marks}) GROUP BY key_hash",
                    (instrument, timeframe, *pattern_ids)).fetchall() if pattern_ids else []
                for key_hash, evidence_id, _ in rows:
                    if key_hash in fresh:
                        continue
                    cur = conn.execute("SELECT to_status FROM evidence_status_events WHERE evidence_id=? "
                                       "ORDER BY event_id DESC LIMIT 1", (evidence_id,)).fetchone()
                    cur_status = cur[0] if cur else ""
                    if transition_allowed(cur_status, "STALE"):
                        self._append_status(conn, evidence_id, cur_status, "STALE",
                                            f"not reproduced by run {run_id} (dataset or methodology changed)")
        return published

    def _append_status(self, conn: sqlite3.Connection, evidence_id: str, current: str, new: str, reason: str) -> None:
        if not transition_allowed(current, new):
            raise LabStorageError(f"status transition {current or '(none)'} -> {new} is not allowed")
        conn.execute("INSERT INTO evidence_status_events (evidence_id, from_status, to_status, reason, recorded_at) "
                     "VALUES (?,?,?,?,?)", (evidence_id, current, new, reason, self.now_iso()))

    def append_status(self, evidence_id: str, new_status: str, reason: str) -> None:
        if not reason.strip():
            raise LabStorageError("a status change requires a reason")
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("SELECT 1 FROM evidence_records WHERE evidence_id=?", (evidence_id,)).fetchone() is None:
                raise LabStorageError(f"evidence {evidence_id} not found")
            row = conn.execute("SELECT to_status FROM evidence_status_events WHERE evidence_id=? "
                               "ORDER BY event_id DESC LIMIT 1", (evidence_id,)).fetchone()
            self._append_status(conn, evidence_id, row[0] if row else "", new_status, reason)

    def status(self, evidence_id: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute("SELECT to_status FROM evidence_status_events WHERE evidence_id=? "
                               "ORDER BY event_id DESC LIMIT 1", (evidence_id,)).fetchone()
        return None if row is None else row[0]

    def status_history(self, evidence_id: str) -> tuple[tuple[str, str, str, str], ...]:
        with self._connect() as conn:
            rows = conn.execute("SELECT from_status, to_status, reason, recorded_at FROM evidence_status_events "
                                "WHERE evidence_id=? ORDER BY event_id", (evidence_id,)).fetchall()
        return tuple(tuple(r) for r in rows)

    def record(self, evidence_id: str) -> EvidenceRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT record_json FROM evidence_records WHERE evidence_id=?",
                               (evidence_id,)).fetchone()
        return None if row is None else EvidenceRecord.from_json(row[0])

    def records(self) -> tuple[tuple[EvidenceRecord, str], ...]:
        return load_evidence_rows(self.db_path, read_only=False)

    def table_counts(self) -> dict[str, int]:
        with self._connect() as conn:
            return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in _IMMUTABLE}

    # ------------------------------------------------------------------ manifests

    def save_manifest(self, dataset_id: str, manifest_hash: str, manifest: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute("INSERT INTO dataset_manifests (dataset_id, manifest_hash, manifest_json, created_at) "
                         "VALUES (?,?,?,?)", (dataset_id, manifest_hash, json.dumps(manifest, sort_keys=True),
                                              self.now_iso()))

    def manifests(self) -> tuple[dict[str, Any], ...]:
        with self._connect() as conn:
            rows = conn.execute("SELECT dataset_id, manifest_hash, manifest_json, created_at FROM dataset_manifests "
                                "ORDER BY manifest_id").fetchall()
        return tuple({"dataset_id": r[0], "manifest_hash": r[1], "manifest": json.loads(r[2]), "created_at": r[3]}
                     for r in rows)


_LATEST_SQL = (
    "SELECT r.record_json, (SELECT e.to_status FROM evidence_status_events e WHERE e.evidence_id = r.evidence_id "
    "ORDER BY e.event_id DESC LIMIT 1) FROM evidence_records r ORDER BY r.created_at, r.evidence_id"
)


def load_evidence_rows(db_path: Path | str, *, read_only: bool = True, timeout: float = 0.5
                       ) -> tuple[tuple[EvidenceRecord, str], ...]:
    """Every record with its current status. Read-only mode never creates or modifies the file."""
    path = Path(db_path)
    if read_only:
        if not path.is_file():
            raise FileNotFoundError(str(path.name))
        conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=timeout)
    else:
        conn = sqlite3.connect(path, timeout=timeout)
    try:
        if read_only:
            conn.execute("PRAGMA query_only=ON")
        rows = conn.execute(_LATEST_SQL).fetchall()
    finally:
        conn.close()
    return tuple((EvidenceRecord.from_json(r[0]), r[1] or "") for r in rows)


__all__ = ["DEFAULT_EVIDENCE_DB_RELATIVE", "EvidenceStore", "load_evidence_rows"]
