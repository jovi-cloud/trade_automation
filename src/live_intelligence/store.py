"""Append-only persistence of live forecasts, events, event forecasts and outcomes.

Every table rejects UPDATE and DELETE (triggers). Records are keyed deterministically, so re-running
the analysis over the same bars inserts nothing new (INSERT OR IGNORE). Outcomes are separate rows
written once the horizon completes (or is known to be incomplete); the forecast rows are never
altered. Writers use short BEGIN IMMEDIATE transactions; readers open the file read-only.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

STORE_SCHEMA = "live_intelligence.store.v1"
TRANSIENT_STORE_PATH = ":memory:"
TABLES = ("forecast_records", "forecast_outcomes", "event_records", "event_forecasts", "event_outcomes")

_DDL = """
CREATE TABLE IF NOT EXISTS store_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forecast_records (
    forecast_id TEXT PRIMARY KEY, recorded_at TEXT NOT NULL, source TEXT NOT NULL, bar_ts TEXT NOT NULL,
    session_day TEXT NOT NULL, slot INTEGER NOT NULL, window TEXT NOT NULL, horizon_bars INTEGER NOT NULL,
    close REAL NOT NULL, atr REAL NOT NULL, regime_level TEXT, regime_trend TEXT, vol_tercile TEXT,
    log_forecast REAL NOT NULL, range_points REAL NOT NULL, q10_points REAL, q90_points REAL, q25_points REAL,
    q75_points REAL, abs_move_points REAL, analogue_n INTEGER, interval_cell TEXT, evidence_json TEXT,
    method_version TEXT NOT NULL, pack_hash TEXT NOT NULL, evidence_run TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forecast_outcomes (
    forecast_id TEXT PRIMARY KEY REFERENCES forecast_records(forecast_id), recorded_at TEXT NOT NULL,
    status TEXT NOT NULL, realised_range_points REAL, realised_log REAL, error_log REAL, inside_80 INTEGER,
    inside_50 INTEGER, abs_move_points REAL);
CREATE TABLE IF NOT EXISTS event_records (
    event_id TEXT PRIMARY KEY, recorded_at TEXT NOT NULL, source TEXT NOT NULL, event_ts TEXT NOT NULL,
    session_day TEXT NOT NULL, slot INTEGER NOT NULL, family TEXT NOT NULL, kind TEXT NOT NULL,
    level_name TEXT NOT NULL, level_price REAL NOT NULL, orient INTEGER NOT NULL, price REAL NOT NULL,
    crossing_number INTEGER NOT NULL, confirmation TEXT NOT NULL, penetration_units REAL NOT NULL,
    unit_points REAL NOT NULL, prev_range_points REAL NOT NULL, conditions_json TEXT NOT NULL,
    input_fingerprint TEXT NOT NULL, detection_latency_s REAL NOT NULL, late_detection INTEGER NOT NULL,
    method_version TEXT NOT NULL, pack_hash TEXT NOT NULL, evidence_run TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS event_forecasts (
    event_id TEXT NOT NULL REFERENCES event_records(event_id), horizon_bars INTEGER NOT NULL,
    recorded_at TEXT NOT NULL, sample_size INTEGER NOT NULL, evidence_class TEXT NOT NULL,
    outcome_distribution_json TEXT NOT NULL, method_version TEXT NOT NULL, pack_hash TEXT NOT NULL,
    PRIMARY KEY (event_id, horizon_bars));
CREATE TABLE IF NOT EXISTS event_outcomes (
    event_id TEXT NOT NULL REFERENCES event_records(event_id), horizon_bars INTEGER NOT NULL,
    recorded_at TEXT NOT NULL, status TEXT NOT NULL, outcome_class TEXT, measures_json TEXT NOT NULL,
    evaluation_json TEXT NOT NULL, PRIMARY KEY (event_id, horizon_bars));
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _append_only_triggers() -> str:
    parts = []
    for t in ("store_meta",) + TABLES:
        for op in ("UPDATE", "DELETE"):
            parts.append(f"CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t} "
                         f"BEGIN SELECT RAISE(ABORT, '{t} is append-only'); END;")
    return "\n".join(parts)


class _SharedConnection:
    """One in-memory connection reused by every caller; close() is a no-op so data survives."""

    def __init__(self) -> None:
        self._conn = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys=ON")

    def execute(self, *args: Any) -> Any:
        return self._conn.execute(*args)

    def executescript(self, script: str) -> Any:
        return self._conn.executescript(script)

    def close(self) -> None:
        return None


class LiveIntelligenceStore:
    """Append-only store. ``TRANSIENT_STORE_PATH`` keeps it in process memory (nothing on disk)."""

    def __init__(self, path: str | Path) -> None:
        self.transient = str(path) == TRANSIENT_STORE_PATH
        self.path = Path(path)
        self._ready = False
        self._shared = _SharedConnection() if self.transient else None

    def _connect(self) -> sqlite3.Connection:
        if self._shared is not None:
            return self._shared  # type: ignore[return-value]
        conn = sqlite3.connect(str(self.path), timeout=5.0, isolation_level=None)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def ensure(self) -> None:
        if self._ready:
            return
        if not self.transient:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn:
            conn.executescript(_DDL + _append_only_triggers())
            conn.execute("INSERT OR IGNORE INTO store_meta(key, value) VALUES ('schema', ?)", (STORE_SCHEMA,))
            conn.execute("INSERT OR IGNORE INTO store_meta(key, value) VALUES ('created_at', ?)", (_now(),))
        self._ready = True

    def _insert(self, table: str, rows: Iterable[dict[str, Any]]) -> int:
        rows = list(rows)
        if not rows:
            return 0
        self.ensure()
        n = 0
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                for r in rows:
                    cols = ", ".join(r)
                    q = ", ".join("?" for _ in r)
                    cur = conn.execute(f"INSERT OR IGNORE INTO {table} ({cols}) VALUES ({q})", tuple(r.values()))
                    n += cur.rowcount
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return n

    def add_forecasts(self, rows):
        return self._insert("forecast_records", rows)

    def add_forecast_outcomes(self, rows):
        return self._insert("forecast_outcomes", rows)

    def add_events(self, rows):
        return self._insert("event_records", rows)

    def add_event_forecasts(self, rows):
        return self._insert("event_forecasts", rows)

    def add_event_outcomes(self, rows):
        return self._insert("event_outcomes", rows)

    # ------------------------------------------------------------------ reads (read-only connection)

    def _ro(self) -> sqlite3.Connection | None:
        if self._shared is not None:
            return self._shared if self._ready else None  # type: ignore[return-value]
        if not self.path.exists():
            return None
        conn = sqlite3.connect(f"file:{self.path.as_posix()}?mode=ro", uri=True, timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def query(self, sql: str, args: tuple = ()) -> list[dict[str, Any]]:
        conn = self._ro()
        if conn is None:
            return []
        with closing(conn):
            return [dict(r) for r in conn.execute(sql, args)]

    def pending_forecasts(self, limit: int = 2000) -> list[dict[str, Any]]:
        return self.query("SELECT f.* FROM forecast_records f LEFT JOIN forecast_outcomes o USING (forecast_id) "
                          "WHERE o.forecast_id IS NULL ORDER BY f.bar_ts LIMIT ?", (limit,))

    def pending_event_horizons(self, horizons: tuple[int, ...], limit: int = 2000) -> list[dict[str, Any]]:
        rows = self.query("SELECT e.*, f.horizon_bars AS h, f.outcome_distribution_json AS dist "
                          "FROM event_records e JOIN event_forecasts f USING (event_id) "
                          "LEFT JOIN event_outcomes o ON o.event_id = f.event_id AND o.horizon_bars = f.horizon_bars "
                          "WHERE o.event_id IS NULL ORDER BY e.event_ts LIMIT ?", (limit,))
        return [r for r in rows if r["h"] in horizons]

    def counts(self) -> dict[str, int]:
        conn = self._ro()
        if conn is None:
            return {t: 0 for t in TABLES}
        with closing(conn):
            names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            return {t: (conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] if t in names else 0) for t in TABLES}

    def recent_events(self, limit: int = 50) -> list[dict[str, Any]]:
        return self.query("SELECT * FROM event_records ORDER BY event_ts DESC LIMIT ?", (limit,))


def dumps(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, default=str, separators=(",", ":"))


__all__ = ["LiveIntelligenceStore", "STORE_SCHEMA", "TABLES", "TRANSIENT_STORE_PATH", "dumps"]
