"""Persistence for OMS reconciliation runs (hash-chained, append-only).

Each run and its discrepancies are written in one transaction. Only normalised fields are
stored; raw broker payloads never are.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

SEVERITY_BLOCK = "BLOCK"
SEVERITY_ALERT = "ALERT"
SEVERITY_INFO = "INFO"

OUTCOME_CLEAN = "CLEAN"
OUTCOME_BLOCKED = "BLOCKED"
OUTCOME_FAILED = "FAILED"

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS recon_runs (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT NOT NULL UNIQUE,
        trigger TEXT NOT NULL,
        started_at TEXT NOT NULL,
        finished_at TEXT NOT NULL,
        snapshot_complete INTEGER NOT NULL,
        outcome TEXT NOT NULL,
        summary_json TEXT NOT NULL,
        prev_hash TEXT NOT NULL,
        run_hash TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS recon_discrepancies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT NOT NULL REFERENCES recon_runs(run_id),
        code TEXT NOT NULL,
        severity TEXT NOT NULL,
        client_order_id TEXT,
        broker_order_id TEXT,
        tag TEXT,
        trade_id TEXT,
        tradingsymbol TEXT,
        local_value TEXT,
        broker_value TEXT,
        auto_resolved INTEGER NOT NULL,
        resolution TEXT
    )""",
    "CREATE TRIGGER IF NOT EXISTS trg_recon_runs_no_update BEFORE UPDATE ON recon_runs "
    "BEGIN SELECT RAISE(ABORT, 'recon_runs_append_only'); END",
    "CREATE TRIGGER IF NOT EXISTS trg_recon_runs_no_delete BEFORE DELETE ON recon_runs "
    "BEGIN SELECT RAISE(ABORT, 'recon_runs_append_only'); END",
)


class ReconciliationStoreError(RuntimeError):
    pass


@dataclass(frozen=True)
class Discrepancy:
    code: str
    severity: str
    client_order_id: str | None = None
    broker_order_id: str | None = None
    tag: str | None = None
    trade_id: str | None = None
    tradingsymbol: str | None = None
    local_value: str | None = None
    broker_value: str | None = None
    auto_resolved: bool = False
    resolution: str | None = None

    @property
    def blocking(self) -> bool:
        return self.severity == SEVERITY_BLOCK and not self.auto_resolved


@dataclass(frozen=True)
class ReconciliationRun:
    run_id: str
    trigger: str
    started_at: str
    finished_at: str
    snapshot_complete: bool
    outcome: str
    summary: Mapping[str, Any]
    discrepancies: tuple[Discrepancy, ...] = field(default_factory=tuple)
    run_hash: str = ""

    @property
    def blocking_codes(self) -> tuple[str, ...]:
        return tuple(sorted({d.code for d in self.discrepancies if d.blocking}))


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def _run_hash(prev_hash: str, run: ReconciliationRun) -> str:
    material = {
        "prev": prev_hash,
        "run_id": run.run_id,
        "trigger": run.trigger,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "complete": bool(run.snapshot_complete),
        "outcome": run.outcome,
        "summary": run.summary,
        "discrepancies": [d.__dict__ for d in run.discrepancies],
    }
    return hashlib.sha256(_canonical(material).encode("utf-8")).hexdigest()


class ReconciliationStore:
    def __init__(self, db_path: Path | str) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            for stmt in _SCHEMA:
                conn.execute(stmt)

    @property
    def path(self) -> Path:
        return self._path

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    def append(self, run: ReconciliationRun) -> ReconciliationRun:
        with closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute("SELECT run_hash FROM recon_runs ORDER BY seq DESC LIMIT 1").fetchone()
                prev = row["run_hash"] if row else "GENESIS"
                h = _run_hash(prev, run)
                conn.execute(
                    "INSERT INTO recon_runs (run_id, trigger, started_at, finished_at, snapshot_complete, outcome,"
                    " summary_json, prev_hash, run_hash) VALUES (?,?,?,?,?,?,?,?,?)",
                    (run.run_id, run.trigger, run.started_at, run.finished_at, int(run.snapshot_complete),
                     run.outcome, _canonical(run.summary), prev, h),
                )
                for d in run.discrepancies:
                    conn.execute(
                        "INSERT INTO recon_discrepancies (run_id, code, severity, client_order_id, broker_order_id,"
                        " tag, trade_id, tradingsymbol, local_value, broker_value, auto_resolved, resolution)"
                        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (run.run_id, d.code, d.severity, d.client_order_id, d.broker_order_id, d.tag, d.trade_id,
                         d.tradingsymbol, d.local_value, d.broker_value, int(d.auto_resolved), d.resolution),
                    )
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
        return ReconciliationRun(**{**run.__dict__, "run_hash": h})

    def _discrepancies(self, conn: sqlite3.Connection, run_id: str) -> tuple[Discrepancy, ...]:
        rows = conn.execute("SELECT * FROM recon_discrepancies WHERE run_id=? ORDER BY id", (run_id,)).fetchall()
        return tuple(
            Discrepancy(
                code=r["code"], severity=r["severity"], client_order_id=r["client_order_id"],
                broker_order_id=r["broker_order_id"], tag=r["tag"], trade_id=r["trade_id"],
                tradingsymbol=r["tradingsymbol"], local_value=r["local_value"], broker_value=r["broker_value"],
                auto_resolved=bool(r["auto_resolved"]), resolution=r["resolution"],
            )
            for r in rows
        )

    def _row_to_run(self, conn: sqlite3.Connection, r: sqlite3.Row) -> ReconciliationRun:
        return ReconciliationRun(
            run_id=r["run_id"], trigger=r["trigger"], started_at=r["started_at"], finished_at=r["finished_at"],
            snapshot_complete=bool(r["snapshot_complete"]), outcome=r["outcome"],
            summary=json.loads(r["summary_json"]), discrepancies=self._discrepancies(conn, r["run_id"]),
            run_hash=r["run_hash"],
        )

    def latest(self) -> ReconciliationRun | None:
        with closing(self._connect()) as conn:
            r = conn.execute("SELECT * FROM recon_runs ORDER BY seq DESC LIMIT 1").fetchone()
            return None if r is None else self._row_to_run(conn, r)

    def runs(self) -> list[ReconciliationRun]:
        with closing(self._connect()) as conn:
            return [self._row_to_run(conn, r) for r in conn.execute("SELECT * FROM recon_runs ORDER BY seq").fetchall()]

    def verify_chain(self) -> list[str]:
        issues: list[str] = []
        prev = "GENESIS"
        with closing(self._connect()) as conn:
            for r in conn.execute("SELECT * FROM recon_runs ORDER BY seq").fetchall():
                run = self._row_to_run(conn, r)
                if r["prev_hash"] != prev:
                    issues.append(f"chain_break:{run.run_id}")
                if _run_hash(r["prev_hash"], run) != r["run_hash"]:
                    issues.append(f"tampered:{run.run_id}")
                prev = r["run_hash"]
        return issues
