"""Independent SQLite WAL store for QORVEX M2.4 Breadth Intelligence.

The store owns its own database file. It never opens the macro, sector, volatility,
knowledge, compliance or paper-session databases, nor any PostgreSQL database.
"""

from __future__ import annotations

from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
import sqlite3
import time
import uuid
from typing import Any, Callable, Iterable, TypeVar

from .models import (
    ALL_DATA_MODES,
    ALL_INSTRUMENT_KINDS,
    ALL_PERMISSION_STATUSES,
    ALL_PROVENANCES,
    ALL_QUALITY_STATUSES,
    ALL_SOURCE_TYPES,
    MODE_SYNTHETIC_ONLY,
    PROV_GENUINE_LIVE,
    PROV_SYNTHETIC_TEST_FIXTURE,
    USE_HISTORICAL_RESEARCH,
    USE_INGEST,
    USE_LIVE_RESEARCH,
    BreadthPermissionError,
    BreadthSource,
    BreadthStorageError,
    BreadthValidationError,
    ConstituentMembership,
    ConstituentWeight,
    IngestionResult,
    PermissionDecision,
    PriceObservation,
    SourcePermission,
    parse_utc,
    to_utc_iso,
)
from .registry import DEFAULT_SOURCES, evaluate_permission


T = TypeVar("T")

PARTITION_GENUINE = "GENUINE"
PARTITION_SYNTHETIC = "SYNTHETIC"

BATCH_COMMITTED = "COMMITTED"
BATCH_FAILED = "FAILED_ROLLED_BACK"

QE_DUPLICATE_MEMBERSHIP = "DUPLICATE_MEMBERSHIP"
QE_DUPLICATE_PRICE = "DUPLICATE_PRICE_OBSERVATION"
QE_DUPLICATE_WEIGHT = "DUPLICATE_WEIGHT"
QE_BATCH_FAILED = "BATCH_FAILED"


def _partition(provenance: str) -> str:
    return PARTITION_SYNTHETIC if provenance == PROV_SYNTHETIC_TEST_FIXTURE else PARTITION_GENUINE


def _mode_partition(data_mode: str) -> str:
    if data_mode not in ALL_DATA_MODES:
        raise BreadthValidationError(f"Invalid data_mode: {data_mode!r}")
    return PARTITION_SYNTHETIC if data_mode == MODE_SYNTHETIC_ONLY else PARTITION_GENUINE


def _research_use(provenance: str) -> str:
    return USE_LIVE_RESEARCH if provenance == PROV_GENUINE_LIVE else USE_HISTORICAL_RESEARCH


def _dec(value: Any, label: str) -> Decimal:
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise BreadthValidationError(f"{label} is not a number: {value!r}") from exc
    if not d.is_finite():
        raise BreadthValidationError(f"{label} must be finite: {value!r}")
    return d


def _opt_str(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS breadth_sources (
        source_id TEXT PRIMARY KEY,
        source_name TEXT NOT NULL,
        source_type TEXT NOT NULL,
        description TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS breadth_permissions (
        permission_id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_id TEXT NOT NULL REFERENCES breadth_sources(source_id),
        permission_status TEXT NOT NULL CHECK (permission_status IN (
            'AVAILABLE_AND_AUTHORISED', 'AVAILABLE_PERMISSION_UNCONFIRMED',
            'PAID_SUBSCRIPTION_REQUIRED', 'BLOCKED', 'NOT_AVAILABLE')),
        permitted_use TEXT NOT NULL,
        storage_permission INTEGER NOT NULL CHECK (storage_permission IN (0, 1)),
        historical_replay_permission INTEGER NOT NULL CHECK (historical_replay_permission IN (0, 1)),
        effective_date TEXT NOT NULL,
        evidence_reference TEXT NOT NULL,
        last_reviewed_at TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS breadth_indices (
        index_id TEXT PRIMARY KEY,
        index_name TEXT NOT NULL,
        description TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS breadth_ingestion_batches (
        batch_id TEXT PRIMARY KEY,
        source_id TEXT NOT NULL REFERENCES breadth_sources(source_id),
        data_kind TEXT NOT NULL,
        provenance TEXT NOT NULL,
        status TEXT NOT NULL,
        started_at TEXT NOT NULL,
        completed_at TEXT,
        inserted INTEGER NOT NULL DEFAULT 0,
        duplicates INTEGER NOT NULL DEFAULT 0,
        revisions INTEGER NOT NULL DEFAULT 0,
        detail TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS breadth_constituents (
        row_id INTEGER PRIMARY KEY AUTOINCREMENT,
        index_id TEXT NOT NULL REFERENCES breadth_indices(index_id),
        membership_id TEXT NOT NULL,
        constituent_id TEXT NOT NULL,
        instrument_symbol TEXT NOT NULL,
        instrument_name TEXT,
        effective_from TEXT NOT NULL,
        effective_to TEXT,
        source_id TEXT NOT NULL REFERENCES breadth_sources(source_id),
        provenance TEXT NOT NULL,
        data_partition TEXT NOT NULL CHECK (data_partition IN ('GENUINE', 'SYNTHETIC')),
        revision_id INTEGER NOT NULL CHECK (revision_id >= 1),
        published_at TEXT NOT NULL,
        retrieved_at TEXT NOT NULL,
        quality_status TEXT NOT NULL,
        batch_id TEXT NOT NULL REFERENCES breadth_ingestion_batches(batch_id),
        CHECK (effective_to IS NULL OR effective_to > effective_from),
        UNIQUE (index_id, data_partition, membership_id, revision_id)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_breadth_constituents_lookup
        ON breadth_constituents (index_id, data_partition, constituent_id)
    """,
    """
    CREATE TABLE IF NOT EXISTS breadth_price_observations (
        row_id INTEGER PRIMARY KEY AUTOINCREMENT,
        instrument_id TEXT NOT NULL,
        instrument_kind TEXT NOT NULL CHECK (instrument_kind IN ('CONSTITUENT', 'INDEX')),
        timeframe TEXT NOT NULL,
        observation_timestamp TEXT NOT NULL,
        open TEXT,
        high TEXT,
        low TEXT,
        close TEXT NOT NULL,
        volume INTEGER,
        source_id TEXT NOT NULL REFERENCES breadth_sources(source_id),
        provenance TEXT NOT NULL,
        data_partition TEXT NOT NULL CHECK (data_partition IN ('GENUINE', 'SYNTHETIC')),
        revision_id INTEGER NOT NULL CHECK (revision_id >= 1),
        published_at TEXT NOT NULL,
        retrieved_at TEXT NOT NULL,
        quality_status TEXT NOT NULL,
        batch_id TEXT NOT NULL REFERENCES breadth_ingestion_batches(batch_id),
        UNIQUE (instrument_id, timeframe, observation_timestamp, data_partition, revision_id)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_breadth_prices_lookup
        ON breadth_price_observations (data_partition, timeframe, instrument_id, observation_timestamp)
    """,
    """
    CREATE TABLE IF NOT EXISTS breadth_constituent_weights (
        row_id INTEGER PRIMARY KEY AUTOINCREMENT,
        index_id TEXT NOT NULL REFERENCES breadth_indices(index_id),
        constituent_id TEXT NOT NULL,
        weight_pct TEXT NOT NULL,
        effective_at TEXT NOT NULL,
        source_id TEXT NOT NULL REFERENCES breadth_sources(source_id),
        provenance TEXT NOT NULL,
        data_partition TEXT NOT NULL CHECK (data_partition IN ('GENUINE', 'SYNTHETIC')),
        retrieved_at TEXT NOT NULL,
        batch_id TEXT NOT NULL REFERENCES breadth_ingestion_batches(batch_id),
        UNIQUE (index_id, constituent_id, effective_at, data_partition)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS breadth_quality_events (
        event_id TEXT PRIMARY KEY,
        batch_id TEXT,
        source_id TEXT,
        instrument_id TEXT,
        event_type TEXT NOT NULL,
        detail TEXT NOT NULL,
        occurred_at TEXT NOT NULL
    )
    """,
)


@dataclass(frozen=True)
class MembershipQueryResult:
    members: tuple[ConstituentMembership, ...]
    unauthorised_excluded: int


@dataclass(frozen=True)
class PriceQueryResult:
    series: dict[str, tuple[PriceObservation, ...]]
    future_excluded: int
    unauthorised_excluded: int


def _intervals_overlap(a_from: str, a_to: str | None, b_from: str, b_to: str | None) -> bool:
    return (b_to is None or a_from < b_to) and (a_to is None or b_from < a_to)


def _visible_revision(rows: list[sqlite3.Row], known_as_of: str) -> sqlite3.Row | None:
    """Revision 1 is always visible; later corrections only once published by `known_as_of`."""
    best: sqlite3.Row | None = None
    for r in rows:
        if int(r["revision_id"]) == 1 or str(r["published_at"]) <= known_as_of:
            if best is None or int(r["revision_id"]) > int(best["revision_id"]):
                best = r
    return best


class BreadthResearchStore:
    """Independent SQLite WAL store for NIFTY breadth and constituent research data."""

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

    def _now_iso(self) -> str:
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
        """Run `fn` in one IMMEDIATE transaction, retrying a bounded number of times on lock errors."""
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
        raise BreadthStorageError(
            f"breadth_store_locked_after_{self._max_lock_retries}_attempts:{last_exc}"
        )

    def _init_db(self) -> None:
        for attempt in range(self._max_lock_retries):
            try:
                with closing(self.connect()) as conn:
                    mode = conn.execute("PRAGMA journal_mode=WAL").fetchone()
                    if not mode or str(mode[0]).lower() != "wal":
                        raise BreadthStorageError(f"failed_to_enable_wal:{mode}")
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
                    raise BreadthStorageError(f"breadth_wal_init_failed:{exc}") from exc
                if self._lock_retry_delay_seconds > 0:
                    time.sleep(self._lock_retry_delay_seconds)

    def journal_mode(self) -> str:
        with closing(self.connect()) as conn:
            return str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower()

    # ------------------------------------------------------------------ sources & permissions

    @staticmethod
    def _validate_source(source: BreadthSource) -> None:
        if not source.source_id.strip():
            raise BreadthValidationError("source_id must be non-empty")
        if source.source_type not in ALL_SOURCE_TYPES:
            raise BreadthValidationError(f"Invalid source_type: {source.source_type!r}")

    @staticmethod
    def _validate_permission(permission: SourcePermission) -> None:
        if permission.permission_status not in ALL_PERMISSION_STATUSES:
            raise BreadthValidationError(f"Invalid permission_status: {permission.permission_status!r}")
        parse_utc(permission.effective_date)
        parse_utc(permission.last_reviewed_at)

    def _seed_source(self, source: BreadthSource, permission: SourcePermission) -> None:
        def op(conn: sqlite3.Connection) -> None:
            if conn.execute("SELECT 1 FROM breadth_sources WHERE source_id = ?", (source.source_id,)).fetchone():
                return
            self._insert_source(conn, source)
            self._insert_permission(conn, permission)

        self._write(op)

    def _insert_source(self, conn: sqlite3.Connection, source: BreadthSource) -> None:
        conn.execute(
            "INSERT INTO breadth_sources (source_id, source_name, source_type, description, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (source.source_id, source.source_name, source.source_type, source.description, self._now_iso()),
        )

    def _insert_permission(self, conn: sqlite3.Connection, permission: SourcePermission) -> None:
        conn.execute(
            """
            INSERT INTO breadth_permissions (
                source_id, permission_status, permitted_use, storage_permission,
                historical_replay_permission, effective_date, evidence_reference,
                last_reviewed_at, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                permission.source_id,
                permission.permission_status,
                permission.permitted_use,
                int(bool(permission.storage_permission)),
                int(bool(permission.historical_replay_permission)),
                to_utc_iso(permission.effective_date),
                permission.evidence_reference,
                to_utc_iso(permission.last_reviewed_at),
                self._now_iso(),
            ),
        )

    def register_source(self, source: BreadthSource, permission: SourcePermission) -> None:
        """Register a new source with its initial permission record (owner action)."""
        self._validate_source(source)
        self._validate_permission(permission)
        if permission.source_id != source.source_id:
            raise BreadthValidationError("permission.source_id must match source.source_id")

        def op(conn: sqlite3.Connection) -> None:
            if conn.execute("SELECT 1 FROM breadth_sources WHERE source_id = ?", (source.source_id,)).fetchone():
                raise BreadthValidationError(f"Source already registered: {source.source_id!r}")
            self._insert_source(conn, source)
            self._insert_permission(conn, permission)

        self._write(op)

    def record_permission(self, permission: SourcePermission) -> None:
        """Append a permission review. History is retained; the latest effective record applies."""
        self._validate_permission(permission)

        def op(conn: sqlite3.Connection) -> None:
            if not conn.execute(
                "SELECT 1 FROM breadth_sources WHERE source_id = ?", (permission.source_id,)
            ).fetchone():
                raise BreadthValidationError(f"Unknown source: {permission.source_id!r}")
            self._insert_permission(conn, permission)

        self._write(op)

    def get_source(self, source_id: str) -> BreadthSource | None:
        with closing(self.connect()) as conn:
            row = conn.execute("SELECT * FROM breadth_sources WHERE source_id = ?", (source_id,)).fetchone()
        return None if row is None else self._source_from_row(row)

    def list_sources(self) -> list[BreadthSource]:
        with closing(self.connect()) as conn:
            rows = conn.execute("SELECT * FROM breadth_sources ORDER BY source_id").fetchall()
        return [self._source_from_row(r) for r in rows]

    @staticmethod
    def _source_from_row(row: sqlite3.Row) -> BreadthSource:
        return BreadthSource(
            source_id=str(row["source_id"]),
            source_name=str(row["source_name"]),
            source_type=str(row["source_type"]),
            description=str(row["description"]),
        )

    @staticmethod
    def _permission_from_row(row: sqlite3.Row) -> SourcePermission:
        return SourcePermission(
            source_id=str(row["source_id"]),
            permission_status=str(row["permission_status"]),
            permitted_use=str(row["permitted_use"]),
            storage_permission=bool(int(row["storage_permission"])),
            historical_replay_permission=bool(int(row["historical_replay_permission"])),
            effective_date=str(row["effective_date"]),
            evidence_reference=str(row["evidence_reference"]),
            last_reviewed_at=str(row["last_reviewed_at"]),
        )

    def _current_permission(self, conn: sqlite3.Connection, source_id: str) -> SourcePermission | None:
        row = conn.execute(
            """
            SELECT * FROM breadth_permissions
            WHERE source_id = ? AND effective_date <= ?
            ORDER BY effective_date DESC, permission_id DESC
            LIMIT 1
            """,
            (source_id, self._now_iso()),
        ).fetchone()
        return None if row is None else self._permission_from_row(row)

    def current_permission(self, source_id: str) -> SourcePermission | None:
        with closing(self.connect()) as conn:
            return self._current_permission(conn, source_id)

    def permission_history(self, source_id: str) -> list[SourcePermission]:
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM breadth_permissions WHERE source_id = ? ORDER BY effective_date, permission_id",
                (source_id,),
            ).fetchall()
        return [self._permission_from_row(r) for r in rows]

    def _decide(self, conn: sqlite3.Connection, source_id: str, *, use: str, provenance: str) -> PermissionDecision:
        row = conn.execute("SELECT * FROM breadth_sources WHERE source_id = ?", (source_id,)).fetchone()
        source = None if row is None else self._source_from_row(row)
        permission = None if source is None else self._current_permission(conn, source_id)
        return evaluate_permission(source, permission, use=use, provenance=provenance)

    def check_permission(self, source_id: str, *, use: str, provenance: str) -> PermissionDecision:
        with closing(self.connect()) as conn:
            return self._decide(conn, source_id, use=use, provenance=provenance)

    # ------------------------------------------------------------------ indices

    def register_index(self, index_id: str, index_name: str, description: str = "") -> None:
        if not index_id.strip():
            raise BreadthValidationError("index_id must be non-empty")

        def op(conn: sqlite3.Connection) -> None:
            conn.execute(
                "INSERT OR IGNORE INTO breadth_indices (index_id, index_name, description) VALUES (?, ?, ?)",
                (index_id, index_name, description),
            )

        self._write(op)

    # ------------------------------------------------------------------ ingestion

    def _run_batch(
        self,
        *,
        data_kind: str,
        items: list[Any],
        process: Callable[[sqlite3.Connection, str, Any, dict[str, int]], None],
    ) -> IngestionResult:
        if not items:
            raise BreadthValidationError("ingestion batch is empty")
        source_ids = {i.source_id for i in items}
        provenances = {i.provenance for i in items}
        if len(source_ids) != 1 or len(provenances) != 1:
            raise BreadthValidationError("a batch must contain exactly one source_id and one provenance")
        source_id = next(iter(source_ids))
        provenance = next(iter(provenances))
        if provenance not in ALL_PROVENANCES:
            raise BreadthValidationError(f"Invalid provenance: {provenance!r}")

        decision = self.check_permission(source_id, use=USE_INGEST, provenance=provenance)
        if not decision.allowed:
            raise BreadthPermissionError(
                f"Ingestion refused for source {source_id!r} ({decision.permission_status}): {decision.reason}"
            )

        batch_id = f"bb_{uuid.uuid4().hex[:16]}"
        started = self._now_iso()

        def op(conn: sqlite3.Connection) -> dict[str, int]:
            conn.execute(
                "INSERT INTO breadth_ingestion_batches (batch_id, source_id, data_kind, provenance, status, started_at) "
                "VALUES (?, ?, ?, ?, 'RUNNING', ?)",
                (batch_id, source_id, data_kind, provenance, started),
            )
            counts = {"inserted": 0, "duplicates": 0, "revisions": 0}
            for item in items:
                process(conn, batch_id, item, counts)
            conn.execute(
                "UPDATE breadth_ingestion_batches SET status = ?, completed_at = ?, inserted = ?, "
                "duplicates = ?, revisions = ? WHERE batch_id = ?",
                (
                    BATCH_COMMITTED,
                    self._now_iso(),
                    counts["inserted"],
                    counts["duplicates"],
                    counts["revisions"],
                    batch_id,
                ),
            )
            return counts

        try:
            counts = self._write(op)
        except (BreadthValidationError, sqlite3.IntegrityError) as exc:
            detail = f"{type(exc).__name__}: {exc}"

            def record_failure(conn: sqlite3.Connection) -> None:
                conn.execute(
                    "INSERT INTO breadth_ingestion_batches (batch_id, source_id, data_kind, provenance, status, "
                    "started_at, completed_at, detail) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (batch_id, source_id, data_kind, provenance, BATCH_FAILED, started, self._now_iso(), detail),
                )
                self._insert_quality_event(conn, batch_id, source_id, None, QE_BATCH_FAILED, detail)

            self._write(record_failure)
            if isinstance(exc, sqlite3.IntegrityError):
                raise BreadthValidationError(f"integrity violation: {exc}") from exc
            raise
        return IngestionResult(batch_id, BATCH_COMMITTED, counts["inserted"], counts["duplicates"], counts["revisions"])

    def _insert_quality_event(
        self,
        conn: sqlite3.Connection,
        batch_id: str | None,
        source_id: str | None,
        instrument_id: str | None,
        event_type: str,
        detail: str,
    ) -> None:
        conn.execute(
            "INSERT INTO breadth_quality_events (event_id, batch_id, source_id, instrument_id, event_type, detail, "
            "occurred_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (f"bqe_{uuid.uuid4().hex[:16]}", batch_id, source_id, instrument_id, event_type, detail, self._now_iso()),
        )

    def record_quality_event(
        self, *, event_type: str, detail: str, source_id: str | None = None, instrument_id: str | None = None
    ) -> None:
        self._write(lambda conn: self._insert_quality_event(conn, None, source_id, instrument_id, event_type, detail))

    def ingest_memberships(self, memberships: Iterable[ConstituentMembership]) -> IngestionResult:
        """Insert membership tenures. `revision_id` on inputs is ignored; the store assigns revisions."""
        return self._run_batch(data_kind="MEMBERSHIP", items=list(memberships), process=self._process_membership)

    def _process_membership(
        self, conn: sqlite3.Connection, batch_id: str, m: ConstituentMembership, counts: dict[str, int]
    ) -> None:
        if m.quality_status not in ALL_QUALITY_STATUSES:
            raise BreadthValidationError(f"Invalid quality_status: {m.quality_status!r}")
        for label, value in (("membership_id", m.membership_id), ("constituent_id", m.constituent_id),
                             ("instrument_symbol", m.instrument_symbol)):
            if not str(value).strip():
                raise BreadthValidationError(f"{label} must be non-empty")
        if not conn.execute("SELECT 1 FROM breadth_indices WHERE index_id = ?", (m.index_id,)).fetchone():
            raise BreadthValidationError(f"Unknown index: {m.index_id!r}")
        eff_from = to_utc_iso(m.effective_from)
        eff_to = None if m.effective_to is None else to_utc_iso(m.effective_to)
        if eff_to is not None and eff_to <= eff_from:
            raise BreadthValidationError(f"{m.membership_id}: effective_to must be after effective_from")
        published = to_utc_iso(m.published_at)
        retrieved = to_utc_iso(m.retrieved_at)
        partition = _partition(m.provenance)

        existing = conn.execute(
            "SELECT * FROM breadth_constituents WHERE index_id = ? AND data_partition = ? AND membership_id = ? "
            "ORDER BY revision_id DESC",
            (m.index_id, partition, m.membership_id),
        ).fetchall()

        revision = 1
        if existing:
            latest = existing[0]
            if str(latest["constituent_id"]) != m.constituent_id:
                raise BreadthValidationError(f"{m.membership_id}: membership_id already belongs to another constituent")
            same = (
                str(latest["instrument_symbol"]) == m.instrument_symbol
                and latest["instrument_name"] == m.instrument_name
                and str(latest["effective_from"]) == eff_from
                and latest["effective_to"] == eff_to
                and str(latest["quality_status"]) == m.quality_status
                and str(latest["source_id"]) == m.source_id
                and str(latest["provenance"]) == m.provenance
            )
            if same:
                counts["duplicates"] += 1
                self._insert_quality_event(
                    conn, batch_id, m.source_id, m.constituent_id, QE_DUPLICATE_MEMBERSHIP, m.membership_id
                )
                return
            if published <= str(latest["published_at"]):
                raise BreadthValidationError(
                    f"{m.membership_id}: a revision must have published_at later than revision {latest['revision_id']}"
                )
            revision = int(latest["revision_id"]) + 1

        others = conn.execute(
            "SELECT membership_id, revision_id, effective_from, effective_to FROM breadth_constituents "
            "WHERE index_id = ? AND data_partition = ? AND constituent_id = ? AND membership_id != ?",
            (m.index_id, partition, m.constituent_id, m.membership_id),
        ).fetchall()
        latest_other: dict[str, sqlite3.Row] = {}
        for r in others:
            key = str(r["membership_id"])
            if key not in latest_other or int(r["revision_id"]) > int(latest_other[key]["revision_id"]):
                latest_other[key] = r
        for key, r in latest_other.items():
            if _intervals_overlap(eff_from, eff_to, str(r["effective_from"]), r["effective_to"]):
                raise BreadthValidationError(
                    f"{m.membership_id}: overlaps membership {key} for {m.constituent_id} in {m.index_id}"
                )

        conn.execute(
            """
            INSERT INTO breadth_constituents (
                index_id, membership_id, constituent_id, instrument_symbol, instrument_name,
                effective_from, effective_to, source_id, provenance, data_partition,
                revision_id, published_at, retrieved_at, quality_status, batch_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                m.index_id, m.membership_id, m.constituent_id, m.instrument_symbol, m.instrument_name,
                eff_from, eff_to, m.source_id, m.provenance, partition,
                revision, published, retrieved, m.quality_status, batch_id,
            ),
        )
        counts["inserted" if revision == 1 else "revisions"] += 1

    def ingest_prices(self, observations: Iterable[PriceObservation]) -> IngestionResult:
        """Insert price observations. `revision_id` on inputs is ignored; the store assigns revisions."""
        return self._run_batch(data_kind="PRICE", items=list(observations), process=self._process_price)

    def _process_price(
        self, conn: sqlite3.Connection, batch_id: str, p: PriceObservation, counts: dict[str, int]
    ) -> None:
        if p.instrument_kind not in ALL_INSTRUMENT_KINDS:
            raise BreadthValidationError(f"Invalid instrument_kind: {p.instrument_kind!r}")
        if p.quality_status not in ALL_QUALITY_STATUSES:
            raise BreadthValidationError(f"Invalid quality_status: {p.quality_status!r}")
        if not p.instrument_id.strip() or not p.timeframe.strip():
            raise BreadthValidationError("instrument_id and timeframe must be non-empty")
        close = _dec(p.close, "close")
        if close <= 0:
            raise BreadthValidationError(f"{p.instrument_id}@{p.observation_timestamp}: close must be positive")
        opn = None if p.open is None else _dec(p.open, "open")
        high = None if p.high is None else _dec(p.high, "high")
        low = None if p.low is None else _dec(p.low, "low")
        if high is not None and low is not None:
            body = [v for v in (opn, close) if v is not None]
            if low > high or high < max(body) or low > min(body) or low <= 0:
                raise BreadthValidationError(f"{p.instrument_id}@{p.observation_timestamp}: inconsistent OHLC")
        if p.volume is not None and int(p.volume) < 0:
            raise BreadthValidationError(f"{p.instrument_id}@{p.observation_timestamp}: negative volume")
        obs_ts = to_utc_iso(p.observation_timestamp)
        retrieved = to_utc_iso(p.retrieved_at)
        published = to_utc_iso(p.published_at)
        if obs_ts > retrieved:
            raise BreadthValidationError(
                f"{p.instrument_id}@{obs_ts}: observation is timestamped after its retrieval (future timestamp)"
            )
        partition = _partition(p.provenance)

        existing = conn.execute(
            "SELECT * FROM breadth_price_observations WHERE instrument_id = ? AND timeframe = ? "
            "AND observation_timestamp = ? AND data_partition = ? ORDER BY revision_id DESC",
            (p.instrument_id, p.timeframe, obs_ts, partition),
        ).fetchall()
        revision = 1
        if existing:
            latest = existing[0]
            same = (
                Decimal(str(latest["close"])) == close
                and latest["open"] == _opt_str(opn)
                and latest["high"] == _opt_str(high)
                and latest["low"] == _opt_str(low)
                and latest["volume"] == (None if p.volume is None else int(p.volume))
                and str(latest["quality_status"]) == p.quality_status
                and str(latest["instrument_kind"]) == p.instrument_kind
            )
            if same:
                counts["duplicates"] += 1
                self._insert_quality_event(conn, batch_id, p.source_id, p.instrument_id, QE_DUPLICATE_PRICE, obs_ts)
                return
            if published <= str(latest["published_at"]):
                raise BreadthValidationError(
                    f"{p.instrument_id}@{obs_ts}: a revision must have published_at later than revision "
                    f"{latest['revision_id']}"
                )
            revision = int(latest["revision_id"]) + 1

        conn.execute(
            """
            INSERT INTO breadth_price_observations (
                instrument_id, instrument_kind, timeframe, observation_timestamp, open, high, low, close,
                volume, source_id, provenance, data_partition, revision_id, published_at, retrieved_at,
                quality_status, batch_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                p.instrument_id, p.instrument_kind, p.timeframe, obs_ts, _opt_str(opn), _opt_str(high),
                _opt_str(low), str(close), None if p.volume is None else int(p.volume), p.source_id,
                p.provenance, partition, revision, published, retrieved, p.quality_status, batch_id,
            ),
        )
        counts["inserted" if revision == 1 else "revisions"] += 1

    def ingest_weights(self, weights: Iterable[ConstituentWeight]) -> IngestionResult:
        return self._run_batch(data_kind="WEIGHT", items=list(weights), process=self._process_weight)

    def _process_weight(
        self, conn: sqlite3.Connection, batch_id: str, w: ConstituentWeight, counts: dict[str, int]
    ) -> None:
        weight = _dec(w.weight_pct, "weight_pct")
        if weight <= 0 or weight > 100:
            raise BreadthValidationError(f"{w.constituent_id}: weight_pct must be in (0, 100]")
        if not conn.execute("SELECT 1 FROM breadth_indices WHERE index_id = ?", (w.index_id,)).fetchone():
            raise BreadthValidationError(f"Unknown index: {w.index_id!r}")
        eff = to_utc_iso(w.effective_at)
        partition = _partition(w.provenance)
        existing = conn.execute(
            "SELECT * FROM breadth_constituent_weights WHERE index_id = ? AND constituent_id = ? "
            "AND effective_at = ? AND data_partition = ?",
            (w.index_id, w.constituent_id, eff, partition),
        ).fetchone()
        if existing is not None:
            if Decimal(str(existing["weight_pct"])) == weight:
                counts["duplicates"] += 1
                self._insert_quality_event(conn, batch_id, w.source_id, w.constituent_id, QE_DUPLICATE_WEIGHT, eff)
                return
            raise BreadthValidationError(f"{w.constituent_id}@{eff}: conflicting weight; weight revisions unsupported")
        conn.execute(
            """
            INSERT INTO breadth_constituent_weights (
                index_id, constituent_id, weight_pct, effective_at, source_id, provenance,
                data_partition, retrieved_at, batch_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (w.index_id, w.constituent_id, str(weight), eff, w.source_id, w.provenance, partition,
             to_utc_iso(w.retrieved_at), batch_id),
        )
        counts["inserted"] += 1

    # ------------------------------------------------------------------ read queries

    def _authorised(
        self, conn: sqlite3.Connection, cache: dict[tuple[str, str], bool], source_id: str, provenance: str
    ) -> bool:
        key = (source_id, provenance)
        if key not in cache:
            cache[key] = self._decide(conn, source_id, use=_research_use(provenance), provenance=provenance).allowed
        return cache[key]

    def membership_as_of(
        self,
        index_id: str,
        as_of: datetime | str,
        *,
        data_mode: str,
        known_as_of: datetime | str | None = None,
    ) -> MembershipQueryResult:
        """Members whose tenure covers `as_of` (from <= as_of < to), using revisions known by `known_as_of`."""
        partition = _mode_partition(data_mode)
        cutoff = to_utc_iso(as_of)
        known = cutoff if known_as_of is None else to_utc_iso(known_as_of)
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM breadth_constituents WHERE index_id = ? AND data_partition = ? "
                "ORDER BY membership_id, revision_id",
                (index_id, partition),
            ).fetchall()
            grouped: dict[str, list[sqlite3.Row]] = defaultdict(list)
            for r in rows:
                grouped[str(r["membership_id"])].append(r)
            cache: dict[tuple[str, str], bool] = {}
            members: list[ConstituentMembership] = []
            unauthorised = 0
            for revisions in grouped.values():
                r = _visible_revision(revisions, known)
                if r is None:
                    continue
                if not (str(r["effective_from"]) <= cutoff and (r["effective_to"] is None or cutoff < str(r["effective_to"]))):
                    continue
                if not self._authorised(conn, cache, str(r["source_id"]), str(r["provenance"])):
                    unauthorised += 1
                    continue
                members.append(
                    ConstituentMembership(
                        index_id=str(r["index_id"]),
                        membership_id=str(r["membership_id"]),
                        constituent_id=str(r["constituent_id"]),
                        instrument_symbol=str(r["instrument_symbol"]),
                        instrument_name=r["instrument_name"],
                        effective_from=str(r["effective_from"]),
                        effective_to=r["effective_to"],
                        source_id=str(r["source_id"]),
                        provenance=str(r["provenance"]),
                        retrieved_at=str(r["retrieved_at"]),
                        published_at=str(r["published_at"]),
                        revision_id=int(r["revision_id"]),
                        quality_status=str(r["quality_status"]),
                    )
                )
        members.sort(key=lambda m: m.constituent_id)
        return MembershipQueryResult(tuple(members), unauthorised)

    def price_history(
        self,
        instrument_ids: Iterable[str],
        *,
        timeframe: str,
        as_of: datetime | str,
        data_mode: str,
        known_as_of: datetime | str | None = None,
    ) -> PriceQueryResult:
        """Observations at or before `as_of`; corrections only if published by `known_as_of`."""
        partition = _mode_partition(data_mode)
        ids = sorted(set(instrument_ids))
        cutoff = to_utc_iso(as_of)
        known = cutoff if known_as_of is None else to_utc_iso(known_as_of)
        series: dict[str, tuple[PriceObservation, ...]] = {i: () for i in ids}
        if not ids:
            return PriceQueryResult(series, 0, 0)
        placeholders = ",".join("?" for _ in ids)
        with closing(self.connect()) as conn:
            future = conn.execute(
                f"SELECT COUNT(DISTINCT instrument_id || '|' || observation_timestamp) FROM breadth_price_observations "
                f"WHERE data_partition = ? AND timeframe = ? AND instrument_id IN ({placeholders}) "
                f"AND observation_timestamp > ?",
                (partition, timeframe, *ids, cutoff),
            ).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM breadth_price_observations WHERE data_partition = ? AND timeframe = ? "
                f"AND instrument_id IN ({placeholders}) AND observation_timestamp <= ? "
                f"ORDER BY instrument_id, observation_timestamp, revision_id",
                (partition, timeframe, *ids, cutoff),
            ).fetchall()
            grouped: dict[tuple[str, str], list[sqlite3.Row]] = defaultdict(list)
            for r in rows:
                grouped[(str(r["instrument_id"]), str(r["observation_timestamp"]))].append(r)
            cache: dict[tuple[str, str], bool] = {}
            unauthorised = 0
            out: dict[str, list[PriceObservation]] = defaultdict(list)
            for (instrument_id, _ts), revisions in grouped.items():
                r = _visible_revision(revisions, known)
                if r is None:
                    continue
                if not self._authorised(conn, cache, str(r["source_id"]), str(r["provenance"])):
                    unauthorised += 1
                    continue
                out[instrument_id].append(self._price_from_row(r))
        for instrument_id, obs in out.items():
            series[instrument_id] = tuple(sorted(obs, key=lambda o: o.observation_timestamp))
        return PriceQueryResult(series, int(future), unauthorised)

    @staticmethod
    def _price_from_row(r: sqlite3.Row) -> PriceObservation:
        def opt(v: Any) -> Decimal | None:
            return None if v is None else Decimal(str(v))

        return PriceObservation(
            instrument_id=str(r["instrument_id"]),
            instrument_kind=str(r["instrument_kind"]),
            timeframe=str(r["timeframe"]),
            observation_timestamp=str(r["observation_timestamp"]),
            close=Decimal(str(r["close"])),
            source_id=str(r["source_id"]),
            provenance=str(r["provenance"]),
            retrieved_at=str(r["retrieved_at"]),
            published_at=str(r["published_at"]),
            open=opt(r["open"]),
            high=opt(r["high"]),
            low=opt(r["low"]),
            volume=None if r["volume"] is None else int(r["volume"]),
            revision_id=int(r["revision_id"]),
            quality_status=str(r["quality_status"]),
        )

    def historical_constituent_ids(self, index_id: str, *, data_mode: str) -> list[str]:
        """Every constituent ever recorded for the index (current and former), for survivorship-free timelines."""
        partition = _mode_partition(data_mode)
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT DISTINCT constituent_id FROM breadth_constituents WHERE index_id = ? AND data_partition = ? "
                "ORDER BY constituent_id",
                (index_id, partition),
            ).fetchall()
        return [str(r[0]) for r in rows]

    def observation_timestamps(
        self, instrument_ids: Iterable[str], *, timeframe: str, as_of: datetime | str, data_mode: str
    ) -> list[str]:
        partition = _mode_partition(data_mode)
        ids = sorted(set(instrument_ids))
        if not ids:
            return []
        placeholders = ",".join("?" for _ in ids)
        with closing(self.connect()) as conn:
            rows = conn.execute(
                f"SELECT DISTINCT observation_timestamp FROM breadth_price_observations WHERE data_partition = ? "
                f"AND timeframe = ? AND instrument_id IN ({placeholders}) AND observation_timestamp <= ? "
                f"ORDER BY observation_timestamp",
                (partition, timeframe, *ids, to_utc_iso(as_of)),
            ).fetchall()
        return [str(r[0]) for r in rows]

    def weights_as_of(self, index_id: str, as_of: datetime | str, *, data_mode: str) -> dict[str, ConstituentWeight]:
        """Latest authorised weight per constituent effective at or before `as_of`."""
        partition = _mode_partition(data_mode)
        cutoff = to_utc_iso(as_of)
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM breadth_constituent_weights WHERE index_id = ? AND data_partition = ? "
                "AND effective_at <= ? ORDER BY constituent_id, effective_at",
                (index_id, partition, cutoff),
            ).fetchall()
            cache: dict[tuple[str, str], bool] = {}
            out: dict[str, ConstituentWeight] = {}
            for r in rows:
                if not self._authorised(conn, cache, str(r["source_id"]), str(r["provenance"])):
                    continue
                out[str(r["constituent_id"])] = ConstituentWeight(
                    index_id=str(r["index_id"]),
                    constituent_id=str(r["constituent_id"]),
                    weight_pct=Decimal(str(r["weight_pct"])),
                    effective_at=str(r["effective_at"]),
                    source_id=str(r["source_id"]),
                    provenance=str(r["provenance"]),
                    retrieved_at=str(r["retrieved_at"]),
                )
        return out

    def count_quality_events(self, *, event_type: str | None = None, instrument_ids: Iterable[str] | None = None) -> int:
        q = "SELECT COUNT(*) FROM breadth_quality_events WHERE 1 = 1"
        params: list[Any] = []
        if event_type is not None:
            q += " AND event_type = ?"
            params.append(event_type)
        if instrument_ids is not None:
            ids = sorted(set(instrument_ids))
            if not ids:
                return 0
            q += f" AND instrument_id IN ({','.join('?' for _ in ids)})"
            params.extend(ids)
        with closing(self.connect()) as conn:
            return int(conn.execute(q, params).fetchone()[0])

    def list_batches(self) -> list[dict[str, Any]]:
        with closing(self.connect()) as conn:
            rows = conn.execute("SELECT * FROM breadth_ingestion_batches ORDER BY started_at, batch_id").fetchall()
        return [dict(r) for r in rows]

    def table_count(self, table: str) -> int:
        allowed = {
            "breadth_sources", "breadth_permissions", "breadth_indices", "breadth_constituents",
            "breadth_price_observations", "breadth_constituent_weights", "breadth_quality_events",
            "breadth_ingestion_batches",
        }
        if table not in allowed:
            raise BreadthValidationError(f"Unknown table: {table!r}")
        with closing(self.connect()) as conn:
            return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
