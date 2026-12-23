"""Append-only SQLite (WAL) store for M3.3 discovery research.

Separate file (data/historical_intelligence/historical_discovery.sqlite): the M3.2 evidence store is
never written by discovery research, and the live evidence provider never reads this file, so no
discovery can become live evidence or a trade signal. Conventions follow evidence_store.py: every
table is append-only (UPDATE/DELETE abort via triggers), writes use one transaction per phase, and
status changes are new status events.

Phases: register() records the run, every hypothesis definition (with its fingerprint) and the full
screening log BEFORE evaluation; publish_results() then records all results, status events, run
artifacts and STALE events for superseded runs in a single transaction.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator, Sequence

from ..models import LabStorageError

DEFAULT_DISCOVERY_DB_RELATIVE = Path("data") / "historical_intelligence" / "historical_discovery.sqlite"
# M3.4 research (levels, volatility, forward validation) lives in its own file so the M3.3 store is untouched.
DEFAULT_M34_DB_RELATIVE = Path("data") / "historical_intelligence" / "historical_m34_research.sqlite"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS discovery_runs (
    run_id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    dataset_partition TEXT NOT NULL,
    config_fingerprint TEXT NOT NULL,
    registry_fingerprint TEXT NOT NULL,
    config_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hypothesis_registrations (
    registration_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES discovery_runs(run_id),
    hypothesis_id TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    origin TEXT NOT NULL,
    domain TEXT NOT NULL,
    spec_json TEXT NOT NULL,
    registered_at TEXT NOT NULL,
    UNIQUE (run_id, hypothesis_id)
);
CREATE TABLE IF NOT EXISTS screening_log (
    entry_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES discovery_runs(run_id),
    scanner TEXT NOT NULL,
    candidate_key TEXT NOT NULL,
    promoted INTEGER NOT NULL,
    record_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hypothesis_results (
    result_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES discovery_runs(run_id),
    hypothesis_id TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    status TEXT NOT NULL,
    economic_verdict TEXT NOT NULL,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (run_id, hypothesis_id)
);
CREATE TABLE IF NOT EXISTS status_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    hypothesis_id TEXT NOT NULL,
    from_status TEXT NOT NULL,
    to_status TEXT NOT NULL,
    reason TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_completions (
    run_id TEXT PRIMARY KEY REFERENCES discovery_runs(run_id),
    results_hash TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    completed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_artifacts (
    artifact_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES discovery_runs(run_id),
    name TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    UNIQUE (run_id, name)
);
"""

_IMMUTABLE = ("discovery_runs", "hypothesis_registrations", "screening_log", "hypothesis_results", "status_events",
              "run_completions", "run_artifacts")


def _triggers() -> str:
    return "\n".join(
        f"CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t} "
        f"BEGIN SELECT RAISE(ABORT, '{t} is append-only'); END;"
        for t in _IMMUTABLE for op in ("UPDATE", "DELETE"))


def _dumps(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, default=str)


class DiscoveryStore:
    def __init__(self, db_path: Path | str, *,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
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

    # ------------------------------------------------------------------ phase 1: registration

    def register(self, run_id: str, *, dataset_id: str, dataset_partition: str, config_fingerprint: str,
                 registry_fingerprint: str, config: dict[str, Any], specs: Sequence[dict[str, Any]],
                 screening: Sequence[dict[str, Any]]) -> None:
        now = self.now_iso()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("INSERT INTO discovery_runs VALUES (?,?,?,?,?,?,?)",
                         (run_id, dataset_id, dataset_partition, config_fingerprint, registry_fingerprint,
                          _dumps(config), now))
            for s in specs:
                conn.execute("INSERT INTO hypothesis_registrations (run_id, hypothesis_id, fingerprint, origin, domain, "
                             "spec_json, registered_at) VALUES (?,?,?,?,?,?,?)",
                             (run_id, s["hypothesis_id"], s["fingerprint"], s["origin"], s["domain"], _dumps(s), now))
                conn.execute("INSERT INTO status_events (run_id, hypothesis_id, from_status, to_status, reason, "
                             "recorded_at) VALUES (?,?,?,?,?,?)",
                             (run_id, s["hypothesis_id"], "NONE", "DISCOVERED",
                              "registered before confirmation/holdout evaluation", now))
            for c in screening:
                conn.execute("INSERT INTO screening_log (run_id, scanner, candidate_key, promoted, record_json) "
                             "VALUES (?,?,?,?,?)", (run_id, c["scanner"], c["key"], int(bool(c["promoted"])), _dumps(c)))

    # ------------------------------------------------------------------ phase 2: results

    def publish_results(self, run_id: str, *, results: Sequence[dict[str, Any]], results_hash: str,
                        summary: dict[str, Any], artifacts: dict[str, Any],
                        stale: Sequence[tuple[str, str, str]] = ()) -> None:
        now = self.now_iso()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            registered = {r[0] for r in conn.execute(
                "SELECT hypothesis_id FROM hypothesis_registrations WHERE run_id=?", (run_id,))}
            for r in results:
                if r["hypothesis_id"] not in registered:
                    raise LabStorageError(f"result for unregistered hypothesis {r['hypothesis_id']}")
                conn.execute("INSERT INTO hypothesis_results (run_id, hypothesis_id, fingerprint, status, "
                             "economic_verdict, result_json, created_at) VALUES (?,?,?,?,?,?,?)",
                             (run_id, r["hypothesis_id"], r["fingerprint"], r["status"], r["economic_verdict"],
                              _dumps(r), now))
                conn.execute("INSERT INTO status_events (run_id, hypothesis_id, from_status, to_status, reason, "
                             "recorded_at) VALUES (?,?,?,?,?,?)",
                             (run_id, r["hypothesis_id"], "DISCOVERED", r["status"], "; ".join(r["reasons"])[:2000], now))
            for name, payload in artifacts.items():
                text = _dumps(payload)
                conn.execute("INSERT INTO run_artifacts (run_id, name, payload_hash, payload_json) VALUES (?,?,?,?)",
                             (run_id, name, hashlib.sha256(text.encode()).hexdigest(), text))
            for prior_run, hyp_id, current in stale:
                conn.execute("INSERT INTO status_events (run_id, hypothesis_id, from_status, to_status, reason, "
                             "recorded_at) VALUES (?,?,?,?,?,?)",
                             (prior_run, hyp_id, current, "STALE", f"superseded by discovery run {run_id}", now))
            conn.execute("INSERT INTO run_completions VALUES (?,?,?,?)", (run_id, results_hash, _dumps(summary), now))

    # ------------------------------------------------------------------ reads

    def runs(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT r.run_id, r.dataset_id, r.dataset_partition, r.config_fingerprint, r.registry_fingerprint, "
                "r.created_at, c.results_hash, c.summary_json, c.completed_at FROM discovery_runs r "
                "LEFT JOIN run_completions c ON c.run_id = r.run_id ORDER BY r.created_at").fetchall()
        keys = ("run_id", "dataset_id", "dataset_partition", "config_fingerprint", "registry_fingerprint", "created_at",
                "results_hash", "summary", "completed_at")
        return [{**dict(zip(keys, r)), "summary": json.loads(r[7]) if r[7] else None} for r in rows]

    def registrations(self, run_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT spec_json, registered_at FROM hypothesis_registrations WHERE run_id=? "
                                "ORDER BY registration_id", (run_id,)).fetchall()
        return [{**json.loads(s), "registered_at": t} for s, t in rows]

    def results(self, run_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT result_json FROM hypothesis_results WHERE run_id=? ORDER BY result_id",
                                (run_id,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def current_status(self, run_id: str, hypothesis_id: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute("SELECT to_status FROM status_events WHERE run_id=? AND hypothesis_id=? "
                               "ORDER BY event_id DESC LIMIT 1", (run_id, hypothesis_id)).fetchone()
        return row[0] if row else None

    def status_history(self, run_id: str, hypothesis_id: str) -> list[tuple[str, str, str, str]]:
        with self._connect() as conn:
            return conn.execute("SELECT from_status, to_status, reason, recorded_at FROM status_events WHERE run_id=? "
                                "AND hypothesis_id=? ORDER BY event_id", (run_id, hypothesis_id)).fetchall()

    def screening(self, run_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT record_json FROM screening_log WHERE run_id=? ORDER BY entry_id",
                                (run_id,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def artifact(self, run_id: str, name: str) -> Any:
        with self._connect() as conn:
            row = conn.execute("SELECT payload_json FROM run_artifacts WHERE run_id=? AND name=?",
                               (run_id, name)).fetchone()
        return json.loads(row[0]) if row else None

    def table_counts(self) -> dict[str, int]:
        with self._connect() as conn:
            return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in _IMMUTABLE}


def load_catalogue(db_path: Path | str) -> dict[str, Any] | None:
    """Read-only catalogue of the latest completed run (for the UI); None when the store is absent."""
    path = Path(db_path)
    if not path.exists():
        return None
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=2.0)
    try:
        row = conn.execute("SELECT r.run_id, r.dataset_id, r.dataset_partition, r.created_at, c.results_hash, "
                           "c.summary_json FROM discovery_runs r JOIN run_completions c ON c.run_id=r.run_id "
                           "ORDER BY c.completed_at DESC LIMIT 1").fetchone()
        if row is None:
            return {"run": None, "results": []}
        run_id = row[0]
        status = dict(conn.execute(
            "SELECT hypothesis_id, to_status FROM status_events WHERE event_id IN (SELECT MAX(event_id) FROM "
            "status_events WHERE run_id=? GROUP BY hypothesis_id)", (run_id,)).fetchall())
        keep = ("statement", "null_hypothesis", "measurement", "motivation", "params", "variables",
                "data_requirements", "untestable_reason", "domain_name")
        specs = {}
        for (sj,) in conn.execute("SELECT spec_json FROM hypothesis_registrations WHERE run_id=?", (run_id,)):
            s = json.loads(sj)
            specs[s["hypothesis_id"]] = {k: s.get(k) for k in keep}
        results = []
        for (rj,) in conn.execute("SELECT result_json FROM hypothesis_results WHERE run_id=? ORDER BY result_id",
                                  (run_id,)):
            r = json.loads(rj)
            r["current_status"] = status.get(r["hypothesis_id"], r["status"])
            r["spec"] = specs.get(r["hypothesis_id"], {})
            results.append(r)
        return {"run": {"run_id": run_id, "dataset_id": row[1], "partition": row[2], "created_at": row[3],
                        "results_hash": row[4], "summary": json.loads(row[5])}, "results": results}
    finally:
        conn.close()


def load_artifacts(db_path: Path | str, names: Sequence[str] | None = None) -> dict[str, Any] | None:
    """Read-only artifacts of the latest completed run (for the UI); None when the store is absent."""
    path = Path(db_path)
    if not path.exists():
        return None
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=2.0)
    try:
        row = conn.execute("SELECT run_id FROM run_completions ORDER BY completed_at DESC LIMIT 1").fetchone()
        if row is None:
            return {"run_id": None, "artifacts": {}}
        rows = conn.execute("SELECT name, payload_json FROM run_artifacts WHERE run_id=?", (row[0],)).fetchall()
        return {"run_id": row[0], "artifacts": {n: json.loads(p) for n, p in rows if names is None or n in names}}
    finally:
        conn.close()


__all__ = ["DEFAULT_DISCOVERY_DB_RELATIVE", "DEFAULT_M34_DB_RELATIVE", "DiscoveryStore", "load_artifacts",
           "load_catalogue"]
