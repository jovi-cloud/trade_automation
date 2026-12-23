"""Independent SQLite WAL persistence for QORVEX M2.1 macroeconomic research data."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import sqlite3
import time
import uuid

from src.macro_data.models import (
    ALL_FREQUENCIES,
    MacroDataError,
    MacroIndicator,
    MacroObservation,
    MacroSource,
)

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS macro_sources (
        source_id TEXT PRIMARY KEY,
        organisation TEXT NOT NULL,
        name TEXT NOT NULL,
        access_method TEXT NOT NULL,
        endpoint_url TEXT NOT NULL,
        licensing_status TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS macro_indicators (
        indicator_id TEXT PRIMARY KEY,
        source_id TEXT NOT NULL,
        name TEXT NOT NULL,
        country TEXT NOT NULL,
        unit TEXT NOT NULL,
        frequency TEXT NOT NULL,
        currency TEXT,
        expected_lag_days INTEGER NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS macro_observations (
        observation_id TEXT PRIMARY KEY,
        source_id TEXT NOT NULL,
        indicator_id TEXT NOT NULL,
        observation_period TEXT NOT NULL,
        publication_timestamp TEXT NOT NULL,
        retrieval_timestamp TEXT NOT NULL,
        revision_timestamp TEXT,
        value TEXT NOT NULL,
        unit TEXT NOT NULL,
        frequency TEXT NOT NULL,
        currency TEXT,
        source_url TEXT NOT NULL,
        revision_id INTEGER NOT NULL,
        quality_status TEXT NOT NULL,
        batch_id TEXT NOT NULL,
        checksum_sha256 TEXT NOT NULL,
        is_latest_revision INTEGER NOT NULL DEFAULT 1,
        UNIQUE(indicator_id, observation_period, revision_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS macro_ingestion_batches (
        batch_id TEXT PRIMARY KEY,
        source_id TEXT NOT NULL,
        indicator_id TEXT NOT NULL,
        started_at TEXT NOT NULL,
        completed_at TEXT,
        status TEXT NOT NULL,
        inserted_count INTEGER NOT NULL DEFAULT 0,
        duplicate_count INTEGER NOT NULL DEFAULT 0,
        revision_count INTEGER NOT NULL DEFAULT 0,
        error_detail TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS macro_revision_history (
        history_id TEXT PRIMARY KEY,
        indicator_id TEXT NOT NULL,
        observation_period TEXT NOT NULL,
        old_revision_id INTEGER NOT NULL,
        new_revision_id INTEGER NOT NULL,
        old_value TEXT NOT NULL,
        new_value TEXT NOT NULL,
        revision_timestamp TEXT,
        batch_id TEXT NOT NULL,
        recorded_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS macro_quality_events (
        event_id TEXT PRIMARY KEY,
        source_id TEXT NOT NULL,
        indicator_id TEXT,
        event_type TEXT NOT NULL,
        detail TEXT NOT NULL,
        occurred_at TEXT NOT NULL
    )
    """,
)


class MacroDataStore:
    """Independent SQLite WAL store for macroeconomic research data."""

    def __init__(
        self,
        db_path: Path,
        *,
        wal_max_retries: int = 10,
        wal_retry_delay_seconds: float = 0.05,
    ) -> None:
        self._db_path = Path(db_path)
        self._wal_max_retries = max(1, int(wal_max_retries))
        self._wal_retry_delay_seconds = max(0.0, float(wal_retry_delay_seconds))
        self._init_db()

    @property
    def db_path(self) -> Path:
        return self._db_path

    def connect(self) -> sqlite3.Connection:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        for attempt in range(self._wal_max_retries):
            try:
                with closing(self.connect()) as conn, conn:
                    mode_row = conn.execute("PRAGMA journal_mode").fetchone()
                    if not mode_row or str(mode_row[0]).lower() != "wal":
                        res = conn.execute("PRAGMA journal_mode=WAL").fetchone()
                        if not res or str(res[0]).lower() != "wal":
                            raise MacroDataError(f"failed_to_enable_wal_mode:{res}")
                    for stmt in _SCHEMA:
                        conn.execute(stmt)
                return
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc).lower() or attempt == self._wal_max_retries - 1:
                    raise MacroDataError(f"macro_wal_init_failed:{exc}") from exc
                if self._wal_retry_delay_seconds > 0:
                    time.sleep(self._wal_retry_delay_seconds)

    def register_source(
        self,
        *,
        source_id: str,
        organisation: str,
        name: str,
        access_method: str,
        endpoint_url: str,
        licensing_status: str,
    ) -> MacroSource:
        now_iso = datetime.now(timezone.utc).isoformat()
        with closing(self.connect()) as conn, conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO macro_sources (
                    source_id, organisation, name, access_method, endpoint_url, licensing_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (source_id, organisation, name, access_method, endpoint_url, licensing_status, now_iso),
            )
        return self.get_source(source_id)  # type: ignore[return-value]

    def get_source(self, source_id: str) -> MacroSource | None:
        with closing(self.connect()) as conn:
            r = conn.execute("SELECT * FROM macro_sources WHERE source_id = ?", (source_id,)).fetchone()
        if r is None:
            return None
        return MacroSource(
            source_id=str(r["source_id"]),
            organisation=str(r["organisation"]),
            name=str(r["name"]),
            access_method=str(r["access_method"]),
            endpoint_url=str(r["endpoint_url"]),
            licensing_status=str(r["licensing_status"]),
            created_at=str(r["created_at"]),
        )

    def register_indicator(
        self,
        *,
        indicator_id: str,
        source_id: str,
        name: str,
        country: str,
        unit: str,
        frequency: str,
        currency: str | None = None,
        expected_lag_days: int = 30,
    ) -> MacroIndicator:
        if frequency not in ALL_FREQUENCIES:
            raise MacroDataError(f"unsupported_frequency:{frequency}")
        if self.get_source(source_id) is None:
            raise MacroDataError(f"unknown_macro_source:{source_id}")
        now_iso = datetime.now(timezone.utc).isoformat()
        with closing(self.connect()) as conn, conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO macro_indicators (
                    indicator_id, source_id, name, country, unit, frequency, currency, expected_lag_days, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    indicator_id,
                    source_id,
                    name,
                    country,
                    unit,
                    frequency,
                    currency,
                    int(expected_lag_days),
                    now_iso,
                ),
            )
        return self.get_indicator(indicator_id)  # type: ignore[return-value]

    def get_indicator(self, indicator_id: str) -> MacroIndicator | None:
        with closing(self.connect()) as conn:
            r = conn.execute(
                "SELECT * FROM macro_indicators WHERE indicator_id = ?",
                (indicator_id,),
            ).fetchone()
        if r is None:
            return None
        return MacroIndicator(
            indicator_id=str(r["indicator_id"]),
            source_id=str(r["source_id"]),
            name=str(r["name"]),
            country=str(r["country"]),
            unit=str(r["unit"]),
            frequency=str(r["frequency"]),
            currency=r["currency"],
            expected_lag_days=int(r["expected_lag_days"]),
            created_at=str(r["created_at"]),
        )

    def list_indicators(self) -> list[MacroIndicator]:
        with closing(self.connect()) as conn:
            rows = conn.execute("SELECT * FROM macro_indicators ORDER BY indicator_id ASC").fetchall()
        return [
            MacroIndicator(
                indicator_id=str(r["indicator_id"]),
                source_id=str(r["source_id"]),
                name=str(r["name"]),
                country=str(r["country"]),
                unit=str(r["unit"]),
                frequency=str(r["frequency"]),
                currency=r["currency"],
                expected_lag_days=int(r["expected_lag_days"]),
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]

    def record_quality_event(
        self, *, source_id: str, indicator_id: str | None, event_type: str, detail: str
    ) -> None:
        with closing(self.connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO macro_quality_events (event_id, source_id, indicator_id, event_type, detail, occurred_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    f"mqe-{uuid.uuid4().hex[:12]}",
                    source_id,
                    indicator_id,
                    event_type,
                    detail,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def list_observations(
        self, indicator_id: str, *, latest_only: bool = True
    ) -> list[MacroObservation]:
        q = "SELECT * FROM macro_observations WHERE indicator_id = ?"
        if latest_only:
            q += " AND is_latest_revision = 1"
        q += " ORDER BY observation_period ASC, revision_id ASC"
        with closing(self.connect()) as conn:
            rows = conn.execute(q, (indicator_id,)).fetchall()
        return [self._row_to_obs(r) for r in rows]

    @staticmethod
    def _row_to_obs(r: sqlite3.Row) -> MacroObservation:
        return MacroObservation(
            observation_id=str(r["observation_id"]),
            source_id=str(r["source_id"]),
            indicator_id=str(r["indicator_id"]),
            observation_period=str(r["observation_period"]),
            publication_timestamp=str(r["publication_timestamp"]),
            retrieval_timestamp=str(r["retrieval_timestamp"]),
            revision_timestamp=r["revision_timestamp"],
            value=Decimal(str(r["value"])),
            unit=str(r["unit"]),
            frequency=str(r["frequency"]),
            currency=r["currency"],
            source_url=str(r["source_url"]),
            revision_id=int(r["revision_id"]),
            quality_status=str(r["quality_status"]),
            batch_id=str(r["batch_id"]),
            is_latest_revision=bool(int(r["is_latest_revision"])),
        )
