"""Independent SQLite WAL store for QORVEX M2.2 Sector Intelligence."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import sqlite3
import time
import uuid
from typing import Iterable

from .models import (
    ALL_OBSERVATION_MODES,
    ALL_PERMISSION_STATUSES,
    ALL_QUALITY_STATUSES,
    SectorCandle,
    SectorDefinition,
    SectorIntelligenceError,
    SectorSourcePermission,
    SectorValidationError,
)
from .registry import DEFAULT_NSE_SECTORS, DEFAULT_SECTOR_SOURCE_PERMISSIONS


_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS sector_registry (
        sector_id TEXT PRIMARY KEY,
        nse_symbol TEXT NOT NULL,
        display_name TEXT NOT NULL,
        sector_group TEXT NOT NULL,
        is_benchmark INTEGER NOT NULL DEFAULT 0,
        effective_from TEXT NOT NULL,
        effective_to TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sector_source_permissions (
        source_id TEXT PRIMARY KEY,
        source_name TEXT NOT NULL,
        access_method TEXT NOT NULL,
        permission_status TEXT NOT NULL,
        historical_coverage TEXT NOT NULL,
        update_frequency TEXT NOT NULL,
        notes TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sector_candles (
        candle_id TEXT PRIMARY KEY,
        sector_id TEXT NOT NULL,
        timeframe TEXT NOT NULL,
        timestamp TEXT NOT NULL,
        open TEXT NOT NULL,
        high TEXT NOT NULL,
        low TEXT NOT NULL,
        close TEXT NOT NULL,
        volume TEXT,
        source_id TEXT NOT NULL,
        observation_mode TEXT NOT NULL,
        quality_status TEXT NOT NULL,
        ingested_at TEXT NOT NULL,
        UNIQUE(sector_id, timeframe, timestamp, observation_mode)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sector_quality_events (
        event_id TEXT PRIMARY KEY,
        sector_id TEXT NOT NULL,
        timeframe TEXT,
        event_type TEXT NOT NULL,
        detail TEXT NOT NULL,
        occurred_at TEXT NOT NULL
    )
    """,
)


def _normalize_iso(ts: str) -> str:
    dt = datetime.fromisoformat(str(ts).strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


class SectorIntelligenceStore:
    """Independent SQLite WAL persistence for sector research data."""

    def __init__(
        self,
        db_path: Path,
        *,
        wal_max_retries: int = 10,
        wal_retry_delay_seconds: float = 0.05,
        seed_defaults: bool = True,
    ) -> None:
        self._db_path = Path(db_path)
        self._wal_max_retries = max(1, int(wal_max_retries))
        self._wal_retry_delay_seconds = max(0.0, float(wal_retry_delay_seconds))
        self._init_db()
        if seed_defaults:
            self.seed_default_registry()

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
                            raise SectorIntelligenceError(f"failed_to_enable_wal:{res}")
                    for stmt in _SCHEMA:
                        conn.execute(stmt)
                return
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc).lower() or attempt == self._wal_max_retries - 1:
                    raise SectorIntelligenceError(f"sector_wal_init_failed:{exc}") from exc
                if self._wal_retry_delay_seconds > 0:
                    time.sleep(self._wal_retry_delay_seconds)

    def seed_default_registry(self) -> None:
        for sector in DEFAULT_NSE_SECTORS:
            self.register_sector(sector)
        for perm in DEFAULT_SECTOR_SOURCE_PERMISSIONS:
            self.register_source_permission(perm)

    def register_sector(self, sector: SectorDefinition) -> None:
        with closing(self.connect()) as conn, conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO sector_registry (
                    sector_id, nse_symbol, display_name, sector_group,
                    is_benchmark, effective_from, effective_to
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sector.sector_id,
                    sector.nse_symbol,
                    sector.display_name,
                    sector.sector_group,
                    1 if sector.is_benchmark else 0,
                    sector.effective_from,
                    sector.effective_to,
                ),
            )

    def register_source_permission(self, perm: SectorSourcePermission) -> None:
        if perm.permission_status not in ALL_PERMISSION_STATUSES:
            raise SectorValidationError(f"Invalid permission_status: {perm.permission_status!r}")
        with closing(self.connect()) as conn, conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO sector_source_permissions (
                    source_id, source_name, access_method, permission_status,
                    historical_coverage, update_frequency, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    perm.source_id,
                    perm.source_name,
                    perm.access_method,
                    perm.permission_status,
                    perm.historical_coverage,
                    perm.update_frequency,
                    perm.notes,
                ),
            )

    def list_sectors(self, *, include_benchmark: bool = True) -> list[SectorDefinition]:
        q = "SELECT * FROM sector_registry"
        if not include_benchmark:
            q += " WHERE is_benchmark = 0"
        q += " ORDER BY is_benchmark DESC, sector_id ASC"
        with closing(self.connect()) as conn:
            rows = conn.execute(q).fetchall()
        return [
            SectorDefinition(
                sector_id=str(r["sector_id"]),
                nse_symbol=str(r["nse_symbol"]),
                display_name=str(r["display_name"]),
                sector_group=str(r["sector_group"]),
                is_benchmark=bool(int(r["is_benchmark"])),
                effective_from=str(r["effective_from"]),
                effective_to=r["effective_to"],
            )
            for r in rows
        ]

    def list_source_permissions(self) -> list[SectorSourcePermission]:
        with closing(self.connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM sector_source_permissions ORDER BY source_id ASC"
            ).fetchall()
        return [
            SectorSourcePermission(
                source_id=str(r["source_id"]),
                source_name=str(r["source_name"]),
                access_method=str(r["access_method"]),
                permission_status=str(r["permission_status"]),
                historical_coverage=str(r["historical_coverage"]),
                update_frequency=str(r["update_frequency"]),
                notes=str(r["notes"]),
            )
            for r in rows
        ]

    def ingest_candles(self, candles: Iterable[SectorCandle]) -> dict[str, int]:
        """Validate and persist sector candles atomically with duplicate detection."""
        items = list(candles)
        if not items:
            return {"inserted": 0, "duplicates": 0}

        registered_sectors = {s.sector_id for s in self.list_sectors(include_benchmark=True)}
        now_iso = datetime.now(timezone.utc).isoformat()
        inserted = 0
        duplicates = 0

        with closing(self.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            for c in items:
                if c.sector_id not in registered_sectors:
                    raise SectorValidationError(f"Unregistered sector_id: {c.sector_id!r}")
                if c.observation_mode not in ALL_OBSERVATION_MODES:
                    raise SectorValidationError(f"Invalid observation_mode: {c.observation_mode!r}")
                if c.quality_status not in ALL_QUALITY_STATUSES:
                    raise SectorValidationError(f"Invalid quality_status: {c.quality_status!r}")
                if c.high < max(c.open, c.close) or c.low > min(c.open, c.close) or c.low > c.high:
                    raise SectorValidationError(f"Invalid OHLC bounds for {c.sector_id} at {c.timestamp}")
                norm_ts = _normalize_iso(c.timestamp)

                existing = conn.execute(
                    """
                    SELECT candle_id FROM sector_candles
                    WHERE sector_id = ? AND timeframe = ? AND timestamp = ? AND observation_mode = ?
                    """,
                    (c.sector_id, c.timeframe, norm_ts, c.observation_mode),
                ).fetchone()
                if existing is not None:
                    duplicates += 1
                    continue

                conn.execute(
                    """
                    INSERT INTO sector_candles (
                        candle_id, sector_id, timeframe, timestamp,
                        open, high, low, close, volume, source_id,
                        observation_mode, quality_status, ingested_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"sc_{uuid.uuid4().hex[:16]}",
                        c.sector_id,
                        c.timeframe,
                        norm_ts,
                        str(c.open),
                        str(c.high),
                        str(c.low),
                        str(c.close),
                        str(c.volume) if c.volume is not None else None,
                        c.source_id,
                        c.observation_mode,
                        c.quality_status,
                        now_iso,
                    ),
                )
                inserted += 1
        return {"inserted": inserted, "duplicates": duplicates}

    def list_candles(
        self,
        sector_id: str,
        *,
        timeframe: str = "1d",
        observation_mode: str | None = None,
        as_of: datetime | str | None = None,
    ) -> list[SectorCandle]:
        """Return chronologically ordered candles, optionally filtered by mode and as_of."""
        q = "SELECT * FROM sector_candles WHERE sector_id = ? AND timeframe = ?"
        params: list[object] = [sector_id, timeframe]
        if observation_mode is not None:
            q += " AND observation_mode = ?"
            params.append(observation_mode)
        q += " ORDER BY timestamp ASC"

        with closing(self.connect()) as conn:
            rows = conn.execute(q, params).fetchall()

        cutoff: datetime | None = None
        if as_of is not None:
            cutoff = (
                as_of
                if isinstance(as_of, datetime)
                else datetime.fromisoformat(str(as_of).strip().replace("Z", "+00:00"))
            )
            if cutoff.tzinfo is None:
                cutoff = cutoff.replace(tzinfo=timezone.utc)

        results: list[SectorCandle] = []
        for r in rows:
            ts_str = str(r["timestamp"])
            if cutoff is not None:
                dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                if dt > cutoff:
                    continue
            results.append(
                SectorCandle(
                    sector_id=str(r["sector_id"]),
                    timeframe=str(r["timeframe"]),
                    timestamp=ts_str,
                    open=Decimal(str(r["open"])),
                    high=Decimal(str(r["high"])),
                    low=Decimal(str(r["low"])),
                    close=Decimal(str(r["close"])),
                    volume=Decimal(str(r["volume"])) if r["volume"] is not None else None,
                    source_id=str(r["source_id"]),
                    observation_mode=str(r["observation_mode"]),
                    quality_status=str(r["quality_status"]),
                )
            )
        return results

    def record_quality_event(
        self, *, sector_id: str, timeframe: str | None, event_type: str, detail: str
    ) -> None:
        with closing(self.connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO sector_quality_events (
                    event_id, sector_id, timeframe, event_type, detail, occurred_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    f"sqe_{uuid.uuid4().hex[:16]}",
                    sector_id,
                    timeframe,
                    event_type,
                    detail,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
